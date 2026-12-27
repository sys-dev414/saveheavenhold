# SPDX-License-Identifier: Apache-2.0

import errno
import hashlib
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from guardian_tales.content.versions import client_identity
from guardian_tales.launcher import diagnostic_files, diagnostics
from guardian_tales.launcher.session import Session, SessionIssue
from guardian_tales.runtime.service_control import register


class RejectionReasonTests(unittest.TestCase):
    def test_notice_diagnostics_only_show_known_session_labels(self):
        self.assertEqual(
            diagnostics._game_signals({}, notice_issue="skipped"), "Local lobby notice skipped"
        )
        for issue in ("PRIVATE", {"private": "PRIVATE"}, ["skipped"]):
            self.assertEqual(
                diagnostics._game_signals({}, notice_issue=issue), "No recorded request errors"
            )

    def test_preset_reasons_use_real_validation_failures(self):
        from guardian_tales.runtime.rejection_reasons import rejection_code, rejection_label
        from guardian_tales.teams.preset_groups import validate_members

        profile = {"User": {"Characters": [{"Id": 1}], "ItemWeapons": [], "ItemMiscs": []}}
        for members, label in (
            ([{"Id": 1}, {"Id": 1}], "Invalid or duplicate hero"),
            ([{"Id": 1, "Weapon1": 789}], "Invalid or missing inventory equipment"),
        ):
            with self.assertRaises(ValueError) as caught:
                validate_members(profile, members)
            self.assertEqual(rejection_label({"code": rejection_code(caught.exception)}), label)

    def test_support_reference_locates_wrapped_check_without_using_request_data(self):
        import subprocess
        import sys

        from guardian_tales.runtime.protocol import PacketError
        from guardian_tales.runtime.rejection_reasons import rejection_detail
        from guardian_tales.teams.preset_groups import validate_members

        def check(hero):
            try:
                try:
                    validate_members(
                        {"User": {"Characters": [], "ItemWeapons": [], "ItemMiscs": []}},
                        [{"Id": hero}],
                    )
                except ValueError as exc:
                    raise PacketError(str(exc)) from exc
            except PacketError as exc:
                return rejection_detail(exc)

        detail = check(789)
        self.assertEqual(detail, check(456))
        self.assertEqual(set(detail), {"code", "ref"})
        self.assertEqual(detail["code"], "preset_hero")
        result = subprocess.check_output(
            [sys.executable, "-m", "guardian_tales.runtime.rejection_reasons", detail["ref"]],
            text=True,
        )
        self.assertRegex(result.strip(), r"^guardian_tales/teams/preset_groups[.]py:[0-9]+$")

    def test_only_predefined_labels_are_used(self):
        from guardian_tales.runtime.rejection_reasons import rejection_code, rejection_label

        for message, expected in (
            ("Saved attendance date is in the future", "Invalid or future attendance date"),
            (
                "Pending option proposal no longer matches the saved equipment",
                "Pending options no longer match equipment",
            ),
            (
                "Complete every requested challenge before claiming the batch",
                "Incomplete challenge in batch",
            ),
            ("Invalid saved PRIVATE", "Saved data failed validation"),
            ("Preset edit request identity was reused with different data", "Conflicting retry"),
            (str(Path(tempfile.gettempdir()) / "PRIVATE" / "12345"), "Reason unavailable"),
            ({"id": "PRIVATE"}, "Reason unavailable"),
        ):
            code = rejection_code(ValueError(message))
            self.assertNotIn("PRIVATE", code)
            self.assertEqual(rejection_label({"code": code}), expected)

    def test_legacy_or_untrusted_status_cannot_inject_reason_text(self):
        route = "/preset/set-presets"
        errors = {"rejected_api:" + route: 1}
        for reasons in (
            None,
            {},
            ["PRIVATE"],
            {route: ["PRIVATE"]},
            {route: "preset_hero\nPRIVATE"},
            {route: "PRIVATE"},
            {route: {"code": ["PRIVATE"]}},
            {route: {"code": "PRIVATE", "ref": "PRIVATE"}},
            {route: {"code": "unknown", "ref": "DEADBEEF-123\nPRIVATE"}},
        ):
            self.assertEqual(
                diagnostics._game_signals(errors, reasons),
                "Rejected: /preset/set-presets - Reason unavailable",
            )


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())) / "PRIVATE"
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.home / "cache")))
        self.session = Session(self.home)
        self.session.client_version = "3.59.0"
        self.updater = Mock()
        self.updater.installed_details.return_value = ("1.4.2", 31)
        self.http = self.enterContext(patch.object(diagnostics, "HTTPConnection"))
        self.connection = self.http.return_value
        self.response = self.connection.getresponse.return_value
        self.response.status = 200

    def install(self):
        content = self.session.content
        (content / "reference").mkdir(parents=True)
        (content / "installers").mkdir()
        (content / "manifest.json").touch()
        (content / "reference/static_data_get.bin").touch()
        (content / "reference/guild_raid_entry_catalog.json").write_bytes(b"{}")
        (content / "installers/PRIVATE.apk").write_bytes(b"PRIVATE")
        (content / "import-report.json").write_text('{"result":"PASS","content_id":"PRIVATE"}')
        (content / "content-manifest.json").write_text(
            json.dumps(
                {
                    "client": client_identity(self.session.client_version),
                    "references": {"guild_raid_entry_catalog.json": {"bytes": 2}},
                    "installers": {"PRIVATE.apk": {"bytes": 7}},
                }
            )
        )
        self.session.panel_port = 17658
        self.stop_backend = self.register_game(10100)
        self.session.workers["game"] = Mock()
        self.session.workers["game"].poll.return_value = None

    def register_game(self, port):
        return self.enterContext(
            register(
                "game", self.session.state / "server.sqlite3", port, Mock(), request_stop=Mock()
            )
        )

    def report(self, region="KR", issue=None):
        text = diagnostics.report(
            self.session, region, self.home, self.updater, mac=region == "KR", issue=issue
        )
        self.assertNotIn("PRIVATE", text)
        self.assertLess(len(text), 1500)
        return text

    def test_only_safe_fields_and_known_rejected_routes_are_copied(self):
        self.install()
        s = self.session
        s.logs.mkdir()
        s.state.mkdir()
        s.cert.mkdir()
        s.bridge.mkdir()
        log = s.logs / "game.log"
        private = (log, s.state / "server.sqlite3", s.cert / "ca-key.pem")
        for path in private:
            path.write_bytes(b"PRIVATE")
        (s.bridge / "session.json").write_text('{"active":true,"serial":"PRIVATE"}')
        issue = diagnostics.classify(SessionIssue("PRIVATE", "Retry", log=log))
        self.response.read.return_value = json.dumps(
            {
                "service": "Guardian Tales 3.59.0 local",
                "client_version": "3.59.0",
                "account": "PRIVATE",
                "counters": {
                    "rejected_api:/auth/fetch-account": 4,
                    "unsupported_client_version": 1,
                },
                "rejection_reasons": {
                    "/preset/set-presets": {"code": "preset_hero", "ref": "DEADBEEF-123"},
                    "/auth/fetch-account": {"code": "sign_in"},
                    "/PRIVATE": "PRIVATE",
                },
                "notice_issue": "recovered",
                "session_seconds": 3723,
                "session_errors": {
                    "rejected_api:/preset/set-presets": 2,
                    "rejected_api:/PRIVATE": 1,
                    "api:/auth/sign-in": 12345,
                    "invalid_or_interrupted_messages": 1,
                    "unsupported_operations": 1,
                    "unsupported_api:PRIVATE": 1,
                    "rejected_api:/item/change-options": "PRIVATE",
                },
            }
        ).encode()
        with patch.object(Path, "open", autospec=True, side_effect=Path.open) as opened:
            text = self.report(issue=issue)
            self.assertTrue(set(private).isdisjoint(call.args[0] for call in opened.call_args_list))
        self.http.assert_called_once_with("127.0.0.1", 17657, timeout=1)
        self.connection.request.assert_called_once_with("GET", "/health")
        self.connection.close.assert_called_once_with()
        for value in (
            "Launcher: 1.4.2 (build 31)",
            "Backend process: Running",
            "Backend: Running (uptime 01:02:03)",
            "Platform: macOS",
            "Game: 3.59.0 (435)",
            "Installation: Installed",
            "Catalogs: Present (sizes checked)",
            "Imported APKs: Present",
            "Save: Present",
            "Bridge: Restore pending",
            "Game backend",
            "Lobby notice history recovered",
            "Rejected: /preset/set-presets - Invalid or duplicate hero [ref DEADBEEF-123] (x2)",
            "Unsupported request",
            "Invalid or interrupted message",
            "current backend session only",
        ):
            self.assertIn(value, text)
        for value in (
            "/auth/sign-in",
            "12345",
            "/item/change-options",
            "/auth/fetch-account",
            "Version mismatch",
        ):
            self.assertNotIn(value, text)

    def test_catalog_checks_detect_same_size_damage_and_only_name_known_files(self):
        self.install()
        s = self.session
        path = s.content / "content-manifest.json"
        value = json.loads(path.read_bytes())
        name = "guild_raid_entry_catalog.json"
        entries = value["references"]
        entries["PRIVATE_catalog.json"] = {}
        entries[name]["sha256"] = hashlib.sha256(b"{}").hexdigest()
        path.write_text(json.dumps(value))
        self.assertIn("SHA-256 1/1", self.report())
        file = s.content / "reference" / name
        file.write_bytes(b"[]")
        self.assertIn("Checksum mismatch: " + name, self.report())
        self.assertEqual(file.read_bytes(), b"[]")
        file.unlink()
        self.assertIn("Missing: " + name, self.report())
        entries.update({n: {} for n in diagnostic_files._CATALOGS})
        path.write_text(json.dumps(value))
        self.assertIn(f"(+{len(diagnostic_files._CATALOGS)-3} more)", self.report())
        value["references"] = {"PRIVATE": {}}
        path.write_text(json.dumps(value))
        self.assertIn("Catalogs: Not listed", self.report())

    def test_storage_and_notice_checks_are_read_only_and_limited_to_game_files(self):
        self.install()
        s = self.session
        s.state.mkdir()
        (s.state / "server.sqlite3").write_bytes(b"x" * 1024**2)
        self.assertIn("Game files: <1 MiB", self.report())
        self.assertIn("Lobby notice settings: Default", self.report())
        (s.content / "installers/PRIVATE.apk").write_bytes(b"x" * 2 * 1024**2)
        notice = s.content / "reference/lobby_notice.json"
        for raw, expected in (
            (b'{"enabled":true,"generation":1,"mode":"settings"}', "Summary"),
            (b'{"enabled":false,"generation":1}', "Disabled"),
            (b'{"enabled":true,"generation":1}', "Custom image"),
            (b'{"PRIVATE":', "Invalid or unreadable"),
        ):
            notice.write_bytes(raw)
            text = self.report()
            self.assertIn("Game files: 2 MiB", text)
            self.assertIn("Lobby notice settings: " + expected, text)
            self.assertEqual(notice.read_bytes(), raw)
            self.assertFalse(list(notice.parent.glob("*.bak")))
        with patch.object(diagnostic_files.os, "scandir", side_effect=PermissionError("PRIVATE")):
            self.assertEqual(diagnostic_files.storage(s.content), "Unavailable")

    def test_untrusted_counters_and_durations_never_become_arbitrary_text(self):
        self.install()
        for seconds in ("PRIVATE", -5, True, 10**30):
            self.response.read.return_value = json.dumps(
                {
                    "service": "Guardian Tales 3.59.0 local",
                    "client_version": "3.59.0",
                    "session_seconds": seconds,
                    "session_errors": {
                        "unsupported_operations": 10**25,
                        "unsupported_client_version": True,
                    },
                }
            ).encode()
            text = self.report()
            self.assertNotIn("uptime", text)
            self.assertIn("Unsupported request (x9999+)", text)
            self.assertNotIn("Version mismatch", text)

    def test_empty_or_unavailable_session_never_uses_historical_errors(self):
        self.install()
        status = {
            "service": "Guardian Tales 3.59.0 local",
            "client_version": "3.59.0",
            "counters": {"rejected_api:/auth/fetch-account": 7, "unsupported_operations": 1},
        }
        for extra, expected in (
            ({}, "Session errors unavailable"),
            ({"session_errors": ["PRIVATE"]}, "Session errors unavailable"),
            ({"session_errors": {}}, "No recorded request errors"),
        ):
            with self.subTest(extra=extra):
                self.response.read.return_value = json.dumps({**status, **extra}).encode()
                text = self.report()
                self.assertIn(expected, text)
                self.assertNotIn("/auth/fetch-account", text)
                self.assertNotIn("Unsupported request", text)

    def test_release_uses_only_validated_versions_and_numeric_builds(self):
        for version, build, expected in (
            ("1.4", 17, "1.4 (build 17)"),
            ("1.4.2", 0, "1.4.2"),
            ("1.4.2", True, "1.4.2"),
            ("1.4.2", "PRIVATE", "1.4.2"),
            ("1.4.2", 10**9, "1.4.2"),
            (None, 42, "Build 42"),
            ("PRIVATE", -1, "Unknown"),
        ):
            with self.subTest(version=version, build=build):
                self.updater.installed_details.return_value = (version, build)
                self.assertIn(f"Launcher: {expected}\n", self.report("Global"))

    def test_dashboard_stop_keeps_process_but_does_not_read_health(self):
        self.install()
        self.stop_backend()
        text = self.report()
        self.assertIn("Backend process: Running", text)
        self.assertIn("Backend: Stopped via web panel", text)
        self.assertIn("Unavailable (no active backend)", text)
        self.assertNotIn("No recorded request errors", text)
        self.http.assert_not_called()

    def test_cdn_requires_its_own_profile_and_port(self):
        self.install()
        s = self.session
        s.workers["cdn"] = Mock()
        s.workers["cdn"].poll.return_value = None
        self.response.status = 503
        with (
            register("cdn", self.home / "other", 18081, Mock()),
            register("cdn", s.content, 19881, Mock()),
        ):
            self.assertIn("CDN: Worker running, service not confirmed", self.report())
        with register("cdn", s.content, 18081, Mock()):
            text = self.report()
            self.assertIn("CDN: Running", text)
            self.assertIn("Backend: Status unavailable", text)
        s.workers["cdn"].poll.return_value = 1
        self.assertIn("CDN: Exited", self.report())

    def test_only_the_current_profile_and_api_port_can_supply_request_errors(self):
        self.install()
        self.session.panel_port = 19658
        with register(
            "game", self.home / "other/server.sqlite3", 19100, Mock(), request_stop=Mock()
        ):
            self.assertIn("Backend: Status unavailable", self.report())
        with patch.object(diagnostics, "active_services", side_effect=PermissionError("PRIVATE")):
            self.assertIn("Backend: Status unavailable", self.report())
        self.http.assert_not_called()

    def test_stop_during_health_check_discards_the_response(self):
        self.install()

        def stopped(_):
            self.stop_backend()
            return json.dumps(
                {
                    "service": "Guardian Tales 3.59.0 local",
                    "client_version": "3.59.0",
                    "session_errors": {"unsupported_operations": 1},
                }
            ).encode()

        self.response.read.side_effect = stopped
        text = self.report()
        self.assertIn("Backend: Status unavailable", text)
        self.assertNotIn("Unsupported request", text)
        self.assertIn("Backend: Stopped via web panel", self.report())
        self.assertEqual(self.http.call_count, 1)

    def test_latest_four_known_rejections_are_shown_first(self):
        errors = {
            "rejected_api:/auth/sign-in": 10,
            "rejected_api:/auth/fetch-account": 1,
            "rejected_api:/preset/set-presets": 1,
            "rejected_api:/user/claim-daily-attendance": 1,
            "rejected_api:/item/change-options": 1,
            "rejected_api:/PRIVATE": 1,
        }
        self.assertEqual(
            diagnostics._game_signals(errors),
            "Rejected: /item/change-options - Reason unavailable\n"
            "Rejected: /user/claim-daily-attendance - Reason unavailable\n"
            "Rejected: /preset/set-presets - Reason unavailable\n"
            "Rejected: /auth/fetch-account - Reason unavailable\n"
            "(more rejected operations)",
        )

    def test_port_conflict_is_classified_without_copying_exception_messages(self):
        issue = SessionIssue("PRIVATE", "Retry")
        issue.__cause__ = ValueError("PRIVATE")
        issue.__cause__.__cause__ = OSError(errno.EADDRINUSE, "PRIVATE")
        self.assertIn("Local port in use", self.report(issue=diagnostics.classify(issue)))

    def test_incomplete_files_and_untrusted_versions_do_not_trigger_requests(self):
        self.updater.installed_details.return_value = ("PRIVATE", "PRIVATE")
        self.assertIn("Launcher: Unknown", self.report())
        self.install()
        self.assertIn("region mismatch", self.report("Global"))
        (self.session.content / "content-manifest.json").write_text('{"client":"PRIVATE"}')
        self.assertIn("Invalid or unsupported manifest", self.report())
        self.http.assert_not_called()

    def test_unavailable_or_wrong_service_does_not_disclose_response(self):
        self.install()
        self.session.panel_port = 19658
        self.register_game(19100)
        self.response.status = 302
        self.assertIn("Status unavailable", self.report())
        self.http.assert_called_once_with("127.0.0.1", 19657, timeout=1)
        self.response.read.assert_not_called()
        self.response.status = 200
        self.response.read.return_value = (
            b'{"service":"PRIVATE","counters":{"unsupported_operations":1}}'
        )
        self.assertIn("Unexpected status response", self.report())
        self.response.read.side_effect = TimeoutError("PRIVATE")
        self.assertIn("Status unavailable", self.report())
        self.assertEqual(self.connection.close.call_count, 3)
        self.session.panel_port = 12345
        self.assertIn("Status unavailable", self.report())
        self.assertEqual(self.http.call_count, 3)

    def test_stopped_profile_checks_expiration_and_sizes_without_connecting(self):
        s = self.session
        s.client_version = "3.58.0"
        self.install()
        s.workers["game"].poll.return_value = 1
        (s.content / "installers/PRIVATE.apk").unlink()
        (s.content / "reference/guild_raid_entry_catalog.json").write_bytes(b"")
        s.cert.mkdir()
        (s.cert / "ca.pem").touch()
        (s.cert / "localhost-cert.pem").touch()
        with patch.object(diagnostics, "_expires_at", side_effect=[0, 10**12]):
            text = self.report("Global")
        for value in (
            "Platform: Windows",
            "Game: 3.58.0 (433)",
            "Backend: Exited",
            "Root CA: Expired",
            "Server certificate: Not expired",
            "Catalogs: Size mismatch: guild_raid_entry_catalog.json",
            "Imported APKs: Missing",
        ):
            self.assertIn(value, text)
        # Match the launcher worker boundary. A malformed PEM can leave an OpenSSL
        # error on the current thread that would interfere with later TLS tests.
        with ThreadPoolExecutor(max_workers=1) as worker:
            self.assertIn("Root CA: Unreadable", worker.submit(self.report, "Global").result())
        self.http.assert_not_called()
