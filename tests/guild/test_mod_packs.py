# SPDX-License-Identifier: Apache-2.0
"""Exercise pack import, publication and removal without a game installation."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from guardian_tales.content.versions import client_identity
from guardian_tales.modes import mod_packs
from guardian_tales.modes.guild import guild_raid
from guardian_tales.modes.guild.raid_static import compress, decode, digest, records
from guardian_tales.runtime.bootstrap import BootstrapSession, GuestStore
from guardian_tales.web_panel.server import WebPanel
from tests.account.test_snapshots import request
from tests.guild.test_guild_raid import synthetic_catalog, synthetic_static


class ModPackTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.scripts = root / "resources/files/GameScript"
        (self.scripts / "stageeventcontrollers").mkdir(parents=True)
        for folder in (self.scripts, self.scripts / "stageeventcontrollers"):
            (folder / "SwitchPartyMember.encrypted").touch()
        refs = root / "reference"
        refs.mkdir()
        catalog = synthetic_catalog()
        (refs / guild_raid.CATALOG).write_text(json.dumps(catalog))
        ids = {row["stage_id"] for season in catalog["seasons"] for row in season["bosses"]}
        self.stages = [
            {"Id": key, "Event": ["GuildRaid.lua", "Keep.lua"], "FieldMusicName": "boss"}
            for key in sorted(ids)
        ] + [
            {"Id": 102010003, "Event": ["StoryHell"], "PartyLimit": 3},
            {"Id": 10, "Event": ["SwitchPartyMember.lua"], "CombatMusicName": "bgm_arena_main"},
            {"Id": 11, "Event": ["GuildRaid.lua"]},
        ]
        lines, _ = records(decode(synthetic_static(catalog)))
        content = json.dumps(self.stages)
        lines[:0] = ["stages\n", content + "\n", "7\n", digest(content.encode()) + "\n"]
        self.original = compress("".join(lines).encode())
        self.source = refs / "static_data_get.bin"
        self.source.write_bytes(self.original)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        store = GuestStore(self.db, refs)
        self.refs = store.references
        self.session = BootstrapSession(store)
        self.session.signed_in = True
        packs = {pack["id"]: pack for pack in mod_packs.state(self.refs)["available"]}
        self.first = dict(
            format=1,
            id="raid-hell-first",
            name="Hell first",
            changes={"raidPartySwitch": "hell4-first"},
        )
        self.hell = packs["raid-hell-four"]
        self.local = packs["raid-local-client"]
        self.switch = packs["raid-hero-switch"]
        self.music = packs["raid-arena-music"]

    def submit(self, revision, pack):
        mod_packs.apply(self.refs, dict(action="apply", revision=revision, pack=pack))

    def remove(self, revision, pack):
        mod_packs.apply(self.refs, dict(action="remove", revision=revision, id=pack["id"]))

    def served(self):
        packet = self.session.handle(request("/static-data/get", {"ClientVersions": {}}))
        tables = records(decode(packet.body))[1]
        checksum = tables["__checksum__"][1]
        for value in (checksum, "old"):
            check = request("/static-data/check-update", {"Checksum": value})
            result = json.loads(self.session.handle(check).body)
            self.assertEqual(result["UpToDate"], value == checksum)
            self.assertEqual(result["Checksum"], checksum)
        return tables

    def test_layers_follow_season_and_restore_parent_without_account_writes(self):
        self.db.execute("PRAGMA query_only=ON")
        before = self.db.total_changes
        guild_raid.select_season(self.refs, 1)
        stock = self.served()
        self.submit(0, self.switch)
        first = self.served()
        rows = json.loads(first["stages"][1])
        self.assertEqual(rows[-3:], self.stages[-3:])
        for row in rows[:-3]:
            self.assertEqual(row["Event"], ["GuildRaid.lua", "Keep.lua", "SwitchPartyMember.lua"])
        self.assertEqual(first["seasondate"], stock["seasondate"])
        self.submit(1, self.music)
        guild_raid.select_season(self.refs, 2)
        both = self.served()
        self.assertNotEqual(both["seasondate"], stock["seasondate"])
        self.assertEqual(json.loads(both["stages"][1])[0]["Event"], rows[0]["Event"])
        self.remove(2, self.switch)
        music = self.served()
        row = json.loads(music["stages"][1])[0]
        self.assertEqual(row["Event"], self.stages[0]["Event"])
        self.assertEqual(row["CombatMusicName"], "bgm_arena_main")
        self.assertEqual(row["FieldMusicName"], "bgm_arena_main")
        self.remove(3, self.music)
        restored = self.served()
        self.assertEqual(restored["stages"][1], stock["stages"][1])
        self.assertEqual(restored["seasondate"], both["seasondate"])
        self.assertGreater(restored["stages"][2], music["stages"][2])
        self.assertNotEqual(restored["__checksum__"][1], music["__checksum__"][1])
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertEqual(self.db.total_changes, before)

    def test_hell_four_replaces_story_test_keeps_music_and_restores_parent(self):
        self.submit(0, self.switch)
        self.submit(1, self.music)
        first = self.served()
        (self.scripts / "SwitchPartyMember.encrypted").unlink()
        replace = dict(action="replaceSwitch", revision=2, pack=self.hell)
        mod_packs.apply(self.refs, replace)
        with self.assertRaises(mod_packs.Changed):
            mod_packs.apply(self.refs, replace)
        updated = self.served()
        self.assertGreater(updated["stages"][2], first["stages"][2])
        rows = json.loads(updated["stages"][1])
        for row in rows[:-3]:
            self.assertEqual(row["Event"], ["GuildRaid.lua", "Keep.lua", "StoryHell"])
            self.assertEqual(row["PartyLimit"], 4)
            self.assertEqual(row["CombatMusicName"], "bgm_arena_main")
        self.assertEqual(rows[-3:], self.stages[-3:])
        self.remove(3, self.hell)
        self.assertEqual(mod_packs.selection(self.refs), (self.music["changes"], 4))
        self.remove(4, self.music)
        self.assertEqual(json.loads(self.served()["stages"][1]), self.stages)

    def test_local_client_flag_replaces_other_switches_without_rewriting_stages(self):
        with self.assertRaisesRegex(ValueError, "3.58.0"):
            self.submit(0, self.local)
        with patch.object(self.refs, "client", client_identity("3.58.0")):
            original = records(decode(self.original))[1]["stages"][1]
            self.submit(0, self.hell)
            self.assertNotEqual(self.served()["stages"][1], original)
            with self.assertRaisesRegex(ValueError, "same ID or effect"):
                self.submit(1, self.local)
            mod_packs.apply(self.refs, dict(action="replaceSwitch", revision=1, pack=self.local))
            self.assertEqual(
                mod_packs.selection(self.refs), ({"raidPartySwitch": "local-client"}, 2)
            )
            self.assertEqual(self.served()["stages"][1], original)
            with self.assertRaisesRegex(ValueError, "same ID or effect"):
                self.submit(2, self.switch)
            self.submit(2, self.music)
            both = self.served()["stages"][1]
            row = json.loads(both)[0]
            self.assertEqual(row["CombatMusicName"], "bgm_arena_main")
            self.assertEqual(row["Event"], self.stages[0]["Event"])
            self.remove(3, self.local)
            self.assertEqual(self.served()["stages"][1], both)
            self.remove(4, self.music)
            self.assertEqual(self.served()["stages"][1], original)

    def test_retired_hell_first_cannot_be_applied_or_replace_an_existing_pack(self):
        self.assertNotIn(
            self.first["id"], [p["id"] for p in mod_packs.state(self.refs)["available"]]
        )
        with self.assertRaisesRegex(ValueError, "Hell first is disabled"):
            self.submit(0, dict(self.first, id="renamed"))
        self.submit(0, self.hell)
        with self.assertRaisesRegex(ValueError, "Hell first is disabled"):
            mod_packs.apply(self.refs, dict(action="replaceSwitch", revision=1, pack=self.first))
        self.assertEqual(mod_packs.load(self.refs), {"active": [self.hell], "revision": 1})

    def test_retired_selection_restores_raid_preserves_music_and_remains_removable(self):
        path = self.refs.directory / mod_packs.SELECTION
        path.write_text(json.dumps({"revision": 3, "active": [self.first]}))
        restored = self.served()
        self.assertEqual(json.loads(restored["stages"][1]), self.stages)
        original = records(decode(self.original))[1]
        previous = max(original["stages"][2], original["__checksum__"][2]) + 3
        self.assertGreater(restored["stages"][2], previous)
        custom = dict(self.first, changes={**self.first["changes"], **self.music["changes"]})
        path.write_text(json.dumps({"revision": 4, "active": [custom]}))
        self.assertEqual(mod_packs.selection(self.refs), (self.music["changes"], 4))
        row = json.loads(self.served()["stages"][1])[0]
        self.assertEqual(row["Event"], self.stages[0]["Event"])
        self.assertEqual(row["CombatMusicName"], "bgm_arena_main")
        self.remove(4, custom)
        self.assertEqual(mod_packs.load(self.refs), {"active": [], "revision": 5})

    def test_hell_four_requires_native_example_and_cannot_replace_combined_packs(self):
        tables = records(decode(self.original))[1]
        tables["stages"] = (0, json.dumps(self.stages[:-3]), 7)
        with self.assertRaisesRegex(ValueError, "three-hero Hell"):
            mod_packs.stage_content(tables, self.hell["changes"])
        custom = dict(self.switch, changes={**self.switch["changes"], **self.music["changes"]})
        self.submit(0, custom)
        with self.assertRaisesRegex(ValueError, "standalone"):
            mod_packs.apply(self.refs, dict(action="replaceSwitch", revision=1, pack=self.hell))
        self.assertEqual(mod_packs.load(self.refs)["active"], [custom])

    def test_rejections_do_not_publish_and_missing_resources_do_not_block_removal(self):
        for pack in (
            dict(self.switch, format=True),
            dict(self.switch, id="../test"),
            dict(self.switch, code="file"),
            dict(self.switch, changes={"raidPartySwitch": 1}),
            dict(self.switch, changes={"raidPartySwitch": "Other.lua"}),
            dict(self.music, changes={"raidMusic": "../test"}),
            dict(self.music, changes={"event": "Other.lua"}),
            dict(self.music, changes={}),
        ):
            with self.subTest(pack=pack), self.assertRaises(ValueError):
                self.submit(0, pack)
        script = self.scripts / "SwitchPartyMember.encrypted"
        script.unlink()
        with self.assertRaisesRegex(ValueError, "scripts"):
            self.submit(0, self.switch)
        self.assertFalse((self.refs.directory / mod_packs.SELECTION).exists())
        self.submit(0, self.music)
        with self.assertRaisesRegex(ValueError, "same ID or effect"):
            self.submit(1, dict(self.music, id="second"))
        script.touch()
        with (
            patch.object(mod_packs, "atomic_write", side_effect=OSError),
            self.assertRaises(OSError),
        ):
            self.submit(1, self.switch)
        self.assertEqual(mod_packs.load(self.refs), {"revision": 1, "active": [self.music]})
        self.source.unlink()
        self.remove(1, self.music)
        self.assertEqual(mod_packs.selection(self.refs), ({}, 2))

    def test_web_panel_import_stale_revision_and_remove(self):
        server = WebPanel(self.refs, 0)
        server.start()
        self.addCleanup(server.stop)
        origin = f"http://127.0.0.1:{server.server_port}"

        def call(body=None):
            headers = {"Origin": origin, "Content-Type": "application/json"}
            data = json.dumps(body).encode() if body else None
            with urlopen(Request(origin + "/api/mods", data=data, headers=headers), timeout=5) as r:
                return json.load(r)

        for path, marker in (
            ("/mods", b"Load JSON"),
            ("/mods", b"separate local Global 3.58.0 test client"),
            ("/mods", b"Local client v1 closed at startup"),
            ("/mods.js", b"/api/mods"),
            ("/mods.js", b"local-client"),
            ("/raid", b"/mods"),
        ):
            with urlopen(origin + path, timeout=5) as response:
                self.assertIn(marker, response.read())
        self.assertIn(self.switch, call()["available"])
        self.assertIn(self.hell, call()["available"])
        self.assertIn(self.local, call()["available"])
        custom = dict(
            self.switch, id="custom", changes={"raidPartySwitch": True, **self.music["changes"]}
        )
        body = dict(action="apply", revision=0, pack=custom)
        self.assertEqual(call(body), {"applied": True})
        self.assertEqual(call()["active"], [custom])
        with self.assertRaises(HTTPError) as stale:
            call(body)
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        call(dict(action="remove", revision=1, id="custom"))
        self.assertEqual(call()["active"], [])
        call(dict(action="apply", revision=2, pack=self.switch))
        call(dict(action="replaceSwitch", revision=3, pack=self.hell))
        self.assertEqual(call()["active"], [self.hell])
