# SPDX-License-Identifier: Apache-2.0
"""Check routing boundaries with an isolated guest and no live game client."""

import json
import sqlite3
import unittest
from unittest.mock import patch

from guardian_tales.accounts.account import ACCOUNT_ROUTES, AccountStore
from guardian_tales.runtime import bootstrap
from guardian_tales.runtime.protocol import PacketError
from tests.core.test_bootstrap import REFERENCE_DIR, request


class DispatchTests(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.store = bootstrap.GuestStore(db, REFERENCE_DIR)
        self.session = bootstrap.BootstrapSession(self.store)

    def test_signed_out_routes_do_not_touch_account_or_create_operation_ids(self):
        public = {
            "/announcement/all",
            "/auth/get-previews",
            "/auth/get-server-info",
            "/auth/sign-in",
            "/auth/sign-up",
            "/auth/sign-up/v2",
            "/static-data/device-specific-settings",
            *bootstrap.STATIC_SEEDS,
        }
        routes = set(bootstrap.BOOTSTRAP_ROUTES)
        self.assertLessEqual(public | set(ACCOUNT_ROUTES), routes)
        before = self.store.db.total_changes
        with patch.object(self.store, "request_epoch") as epoch:
            for route in sorted(routes - public):
                with (
                    self.subTest(route=route),
                    self.assertRaisesRegex(PacketError, "^Local guest sign-in required$"),
                ):
                    self.session.handle(request({}, route))
            epoch.assert_not_called()
        self.assertEqual(self.store.db.total_changes, before)
        self.assertFalse(self.session.signed_in)
        self.assertEqual(self.session.take_pushes(), ())

    def test_operation_ids_are_lazy_and_reused_on_retry(self):
        self.session.signed_in = True
        with (
            patch.object(self.store, "request_epoch", return_value="stored") as epoch,
            patch.object(
                self.store.account, "enhance_weapon", return_value={"ok": True}
            ) as enhance,
        ):
            self.session.handle(request({}, "/mission/get-user-mission"))
            epoch.assert_not_called()
            self.session.handle(request({"Id": 1}, "/item/enhance-weapon"))
            epoch.assert_called_once_with(True)
            enhance.assert_called_once_with({"Id": 1}, "stored:17")
            self.session.request_epoch = "active"
            for _ in range(2):
                response = self.session.handle(request({"Id": 2}, "/item/enhance-weapon"))
                self.assertEqual(response.sequence_id, 17)
                self.assertEqual(response.api, "")
                self.assertEqual(json.loads(response.body), {"ok": True})
            self.assertEqual(enhance.call_count, 3)
            self.assertEqual(
                [c.args for c in enhance.call_args_list[1:]], [({"Id": 2}, "active:17")] * 2
            )
            epoch.assert_called_once_with(True)

    def test_variants_keep_their_flags_and_original_routes(self):
        self.session.signed_in = True
        self.session.request_epoch = "session"
        cases = (
            ("/preset/set-presets", "save_party_preset", False),
            ("/preset/set-character-list-preset", "save_party_preset", True),
            ("/preset/delete-preset", "delete_party_preset", False),
            ("/preset/delete-character-list-preset", "delete_party_preset", True),
            ("/mission/claim-challenge-all", "claim_challenge_missions", False),
            ("/mission/claim-challenge-all-step", "claim_challenge_missions", True),
            ("/item/change-options", "change_or_apply_weapon_options", "/item/change-options"),
            ("/item/apply-options", "change_or_apply_weapon_options", "/item/apply-options"),
        )
        for route, name, extra in cases:
            with (
                self.subTest(route=route),
                patch.object(self.store.account, name, return_value={}) as action,
            ):
                self.session.handle(request({"Id": 9}, route))
                action.assert_called_once_with({"Id": 9}, "session:17", extra)

    def test_import_guard_and_handler_errors_never_fall_back_to_reads(self):
        self.session.signed_in = True
        with (
            patch.object(self.store.account, "read") as read,
            patch.object(self.store.account, "start_stage") as start,
            patch.object(
                self.store.account, "enhance_weapon", side_effect=ValueError("bad weapon")
            ),
        ):
            with patch.object(bootstrap, "is_imported", return_value=True):
                with self.assertRaisesRegex(PacketError, "Imported-account operation"):
                    self.session.handle(request({}, "/stage/start-stage"))
                start.assert_not_called()
            with self.assertRaisesRegex(PacketError, "^bad weapon$"):
                self.session.handle(request({}, "/item/enhance-weapon"))
            read.assert_not_called()


class AccountInitializationTests(unittest.TestCase):
    def test_editor_binding_skips_schema_creation_and_migration(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        statements = []
        db.set_trace_callback(statements.append)
        store = AccountStore(db, REFERENCE_DIR, initialize=False)
        self.assertIs(store.db, db)
        self.assertEqual(statements, [])

    def test_reopening_keeps_schema_and_saved_profile(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        first = AccountStore(db, REFERENCE_DIR)
        profile = first.profile()
        profile["User"]["Name"] = "Example"
        db.execute("UPDATE local_account SET profile=? WHERE id=1", (json.dumps(profile),))
        db.commit()
        schema = db.execute("SELECT * FROM sqlite_schema ORDER BY rowid").fetchall()
        second = AccountStore(db, REFERENCE_DIR)
        self.assertEqual(second.profile(), profile)
        self.assertEqual(
            db.execute("SELECT * FROM sqlite_schema ORDER BY rowid").fetchall(), schema
        )
        self.assertFalse(db.in_transaction)
