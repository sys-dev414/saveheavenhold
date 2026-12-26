# SPDX-License-Identifier: Apache-2.0
import json
import sqlite3
import sys
import tempfile
import unittest
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from guardian_tales.content.pixel_banner import PixelBanner
from guardian_tales.content.reference import ReferenceData
from guardian_tales.content.static_cache import StaticCache
from guardian_tales.content.versions import client_identity
from guardian_tales.lobby_ui import lobby_notice as notice
from guardian_tales.lobby_ui import (
    lobby_notice_art,
    lobby_notice_details,
    lobby_overview,
    lobby_settings,
)
from guardian_tales.modes.guild.raid_static import (
    compress,
    decode,
    digest,
    records,
)
from guardian_tales.runtime.static_response import respond


class LobbyNoticeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.refs = ReferenceData(self.directory)
        self.stock = {
            "WebNotice": [
                {
                    "Id": 1,
                    "LobbyPopup": json.dumps({"enUS": "old-en", "esES": "old-es"}),
                    "NoticeUrl": {"Test": "old-url", "KakaoGlobal": "old-global"},
                }
            ],
            "NoticeDate": [{"Id": 1}],
        }
        self.body = self.catalog_body()
        self.png = PixelBanner(2, 2, (0, 0, 0)).png()

    def catalog_body(self):
        values = {"untouched": "{}", "webnotice": json.dumps(self.stock), "__checksum__": "base"}
        return compress(
            "".join(f"{k}\n{v}\n11\n{digest(v.encode())}\n" for k, v in values.items()).encode()
        )

    def seed(self, name, request=None):
        def parent(refs, filename, request):
            return self.body if filename == "static_data_get.bin" else b"parent-check"

        return notice.bootstrap_seed(self.refs, name, request, parent, None)

    def configure(self, enabled, generation, **options):
        (self.directory / notice.SETTINGS).write_text(
            json.dumps({"enabled": enabled, "generation": generation, **options}), encoding="utf-8"
        )

    def test_clean_install_publishes_live_settings_without_optional_packages(self):
        stock = self.directory / "static_data_get.bin"
        stock.write_bytes(self.body)
        cards = [
            {"name": "Guild Raid", **lobby_settings.card("Season 1", "Original lineup")},
            {"name": "Orbital Lift", **lobby_settings.card("Floor 52")},
        ]
        with (
            patch.object(lobby_settings, "report", return_value=cards),
            patch.dict(sys.modules, {"PIL": None}),
        ):

            def published_links():
                overlay = records(decode(self.seed("static_data_get.bin")))[1]
                row = json.loads(overlay["webnotice"][1])["WebNotice"][-1]
                self.assertEqual(row["Id"], notice.NOTICE_ID)
                self.assertTrue(
                    json.loads(
                        self.seed("static_data_check.bin", {"Checksum": overlay["__checksum__"][1]})
                    )["UpToDate"]
                )
                return (
                    json.loads(row["LobbyPopup"])["enUS"],
                    row["NoticeUrl"]["Test"].split(":18080/")[1],
                )

            png, detail = published_links()
            first = notice.image(self.directory, png)
            self.assertTrue(first.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertIn(b"Floor 52", notice.image(self.directory, detail))
            cards[1]["summary"] = "Floor 53"
            next_png, next_detail = published_links()
            self.assertNotEqual(first, notice.image(self.directory, next_png))
            self.assertIn(b"Floor 53", notice.image(self.directory, next_detail))
            self.assertFalse((self.directory / notice.SETTINGS).exists())
            self.assertEqual(stock.read_bytes(), self.body)
            self.configure(False, 3)
            self.assertFalse(notice.selection(self.refs)[0])
            self.assertIsNone(notice.image(self.directory, next_png))

    def test_automatic_notice_skips_an_incompatible_catalog(self):
        path = self.directory / "static_data_get.bin"
        self.stock["NoticeDate"].append({"Id": notice.NOTICE_ID})
        for body in (compress(b"[]"), self.catalog_body()):
            with self.subTest(size=len(body)):
                path.write_bytes(body)
                self.assertEqual(self.seed("static_data_check.bin"), b"parent-check")
                self.assertFalse((self.directory / notice.REPORTS).exists())

    def test_entry_uses_the_local_image_in_each_language_and_restores(self):
        self.assertEqual(self.seed("static_data_check.bin"), b"parent-check")
        self.configure(True, 1)
        (self.directory / "lobby_notice_1.png").write_bytes(self.png)
        get = records(decode(self.seed("static_data_get.bin")))[1]
        catalog = json.loads(get["webnotice"][1])
        self.assertEqual(catalog["WebNotice"][:-1], self.stock["WebNotice"])
        self.assertEqual(catalog["NoticeDate"][:-1], self.stock["NoticeDate"])
        new, dates = catalog["WebNotice"][-1], catalog["NoticeDate"][-1]
        media = notice.media_path(1)
        self.assertEqual(json.loads(new["LobbyPopup"]), {"enUS": media, "esES": media})
        self.assertEqual(dates["Id"], new["Id"])
        self.assertLess(dates["From"]["KakaoGlobal"], dates["To"]["KakaoGlobal"])
        self.assertEqual((new["Rewards"], new["NoticeType"]), ([], "None"))
        checksum = get["__checksum__"][1]
        self.assertTrue(
            json.loads(self.seed("static_data_check.bin", {"Checksum": checksum}))["UpToDate"]
        )
        self.configure(False, 2)
        restored = records(decode(self.seed("static_data_get.bin")))[1]
        self.assertFalse(
            json.loads(self.seed("static_data_check.bin", {"Checksum": checksum}))["UpToDate"]
        )
        self.assertEqual(json.loads(restored["webnotice"][1]), self.stock)
        self.assertGreater(restored["webnotice"][2], get["webnotice"][2])
        self.assertEqual(restored["untouched"], get["untouched"])

    def test_only_the_active_image_is_served(self):
        path = notice.media_path(1)
        (self.directory / "lobby_notice_1.png").write_bytes(self.png)
        self.assertIsNone(notice.image(self.directory, path))
        self.configure(True, 1)
        self.assertEqual(notice.image(self.directory, path), self.png)
        self.assertIsNone(notice.image(self.directory, notice.media_path(2)))
        self.assertIsNone(notice.image(self.directory, path + "/../private"))
        self.configure(False, 2)
        self.assertIsNone(notice.image(self.directory, path))

    def test_a_preserved_notice_id_is_never_overwritten(self):
        self.stock["NoticeDate"].append({"Id": notice.NOTICE_ID})
        with self.assertRaisesRegex(ValueError, "already in use"):
            notice.prepare(self.catalog_body(), True, 1)

    def test_configuration_changes_refresh_the_catalog_and_keep_in_flight_links(self):
        self.configure(True, 2, mode="settings")
        cards = [
            {
                "name": "Guild Raid",
                **lobby_settings.card("Season 1", "Custom lineup", [("Boss", "Earth < Fire")]),
            }
        ]
        with patch.object(lobby_settings, "report", return_value=cards):
            first = self.seed("static_data_get.bin")
            self.assertEqual(first, self.seed("static_data_get.bin"))
            catalog = json.loads(records(decode(first))[1]["webnotice"][1])
            new = catalog["WebNotice"][-1]
            self.assertEqual(json.loads(new["LobbyPopup"])["esES"], notice.media_path("settings-2"))
            detail = new["NoticeUrl"]["KakaoGlobal"].split(":18080/")[1]
            self.assertIn(b"Earth &lt; Fire", notice.image(self.directory, detail))
            cards[0]["summary"] = "Season 2"
            second = self.seed("static_data_get.bin")
            self.assertNotEqual(first, second)
            self.assertIn(b"Season 1", notice.image(self.directory, detail))
            self.assertIn(b"Season 2", notice.image(self.directory, detail.replace("-2.", "-3.")))
            self.configure(False, 3, mode="settings")
            self.assertEqual(notice.selection(self.refs), (False, 4))
            self.assertIsNone(notice.image(self.directory, detail))
            (self.directory / "lobby_notice_4.png").write_bytes(self.png)
            self.configure(True, 4)
            self.assertEqual(notice.selection(self.refs), ("4", 5))

    def test_broken_history_recovers_through_real_check_and_get_for_each_client(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        account = SimpleNamespace(profile=lambda: {"User": {"Characters": []}})
        cards = [{"name": "Guild Raid", **lobby_settings.card("Season 1")}]
        path = self.directory / notice.REPORTS
        stock = self.directory / "static_data_get.bin"
        stock.write_bytes(self.body)

        def packet(route, body):
            return respond(
                store,
                {"api": "/static-data/" + route, "sequence_id": 1},
                body,
                lambda refs, name, request: self.body,
            ).body

        for version, damaged in (
            ("3.57.0", b"["),
            ("3.58.0", b"[{}]"),
            ("3.59.0", b'[{"revision":true,"signature":"bad","cards":{}}]'),
        ):
            with (
                self.subTest(version=version),
                patch.object(lobby_settings, "report", return_value=cards),
            ):
                refs = ReferenceData(self.directory)
                refs.client = client_identity(version)
                refs.static_cache = StaticCache(self.directory / "cache")
                store = SimpleNamespace(account=account, db=db, references=refs)
                path.write_bytes(damaged)
                with self.assertLogs(notice.__name__, level="WARNING"):
                    check = json.loads(packet("check-update", {}))
                self.assertEqual(refs.notice_issue, "recovered")
                self.assertIn(damaged, [f.read_bytes() for f in self.directory.glob("*.bak")])
                published = path.read_bytes()
                revision = json.loads(published)[0]["revision"]
                raw = decode(packet("get", {}))
                if version == "3.59.0":
                    self.assertTrue(raw.endswith(b"\n\n\n\n"))
                    raw = raw[:-4].replace(b"\n\n", b"\n") + b"\n"
                tables = records(raw)[1]
                self.assertEqual(tables["__checksum__"][1], check["Checksum"])
                self.assertEqual(tables["untouched"], records(decode(self.body))[1]["untouched"])
                self.assertTrue(
                    json.loads(packet("check-update", {"Checksum": check["Checksum"]}))["UpToDate"]
                )
                self.assertIn(f"settings-{revision}.png", tables["webnotice"][1])
                self.assertEqual(path.read_bytes(), published)
                self.assertEqual(stock.read_bytes(), self.body)
        self.assertEqual(db.total_changes, 0)

    def test_invalid_configuration_stays_intact_and_cdn_never_repairs_files(self):
        path = self.directory / notice.SETTINGS
        (self.directory / "static_data_get.bin").write_bytes(self.body)
        for i, raw in enumerate(
            (b"\xff", b"[]", b'{"enabled":true,"generation":false}', b"[" * 2000)
        ):
            with self.subTest(i=i):
                path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    notice.image(self.directory, notice.media_path(1))
                self.assertEqual(len(list(self.directory.glob("*.bak"))), i)
                self.assertEqual(self.seed("static_data_check.bin"), b"parent-check")
                self.assertEqual(self.seed("static_data_get.bin"), self.body)
                self.assertEqual(self.refs.notice_issue, "skipped")
                self.assertEqual(path.read_bytes(), raw)
                backups = list(self.directory.glob("*.bak"))
                self.assertEqual(len(backups), i + 1)
                self.assertIn(raw, [p.read_bytes() for p in backups])
        self.assertFalse((self.directory / notice.REPORTS).exists())
        self.configure(False, 3)
        self.assertEqual(notice.selection(self.refs), (False, 3))

    def test_repair_keeps_previous_link_and_detects_modified_cards(self):
        self.configure(True, 2, mode="settings")
        cards = [{"name": "Guild Raid", **lobby_settings.card("Season 1")}]
        path = self.directory / notice.REPORTS
        with patch.object(lobby_settings, "report", return_value=cards):
            notice.selection(self.refs)
            cards[0]["summary"] = "Season 2"
            notice.selection(self.refs)
            entries = json.loads(path.read_bytes())
            entries[0]["cards"][0]["summary"] = "broken"
            path.write_text(json.dumps(entries))
            _, revision = notice.selection(self.refs)
            self.assertGreater(revision, 3)
            self.assertEqual(notice.selection(self.refs), (f"settings-{revision}", revision))
            self.assertEqual(json.loads(path.read_bytes())[0]["cards"], cards)
            url = notice.media_path("settings-2").replace(".png", ".html")
            self.assertIn(b"Season 1", notice.image(self.directory, url))
            path.write_text(json.dumps([None, entries[1]]))
            self.assertIn(b"Season 1", notice.image(self.directory, url))
            self.assertEqual(len(list(self.directory.glob("*.bak"))), 1)

    def test_disabled_notice_stays_disabled_during_recovery_and_on_oversized_input(self):
        self.configure(False, 5, mode="settings")
        path = self.directory / notice.REPORTS
        path.write_bytes(b"not JSON")
        with patch.object(lobby_settings, "report", side_effect=AssertionError):
            body = self.seed("static_data_get.bin")
            self.assertEqual(json.loads(records(decode(body))[1]["webnotice"][1]), self.stock)
            self.assertEqual(json.loads(path.read_bytes())[0]["cards"], [])
            self.assertIsNone(notice.image(self.directory, notice.media_path("settings-2")))
            published = path.read_bytes()
            with patch.object(notice.store, "MAX_HISTORY", len(published) - 1):
                self.assertEqual(self.seed("static_data_get.bin"), self.body)
            self.assertEqual(path.read_bytes(), published)

    def test_write_failures_and_unavailable_reports_preserve_inputs(self):
        self.configure(True, 2, mode="settings")
        path = self.directory / notice.REPORTS
        path.write_bytes(b"[")
        cards = [{"name": "Guild Raid", **lobby_settings.card("Season 1")}]
        with patch.object(lobby_settings, "report", return_value=cards) as report:
            for target in ("store._backup", "atomic_write"):
                with patch(f"{notice.__name__}.{target}", side_effect=PermissionError):
                    self.assertEqual(self.seed("static_data_get.bin"), self.body)
                    self.assertEqual(self.seed("static_data_check.bin"), b"parent-check")
                    self.assertEqual(path.read_bytes(), b"[")
            report.side_effect = sqlite3.OperationalError("PRIVATE")
            self.assertEqual(notice.selection(self.refs), (False, 0))
            self.assertEqual(path.read_bytes(), b"[")

    def test_custom_image_and_revision_failures_skip_only_the_local_notice(self):
        self.configure(True, 1)
        path = self.directory / "lobby_notice_1.png"
        self.assertEqual(self.seed("static_data_get.bin"), self.body)
        path.write_bytes(self.png[:-3])
        self.assertEqual(self.seed("static_data_get.bin"), self.body)
        path.write_bytes(self.png)
        self.assertNotEqual(self.seed("static_data_get.bin"), self.body)
        self.configure(False, 2**31 - 1)
        self.assertEqual(self.seed("static_data_check.bin"), b"parent-check")
        self.assertEqual(self.seed("static_data_get.bin"), self.body)

        def failed_parent(*args):
            raise ValueError("Invalid game catalog")

        with self.assertRaisesRegex(ValueError, "Invalid game catalog"):
            notice.bootstrap_seed(self.refs, "static_data_get.bin", {}, failed_parent, None)

    def test_disabled_modes_and_partial_expedition_overrides(self):
        self.assertEqual(lobby_settings.war_card(self.refs)["summary"], "Practice disabled")
        self.assertEqual(lobby_settings.dka_card(self.refs)["summary"], "No practice rotation")
        self.assertEqual(lobby_settings.expedition_card(self.refs)["summary"], "Trial disabled")
        (self.directory / lobby_settings.expedition.TRIAL).touch()
        stages = [
            {
                "stage_id": i,
                "name": f"expedition_battle_chosenone_1_{i}",
                "enemy_level": level,
                "original_level": 80,
                "overridden": i != 3,
            }
            for i, level in enumerate((110, 140, 80), 1)
        ]
        with patch.object(
            lobby_settings.expedition_levels, "level_settings", return_value={"stages": stages}
        ):
            card = lobby_settings.expedition_card(self.refs)
        self.assertEqual(card["summary"], "Enemy levels 110–140")
        self.assertEqual(card["caption"], "2 of 3 stages")
        self.assertEqual(len(card["details"]), 2)

    def test_detail_guide_preserves_navigation_day_and_all_stage_overrides_without_art(self):
        cards = [
            {
                "name": "Dungeon Kingdom Arena",
                **lobby_settings.card(
                    "Rotation 2",
                    "Season 36",
                    [("Day 1", "Fire Slime · Downed"), ("Day 2", "Void Slime · Airborne")],
                    selectedDay=2,
                ),
            },
            {
                "name": "Expedition",
                **lobby_settings.card(
                    "Enemy levels",
                    details=[
                        ("Area 4 · Boss (123)", "Lv. 82 → 140"),
                        ("Event <A> (124)", "Lv. 90 → 140"),
                    ],
                ),
            },
            {"name": "Guild Wars", **lobby_settings.card("Practice disabled")},
        ]
        with patch.object(lobby_notice_details, "heading_art", return_value=""):
            page = lobby_notice_details.detail_page(self.refs, cards).decode()
        self.assertEqual(page.count('type="radio"'), 3)
        for n in range(3):
            self.assertIn(f'<label for="mode-{n}">', page)
            self.assertIn(f'<article id="sheet-{n}"', page)
        self.assertIn('aria-controls="sheet-0" checked', page)
        self.assertIn('Day 2<span class="current">Selected</span>', page)
        self.assertEqual(page.count('<span class="current">'), 1)
        self.assertIn("Airborne", page)
        self.assertIn("<summary>Area 4", page)
        self.assertIn("<summary>Other stages", page)
        self.assertIn("Event &lt;A&gt;<small>124</small>", page)
        self.assertIn("Practice disabled", page)

    def test_next_floor_details_use_effective_level_formation_and_elites(self):
        import sqlite3
        from contextlib import closing

        stock = {
            "level": 80,
            "units": [{"position": 1, "enemy": 8, "origin": 1}],
            "originalElites": {1: 5},
        }
        catalog = {
            "floors": {1001: stock},
            "enemies": [{"id": 8, "name": "Imp"}],
            "eliteNames": {5: "Mortar"},
        }
        with (
            closing(sqlite3.connect(":memory:")) as db,
            patch.object(self.refs, "read_bytes", return_value=b""),
            patch.object(lobby_settings.orbital_boards, "catalog", return_value=catalog),
            patch.object(lobby_settings.orbital_levels, "settings") as settings,
        ):
            db.execute("CREATE TABLE local_account(id INTEGER, profile TEXT)")
            db.execute(
                "INSERT INTO local_account VALUES (1, ?)",
                (json.dumps({"UserProgress": {"TowerInfinity": {"Floor": 1000}}}),),
            )
            settings.return_value = {"level": 90, "boards": {}}
            card = lobby_settings.orbital_card(self.refs, db)
            self.assertEqual(
                card["currentFloor"], {"level": 90, "units": [("Cell 1", "Imp · Mortar")]}
            )
            settings.return_value["boards"]["1001"] = {
                "level": 120,
                "units": [{"enemy": 8, "position": 7, "origin": 1, "elite": None}],
            }
            card = lobby_settings.orbital_card(self.refs, db)
            self.assertEqual(card["currentFloor"], {"level": 120, "units": [("Cell 7", "Imp")]})

    def test_dka_uses_the_slime_sprite_for_the_saved_day_and_variant(self):
        elements = ("None", "Ice", "Light", "Earth", "Darkness", "Fire", "Nebula")
        expected = ("basic", "water", "light", "earth", "dark", "fire", "space")
        days = [{"element": element, "weak_point": "Down"} for element in elements]
        options = {
            "variants": [
                {"id": 1, "season_id": 36, "days": list(reversed(days))},
                {"id": 2, "season_id": 37, "days": days},
            ]
        }
        with (
            patch.object(lobby_settings.punchking, "load_catalog", return_value=options),
            patch.object(lobby_settings.punchking_static, "load_selection") as selection,
        ):
            for day, element in enumerate(expected, 1):
                selection.return_value = {"variant": 2, "day": day}
                card = lobby_settings.dka_card(self.refs)
                self.assertEqual(card["sprite"], f"/dka/slimes/{element}.png")
            self.assertEqual(card["caption"], "Season 37 · Void Slime")
            selection.return_value = None
            self.assertIsNone(lobby_settings.dka_card(self.refs).get("sprite"))

    @unittest.skipUnless(find_spec("PIL"), "Lobby rendering requires Pillow")
    def test_optional_scenery_and_sprites_are_composed_independently(self):
        from PIL import Image

        image = Image.new("RGBA", (50, 50), "red")
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        tile_card = {"name": "Dungeon Kingdom Arena", "sprite": "/dka/slimes/space.png"}

        def resource(path):
            def read(refs):
                if path == tile_card["sprite"]:
                    return buffer.getvalue()
                raise FileNotFoundError(path)

            return read, "image/png"

        with patch("guardian_tales.web_panel.routes.media_resource", side_effect=resource):
            tile, illustrated = lobby_notice_art.mode_illustration(self.refs, tile_card)
            self.assertTrue(illustrated)
            self.assertEqual(tile.getpixel((412, 82)), (255, 0, 0, 255))
            self.assertEqual(tile.getpixel((23, 82)), (28, 46, 65, 255))
            tile, illustrated = lobby_notice_art.mode_illustration(
                self.refs, {"name": "Expedition"}
            )
            self.assertFalse(illustrated)
            self.assertEqual(tile.getpixel((412, 82)), (28, 46, 65, 255))

    def test_notice_tracks_design_and_available_renderer_without_churning_revisions(self):
        self.configure(True, 2, mode="settings")
        cards = [{"name": "Guild Raid", **lobby_settings.card("Season 1")}]
        with (
            patch.object(lobby_settings, "report", return_value=cards),
            patch.object(lobby_notice_art, "renderer", return_value="text") as renderer,
        ):
            self.assertEqual(notice.selection(self.refs), ("settings-2", 2))
            self.assertEqual(notice.selection(self.refs), ("settings-2", 2))
            renderer.return_value = "art"
            self.assertEqual(notice.selection(self.refs), ("settings-3", 3))
            with patch.object(lobby_notice_art, "DESIGN", "next-design"):
                self.assertEqual(notice.selection(self.refs), ("settings-4", 4))
                self.assertEqual(notice.selection(self.refs), ("settings-4", 4))
        snapshots = json.loads((self.directory / notice.REPORTS).read_bytes())
        self.assertEqual([s["revision"] for s in snapshots], [4, 3])

    def test_temporary_art_failure_does_not_cache_fallback(self):
        data = json.dumps([{"name": "Guild Raid", **lobby_settings.card("Season 5")}])
        with (
            patch.object(lobby_notice_art, "renderer", return_value="art"),
            patch.object(lobby_notice_art, "banner", side_effect=[OSError(), b"restored"]),
        ):
            with self.assertLogs(lobby_notice_art.__name__, level="WARNING"):
                text = lobby_notice_art.render(self.directory, data, "png", 5)
            self.assertTrue(text.startswith(b"\x89PNG"))
            self.assertEqual(lobby_notice_art.render(self.directory, data, "png", 5), b"restored")

    def test_overview_isolates_failed_modes_and_keeps_account_in_details(self):
        with (
            patch.object(lobby_overview, "read_profile", return_value={"User": {}}),
            patch.object(
                lobby_overview, "account_card", return_value=lobby_settings.card("Guardian Lv. 100")
            ),
            patch.object(lobby_overview, "towers_card", side_effect=ValueError),
            self.assertLogs(lobby_settings.__name__, level="WARNING"),
        ):
            cards = lobby_settings.report(self.refs, None)
        self.assertEqual(
            [c["name"] for c in lobby_notice_art.overview(cards)],
            [
                "Guild Raid",
                "Dungeon Kingdom Arena",
                "Colosseum",
                "Guild Wars",
                "Meteor Excavation",
                "Kama-ZONE",
                "Expedition",
                "Towers",
                "Orbital Lift",
                "Tetis",
            ],
        )
        self.assertEqual(cards[7]["status"], "Unavailable")
        self.assertNotIn("Original boss", lobby_notice_art.compact(cards[7]))
        self.assertEqual(cards[-1]["name"], "Account")
        with patch.dict(sys.modules, {"PIL": None}):
            html = lobby_notice_details.detail_page(self.refs, cards)
        self.assertEqual(html.count(b"<article "), 11)
        self.assertIn(b"Guardian Lv. 100", html)

    def test_dka_record_only_for_matching_practice_and_guild(self):
        profile = {"GuildMember": {"GuildId": 8}}
        selection = {"variant": 1, "day": 1, "practice_revision": 7}
        variant = {"days": [{"id": 18}], "season_id": 39}
        state = {
            "key": [8, 39, 1, 1, 7],
            "record": {"Damage": 15000, "Score": 4000, "Characters": []},
        }
        with patch.object(lobby_overview.solo_dungeons, "active", return_value=state):

            def best():
                return lobby_overview.arena_best(
                    self.refs, object(), profile, selection, variant, False
                )

            self.assertEqual(best(), {"damage": 15000, "score": 4000, "portraits": []})
            selection["practice_revision"] = 8
            self.assertEqual(best(), {})
            selection["practice_revision"] = 7
            profile["GuildMember"]["GuildId"] = 10
            self.assertEqual(best(), {})

    def test_move_displays_variant_and_escapes_rival_names(self):
        raid = {
            "name": "Guild Raid",
            **lobby_settings.card("Season 11", details=[("Boss", "Light")], attacks=[(1000, True)]),
        }
        team = {"name": "A <script> & B", "auto": True, "faces": []}
        arena = {"name": "Colosseum", **lobby_settings.card("Custom", teams=[team])}
        with patch.dict(sys.modules, {"PIL": None}):
            html = lobby_notice_details.detail_page(self.refs, [raid, arena]).decode()
        self.assertIn("1,000 ATK", html)
        self.assertIn("JP", html)
        self.assertIn("A &lt;script&gt; &amp; B", html)
        self.assertIn("Auto", html)
        self.assertNotIn("<script", html)
