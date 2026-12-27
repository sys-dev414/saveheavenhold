# SPDX-License-Identifier: Apache-2.0
"""Exercise the local panel against a synthetic catalog and disposable working save."""

import base64
import gzip
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import tomllib
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from io import StringIO
from pathlib import Path
from threading import Barrier, Thread
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from guardian_tales.accounts.account import AccountStore
from guardian_tales.accounts.snapshots import CLIENT, preserved_read
from guardian_tales.administration import test_item_static
from guardian_tales.content import static_tables
from guardian_tales.content.native_rows import binary_rows, pack_rows
from guardian_tales.content.reference import ReferenceData
from guardian_tales.heroes import experimental_static
from guardian_tales.heroes.awakening_catalog import Node, Tree
from guardian_tales.heroes.characters import new_character
from guardian_tales.inventory import custom_weapons
from guardian_tales.inventory_panel import server, startup
from guardian_tales.inventory_panel.application import InventoryApplication
from guardian_tales.inventory_panel.equipment import english_inventory_names
from guardian_tales.inventory_panel.equipment_ribbons import (
    completed_weapon_books,
    equipment_ribbons,
)
from guardian_tales.inventory_panel.server import InventoryServer
from guardian_tales.modes.guild.raid_static import compress, digest
from guardian_tales.panel_common import labels as panel_labels
from guardian_tales.panel_common.art_cache import cached_art
from guardian_tales.runtime.service_control import register
from guardian_tales.runtime.state_lock import StateLock
from guardian_tales.settlement.basecamp import MASTERY_POINTS
from guardian_tales.web_panel.server import WebPanel


def prepare_inventory(root):
    pool = dict(OptionId=7, Probability=1, MinLevel=1, MaxLevel=3)
    option = dict(OptionId=7, Level=1, Locked=False)
    catalog = {
        "items": [
            dict(
                Id=88,
                Type="merch",
                Name="merch_figure_unique",
                NameWithoutRarity="merch_figure",
                Rarity=4,
                OriginRarity=1,
                SpriteName={"default": "merch_figure"},
            ),
            dict(Id=89, Type="merchenhance", Name="merch_clay"),
            dict(
                Id=90,
                Type="merch",
                Name="merch_ship_rare",
                NameWithoutRarity="merch_ship",
                GroupId=90,
                Rarity=1,
                OriginRarity=1,
                Craftable=True,
                EvolveTo=91,
            ),
            dict(
                Id=91,
                Type="merch",
                Name="merch_ship_unique",
                NameWithoutRarity="merch_ship",
                GroupId=90,
                Rarity=2,
                OriginRarity=1,
                Craftable=False,
                EvolveTo=0,
            ),
            dict(Id=1, Name="test_ticket", Type="ticket", MaxCount=10),
            dict(Id=300, Name="test_jewel", Type="jewel"),
            dict(Id=2, Name="test_card", Type="card"),
            dict(
                Id=40001, Name="orb_old_man", Type="orb", StaticOptions=[dict(OptionId=7, Level=6)]
            ),
            dict(Id=40002, Name="orb_runner", Type="orb"),
            dict(Id=10001, Name="blue_knight", Type="costume", TargetCharacterIds=[1, 2]),
            dict(Id=10002, Name="student", Type="costume", TargetCharacterIds=[1, 2]),
            dict(Id=10003, Name="hidden", Type="costume", SortingNumber=-1),
            dict(Id=10004, Name="future", Type="costume", VersionFrom={"KakaoGlobal": "v999.0"}),
            dict(Id=130001, Name="mecha", Type="equipcostume", TargetWeaponType="onehandsword"),
            dict(Id=130002, Name="pencil", Type="equipcostume", TargetWeaponType="staff"),
            dict(Id=170001, Name="gale", Type="supercostume", TargetCharacterIds=[1]),
            dict(
                Id=170002, Name="queen", Type="supercostume", TargetCharacterIds=[2], IsSpecial=True
            ),
            dict(Id=40003, Name="orb_hidden", Type="orb", SortingNumber=-1),
            dict(Id=40004, Name="orb_future", Type="orb", VersionFrom={"KakaoGlobal": "v999.0"}),
            dict(Id=40005, Name="orb_pupil", Type="orb"),
            dict(Id=40006, Name="orb_boat", Type="orb"),
            *(
                dict(
                    Id=ident,
                    Name=name,
                    Type="orb",
                    SortingNumber=-1,
                    SpriteName={"default": name},
                    StaticOptions=[dict(OptionId=7, Level=6)],
                )
                for ident, name in ((40007, "orb_poacher"), (40085, "orb_cheese_merchant"))
            ),
            dict(Id=6, Name="exp_hammer_1_rare", Type="enhancehammer", Level=19, Rarity=1),
            dict(Id=7, Name="limitbreak_hammer_legend", Type="limitbreakhammer", Rarity=3),
            dict(
                Id=8, Name="limitbreak_hammer_epic", Type="limitbreakhammer", Rarity=4, MaxCount=6
            ),
            dict(Id=9, Name="hammer_box", Type="gachaitem"),
            dict(
                Id=10,
                Name="test_shield",
                Type="weapon",
                WeaponType="shield",
                Rarity=4,
                OriginRarity=4,
                Limited=False,
                SortingNumber=400,
                MinOptions=0,
                MaxOptions=0,
            ),
            dict(Id=70014, Name="spiritStone", Type="goods"),
            dict(Id=70004, Name="experience", Type="goods"),
            dict(Id=70028, Name="jewel_powder", Type="goods"),
            dict(Id=70034, Name="dream_mythstone", Type="goods", MaxCount=800),
            dict(Id=71001, Name="purple_coin_1", Type="goods"),
            dict(Id=71002, Name="purple_coin_2", Type="goods"),
            dict(Id=76005, Name="coop_expedition_coin_2", Type="goods"),
            dict(Id=77004, Name="ic_rogue_chess_coin_01_4", Type="goods"),
            dict(Id=80001, Name="evolve_stone_archer", Type="evolve_stone", StoneType="HeroEvolve"),
            dict(Id=80002, Name="evolve_stone_knight", Type="evolve_stone", StoneType="HeroEvolve"),
            dict(Id=81000, Name="evolve_stone_rare", Type="evolve_stone", StoneType="HeroEvolve"),
            dict(Id=85001, Name="myth_stone_archer", Type="evolve_stone", StoneType="HeroMyth"),
            dict(Id=85002, Name="myth_stone_knight", Type="evolve_stone", StoneType="HeroMyth"),
            dict(
                Id=110007,
                Name="summon_ticket",
                Type="ticket",
                MaxCount=40,
                SpriteName={"default": "ic_drone_controller"},
            ),
            dict(
                Id=110015,
                Name="selectable_summon_ticket",
                Type="ticket",
                SpriteName={"default": "ic_drone_controller_2"},
            ),
            dict(
                Id=3,
                Name="test_ring",
                Type="weapon",
                WeaponType="accessory",
                OriginRarity=4,
                Summonable=True,
                Limited=False,
                Rarity=4,
                Options=[pool],
                MinOptions=1,
                MaxOptions=1,
            ),
            dict(
                Id=4,
                Name="test_relic",
                NameWithoutRarity="relic_scripture",
                Type="relic",
                OriginRarity=4,
                BaseOptions=[[pool]],
                ChangeOptions=[[pool]],
            ),
            dict(
                Id=5,
                Name="test_sword",
                SpriteName={"default": "sword"},
                Type="weapon",
                WeaponType="onehandsword",
                OriginRarity=4,
                Summonable=True,
                Limited=False,
                Rarity=4,
                ExclusiveCharacterId=1,
                Options=[pool],
                MinOptions=1,
                MaxOptions=1,
                EngraveRandomOptions=[dict(OptionId=8, Level=n) for n in (15, 9, 3)],
                EngraveStaticOptions=[dict(OptionId=7, Level=1)],
            ),
        ],
        "heroes": [
            dict(
                Id=1,
                OriginId=1,
                Rank=2,
                PortraitAssetName="swordsman",
                Playable=True,
                EvolvingStoneId=81000,
            ),
            dict(Id=2, OriginId=1, Rank=6, PortraitAssetName="swordsman_myth"),
            dict(
                Id=3,
                OriginId=1,
                Rank=4,
                PortraitAssetName="swordsman",
                Playable=True,
                EvolvingStoneId=81000,
            ),
            dict(
                Id=4,
                OriginId=4,
                Rank=2,
                PortraitAssetName="archer",
                Playable=True,
                EvolvingStoneId=80001,
            ),
            dict(
                Id=5,
                OriginId=5,
                Rank=2,
                PortraitAssetName="healer",
                Playable=True,
                EvolvingStoneId=81000,
            ),
        ],
        "buffs": [],
        "merch": {
            "Constants": {"MaxMerchInventory": 3},
            "MerchRecipes": [{"CraftProbabilities": [{"Probability": 1, "MerchIds": [90]}]}],
            "MerchEvolves": [
                dict(ProgressNeeded=[10, 0, 0]),
                dict(ProgressNeeded=[20, 30, 0]),
                dict(ProgressNeeded=[30, 40, 50]),
            ],
            "MerchLevels": [
                dict(Level=0, ExpNeeded=[10, 20, 40]),
                dict(Level=1, ExpNeeded=[0, 0, 0]),
            ],
        },
        "constants": {"DefaultInventoryLimit": 8, "DefaultRelicInventoryLimit": 3},
        "options": [
            dict(
                Id=10,
                Name="test_warrior_atk",
                Class="TotalAttackScale",
                CoopClassType="Melee",
                AttackScaleAdd=0.001,
            ),
            dict(Id=7, Name="relic_base_hp_scale", Class="HpScale", HpScaleAdd=0.01),
            dict(Id=8, Name="test_atk", Class="TotalAttackScale", AttackScaleAdd=0.01),
        ],
        "guardianlevel": {
            "GuardianSkill": [dict(SkillId=101, SkillCategoryId=1, OptionId=[10])],
            "GuardianSkillLevel": [
                dict(SkillLevel=1, OptionLevel=1),
                dict(SkillLevel=11, OptionLevel=21),
            ],
        },
        "weaponenhance": {
            "Constants": dict(
                WeaponMaxLimitBreak=3,
                WeaponEngravingCeiling=3,
                WeaponEngravingLevelRequirement=2,
                WeaponLimitBreakCoef=3,
                WeaponEngraveCoef=15,
                WeaponMythCoef=20,
            ),
            "LevelExps": [dict(Level=i, TotalExps=50 * (i + 1)) for i in range(150)],
            "WeaponEngraveOptionProbability": [
                dict(CeilingCount=i, OptionWeights=weights)
                for i, weights in enumerate(([1, 1, 1], [1, 1, 1], [1, 0, 0]))
            ],
        },
        "__checksum__": {},
    }
    sword = next(item for item in catalog["items"] if item["Id"] == 5)
    catalog["items"].append(dict(sword, Id=50, Name="test_myth_sword", Rarity=5))
    catalog["items"].extend(
        [
            dict(sword, Id=51, Name="internal_weapon", Summonable=False, SortingNumber=-1),
            dict(sword, Id=52, Name="limited_weapon", Limited=True),
            dict(sword, Id=53, Name="npc_weapon", WeaponType="custom"),
            dict(sword, Id=54, Name="future_weapon", VersionFrom={"KakaoGlobal": "v999.0"}),
            dict(sword, Id=55, Name="invalid_weapon", MinOptions=3),
            dict(sword, Id=56, Name="eu_myth_sword", Rarity=5, Summonable=False),
        ]
    )
    collab_sword = dict(
        sword,
        Id=57,
        Name="collab_sword_epic",
        NameWithoutRarity="collab_sword",
        Limited=True,
        CollaborationId=6,
        Summonable=False,
        SortingNumber=101,
    )
    catalog["items"].extend(
        [
            dict(collab_sword, EvolveTo={"KakaoGlobal": 58}),
            dict(collab_sword, Id=58, Name="collab_sword_myth", Rarity=5),
            dict(collab_sword, Id=59, Name="collab_internal", SortingNumber=-1),
        ]
    )
    sword["EvolveTo"] = {"Default": 50, "KakaoGlobal": 56}
    hidden = dict(
        Type="weapon",
        WeaponType="onehandsword",
        Rarity=0,
        OriginRarity=0,
        SortingNumber=-1,
        Summonable=False,
        Limited=False,
        MinOptions=0,
        MaxOptions=0,
    )
    catalog["items"].extend(
        [
            dict(
                hidden,
                Id=9010110,
                Name="master_sword_normal",
                SpriteName={"default": "master_sword"},
                Damage=8333.333,
                SuperBattleAction="SuperLaser:MasterBladeBeam",
            ),
            dict(
                hidden,
                Id=9010274,
                Name="magma_sword_epic",
                Rarity=4,
                OriginRarity=3,
                Options=[pool],
                MinOptions=1,
                MaxOptions=1,
            ),
            dict(hidden, Id=9010120, Name="changed_name"),
            dict(hidden, Id=9010130, Name="basic_sword_normal", SortingNumber=1, Summonable=True),
            dict(hidden, Id=9010999, Name="unreviewed_internal"),
            dict(
                hidden,
                Id=9020100,
                Name="oni_twohand_club_normal",
                WeaponType="twohandsword",
                Damage=0,
                Defense=6,
            ),
        ]
    )
    relic = next(item for item in catalog["items"] if item["Id"] == 4)
    catalog["items"].extend(
        [
            dict(
                relic, Id=61, Name="scripture_normal", OriginRarity=0, BaseOptions=[[pool], [], []]
            ),
            dict(relic, Id=62, Name="internal_relic", NameWithoutRarity="internal"),
            dict(relic, Id=63, Name="future_relic", VersionFrom={"KakaoGlobal": "v999.0"}),
        ]
    )
    records = []
    for key, value in catalog.items():
        content = json.dumps(value)
        records.extend((key, content, "1", digest(content.encode())))
    (root / "static_data_get.bin").write_bytes(compress(("\n".join(records) + "\n").encode()))
    profile = {
        "User": {
            "Id": 1,
            "Cas": 10,
            "Characters": [],
            "ItemWeapons": [
                dict(
                    Id=11,
                    ItemId=3,
                    Experience=0,
                    Locked=True,
                    Amount=1,
                    Options=[dict(option, OptionSource=0)],
                ),
                dict(
                    Id=15,
                    ItemId=5,
                    Experience=100,
                    LimitBreaks=1,
                    EngraveCeiling=0,
                    EngraveOptions=[],
                    Locked=True,
                    Amount=1,
                    Options=[dict(option, OptionSource=0)],
                ),
            ],
            "ItemMiscs": [
                dict(
                    Id=12,
                    ItemId=4,
                    Locked=False,
                    Amount=1,
                    RelicOptions=[dict(option, OptionSource=1), dict(option, OptionSource=2)],
                )
            ],
            "ItemStackables": [
                dict(Id=13, ItemId=1, Amount=5, Locked=False),
                dict(Id=14, ItemId=2, Amount=1, Locked=False),
                dict(Id=16, ItemId=6, Amount=11, Locked=False),
                dict(Id=17, ItemId=7, Amount=4, Locked=False),
                dict(Id=18, ItemId=8, Amount=2, Locked=True),
                dict(Id=19, ItemId=9, Amount=9, Locked=False),
                dict(Id=20, ItemId=8, Amount=1, Locked=False),
            ],
        }
    }
    database = root / "server.sqlite3"
    with closing(sqlite3.connect(database)) as db, db:
        db.execute(
            "CREATE TABLE local_account (id INTEGER PRIMARY KEY, schema_version INTEGER, profile TEXT)"
        )
        db.execute("INSERT INTO local_account VALUES(1, 3, ?)", (json.dumps(profile),))
    return database


def seed_mastery(root, balance=500):
    skills = {str(group * 100 + index): group for group in range(1, 5) for index in (1, 2)}
    catalog = dict(
        client=CLIENT, portal_specs=[9001], skills=skills, level_costs=list(range(2, 14))
    )
    (root / "guardian_mastery_catalog.json").write_text(json.dumps(catalog))
    village = dict(UserId=1, Buildings=[dict(SpecId=9001, Status=2)])
    reads = {"/lobby-village/enter": {"value": {"UserLobbyVillage": village}}}
    with closing(sqlite3.connect(root / "server.sqlite3")) as db, db:
        db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
        db.execute("INSERT INTO imported_account VALUES(1,?)", (json.dumps(reads),))
        profile = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
        user = profile["User"]
        user.update(
            GuardianMasteryLevel=96,
            Options={
                "GuardianMastery": {
                    "GuardianMasterySkill": dict.fromkeys(skills, 12),
                    "SkillNextResetTime": "2099-01-01T00:00:00+00:00",
                }
            },
            Assets=[
                dict(Id=MASTERY_POINTS, Amount=balance, Spent=719),
                dict(Id=70003, Amount=0, Spent=20),
            ],
        )
        db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
    return profile, dict.fromkeys(skills, 12)


class InventoryStartupTests(unittest.TestCase):
    def test_startup_verifies_the_source_item_table_once_for_display_and_grants(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        database = prepare_inventory(root)
        with patch.object(
            static_tables, "record_bytes", wraps=static_tables.record_bytes
        ) as verify:
            application = InventoryApplication(database, ReferenceData(root))
        self.assertEqual(sum(call.args[0] == "items" for call in verify.call_args_list), 1)
        self.assertIn(57, application.catalog.specs)
        self.assertIn(57, application.equipment_grants.items)

    def test_label_lookups_share_only_matching_contents_and_requested_keys(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        refs = ReferenceData(root)
        path = root / "strings-bin-enUS"
        preferred = root / "andras-trial-strings-test.bin"
        keys = {"weapon": 201, "spell": 202, "missing": 203}

        def table(title):
            return base64.b64decode(pack_rows([(1, 201, title), (2, 202, b"Fire")]))

        with (
            patch.object(panel_labels, "binary_name_hash", side_effect=keys.__getitem__),
            patch.object(
                panel_labels, "read_binary_rows", wraps=panel_labels.read_binary_rows
            ) as parse,
        ):

            def lookup(names):
                return panel_labels.english_labels(refs, "test", names)

            self.assertEqual(lookup(["weapon"]), {})
            path.write_bytes(table(b"Axe"))
            original_stat = path.stat()
            with ThreadPoolExecutor(max_workers=4) as pool:
                matches = list(pool.map(lookup, [["weapon", "missing"], ["missing", "weapon"]] * 4))
            self.assertEqual(matches, [{"weapon": "Axe"}] * 8)
            self.assertEqual(parse.call_count, 1)
            matches[0]["weapon"] = "changed"
            self.assertEqual(lookup(["missing", "weapon"]), {"weapon": "Axe"})
            self.assertEqual(lookup(["spell"]), {"spell": "Fire"})
            self.assertEqual(parse.call_count, 2)

            path.write_bytes(table(b"Bow"))
            os.utime(path, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
            self.assertEqual(path.stat().st_size, original_stat.st_size)
            self.assertEqual(lookup(["missing", "weapon"]), {"weapon": "Bow"})
            preferred.write_bytes(b"broken")
            self.assertEqual(lookup(["weapon"]), {})
            preferred.unlink()
            self.assertEqual(lookup(["weapon"]), {"weapon": "Bow"})

    def test_inventory_card_and_hero_names_from_installed_resource(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        refs = ReferenceData(root / "reference")
        source = root / "resources/files/static_data/strings-bin-enUS"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"resource")
        specs = {42: dict(Id=42, Type="orb", Name="orb_example")}
        keys = {"orb_example": 101, "name_example": 102}
        table = base64.b64decode(pack_rows([(1, 101, b"Example Card"), (2, 102, b"Hero")]))
        with (
            patch.object(panel_labels, "binary_name_hash", side_effect=keys.__getitem__),
            patch("guardian_tales.content.dump_codec.decrypt", return_value=(1, table)) as decode,
        ):
            self.assertEqual(
                english_inventory_names(refs, specs, "abc", {31: "name_example"}),
                ({42: "Example Card"}, {31: "Hero"}),
            )
            decode.assert_called_once_with(b"resource")
            decode.side_effect = ValueError("Invalid resource")
            self.assertEqual(english_inventory_names(refs, specs, "abc", {}), ({}, {}))

    def test_native_english_cache_resolves_weapon_and_hero_and_prefers_exact_binding(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        refs = ReferenceData(root)
        specs = {42: {"Id": 42, "WeaponType": "basket", "NameWithoutRarity": "cwp_example"}}
        keys = {"cwp_example": 101, "name_example": 102}
        with patch(
            "guardian_tales.panel_common.labels.binary_name_hash",
            side_effect=keys.__getitem__,
        ):
            for filename, title in (
                ("strings-bin-enUS", b"Example Basket"),
                ("andras-trial-strings-abc.bin", b"Updated Basket"),
            ):
                table = pack_rows([(1, 101, title), (2, 102, b"Basket Hero")])
                (root / filename).write_bytes(base64.b64decode(table))
                self.assertEqual(
                    english_inventory_names(refs, specs, "abc", {31: "name_example"}),
                    ({42: title.decode()}, {31: "Basket Hero"}),
                )

    def test_dashboard_shares_one_inventory_across_concurrent_first_requests(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        refs = ReferenceData(root)
        database = root / "server.sqlite3"
        prepare = Mock()
        build = self.enterContext(patch.object(startup, "InventoryApplication"))
        panel = self.enterContext(WebPanel(refs, 0, database=database, prepare_inventory=prepare))
        panel.close_preview()
        prepare.assert_not_called()
        build.assert_not_called()
        ready = Barrier(4, timeout=10)

        def get_inventory():
            ready.wait()
            return panel.inventory

        with ThreadPoolExecutor(max_workers=4) as pool:
            requests = [pool.submit(get_inventory) for _ in range(4)]
            for request in requests:
                self.assertIs(request.result(), build.return_value)
        prepare.assert_called_once_with()
        build.assert_called_once_with(database.resolve(), refs)
        panel.close_preview()
        build.return_value.close_preview.assert_called_once_with()

    def test_dashboard_retries_only_the_failed_inventory_startup_step(self):
        refs = ReferenceData()
        prepare = Mock(side_effect=[OSError("readers"), None])
        app = Mock()
        build = self.enterContext(
            patch.object(startup, "InventoryApplication", side_effect=[ValueError("catalog"), app])
        )
        provider = startup.InventoryProvider(Path("example.db"), refs, prepare)
        with self.assertRaisesRegex(OSError, "readers"):
            provider.get()
        build.assert_not_called()
        with self.assertRaisesRegex(ValueError, "catalog"):
            provider.get()
        self.assertIs(provider.get(), app)
        self.assertEqual(prepare.call_count, 2)
        self.assertEqual(build.call_count, 2)

    def test_unconfigured_dashboard_never_attempts_inventory_setup(self):
        prepare = Mock()
        with WebPanel(ReferenceData(), 0, prepare_inventory=prepare) as panel:
            with self.assertRaisesRegex(ValueError, "no working game save"):
                _ = panel.inventory
        prepare.assert_not_called()

    def test_first_launch_installs_panel_art_and_next_launch_skips_pip(self):
        with (Path(__file__).resolve().parents[2] / "pyproject.toml").open("rb") as config:
            requirements = tomllib.load(config)["project"]["optional-dependencies"]["panel-art"]
        with (
            patch.object(startup, "display_readers_available", side_effect=[False, True, True]),
            patch.object(subprocess, "run") as install,
            redirect_stderr(StringIO()),
        ):
            server.ensure_display_readers()
            server.ensure_display_readers()
        (args,), kwargs = install.call_args
        install.assert_called_once()
        self.assertEqual(args[:3], [sys.executable, "-m", "pip"])
        self.assertEqual(args[args.index("--no-input") + 1 :], requirements)
        self.assertTrue(kwargs["check"])

    def test_failed_install_still_serves_panel_and_explains_retry(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(startup, "display_readers_available", return_value=False),
            patch.object(subprocess, "run", side_effect=subprocess.CalledProcessError(1, "pip")),
            patch.object(server, "InventoryServer") as panel,
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()) as errors,
        ):
            panel.return_value.server_port = 17661
            Path(directory, "server.sqlite3").touch()
            server.main(["--data-dir", directory])
        panel.return_value.serve_forever.assert_called_once()
        self.assertIn("placeholders", errors.getvalue())
        self.assertIn("retry", errors.getvalue())


class InventoryPanelTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        database = prepare_inventory(self.root)
        self.server = self.enterContext(
            InventoryServer(0, database, ReferenceData(self.root), self.root)
        )
        thread = Thread(target=self.server.serve_forever, args=(0.02,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        self.origin = f"http://127.0.0.1:{self.server.server_port}"

    def call(self, path, body=None, **headers):
        request = Request(
            self.origin + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={
                "Origin": self.origin,
                "Content-Type": "application/json",
                "X-Panel-Instance": self.server.instance,
                **headers,
            },
        )
        with urlopen(request, timeout=5) as response:
            return json.load(response) if path.startswith("/api/") else response.read()

    def test_dashboard_port_has_one_listener(self):
        with (
            self.assertRaises(OSError),
            WebPanel(ReferenceData(self.root), self.server.server_port),
        ):
            self.fail("A second dashboard bound the active inventory port")
        self.assertEqual(self.call("/api/backend")["instance"], self.server.instance)

    def test_dashboard_revalidates_static_styles_and_scripts_across_tabs(self):
        connection = self.enterContext(
            closing(HTTPConnection("127.0.0.1", self.server.server_port, timeout=5))
        )

        def get(path, validator):
            connection.request("GET", path, headers={"If-None-Match": validator})
            response = connection.getresponse()
            return response, response.read()

        for path in ("/panel.css", "/equipment.js"):
            first, content = get(path, '"old-version"')
            self.assertEqual(first.status, 200)
            self.assertTrue(content)
            self.assertEqual(first.getheader("Cache-Control"), "private, no-cache")
            etag = first.getheader("ETag")
            self.assertIsNotNone(etag)
            fresh, content = get(path, "W/" + etag)
            self.assertEqual((fresh.status, content, fresh.getheader("ETag")), (304, b"", etag))
            self.assertEqual(fresh.getheader("Cache-Control"), "private, no-cache")

        page, content = get("/heroes", "*")
        self.assertEqual((page.status, page.getheader("Cache-Control")), (200, "no-store"))
        self.assertTrue(content)
        self.assertIsNone(page.getheader("ETag"))

    def test_large_panel_response_survives_immediate_close(self):
        brand = self.root / "brand.png"
        for size in (16384, 16385, 65535, 65536, 89033, 1048577):
            with self.subTest(size=size):
                data = (bytes(range(256)) * (size // 256 + 1))[:size]
                brand.write_bytes(data)
                self.assertEqual(self.call("/brand.png", Connection="close"), data)

    def test_artwork_on_reused_connection_after_gzipped_listing(self):
        brand = self.root / "brand.png"
        brand.write_bytes(b"first image")
        connection = self.enterContext(
            closing(HTTPConnection("127.0.0.1", self.server.server_port, timeout=5))
        )

        def get(path, headers=None):
            connection.request("GET", path, headers=headers or {})
            response = connection.getresponse()
            return response, response.read()

        listing, body = get("/api/game/equipment", {"Accept-Encoding": "gzip"})
        self.assertIn("rows", json.loads(gzip.decompress(body)))
        self.assertEqual(listing.getheader("Cache-Control"), "no-store")
        socket = connection.sock
        self.assertIsNotNone(socket)

        image, body = get("/brand.png")
        self.assertEqual(body, b"first image")
        self.assertIsNone(image.getheader("Content-Encoding"))
        self.assertEqual(image.getheader("Cache-Control"), "private, max-age=900")
        etag = image.getheader("ETag")
        validator = {"If-None-Match": '"other", W/' + etag}
        fresh, body = get("/brand.png", validator)
        self.assertEqual((fresh.status, body, fresh.getheader("ETag")), (304, b"", etag))

        brand.write_bytes(b"new image")
        changed, body = get("/brand.png", validator)
        self.assertEqual((changed.status, body), (200, b"new image"))
        self.assertNotEqual(etag, changed.getheader("ETag"))
        state, _ = get("/api/game/equipment", {"If-None-Match": "*"})
        self.assertEqual((state.status, state.getheader("Cache-Control")), (200, "no-store"))
        missing, _ = get("/hero-face/999.png")
        self.assertEqual((missing.status, missing.getheader("Cache-Control")), (404, "no-store"))
        self.assertIs(socket, connection.sock)

    def test_art_cleanup_preserves_active_and_unrelated_files(self):
        from guardian_tales.panel_common import art_cache

        directory = self.root / "cache"
        source = self.root / "source"
        with (
            patch.dict(os.environ, LOCALAPPDATA=str(directory)),
            patch.dict(art_cache._swept, clear=True),
        ):
            cached_art(source, "sprite", 1, lambda: b"first")
            (entry,) = [p for p in directory.rglob("*") if p.is_file()]
            stale = entry.with_name("a" * 62)
            recent = entry.with_name("b" * 62)
            temp = entry.with_name(".render-abcdefgh.tmp")
            custom = entry.with_name("brand.png")
            for path in (stale, recent, temp, custom):
                path.write_bytes(b"keep")
            for path in (stale, temp, custom, entry):
                os.utime(path, (1, 1))
            self.assertEqual(cached_art(source, "sprite", 1, lambda: b"wrong"), b"first")
            self.assertGreater(entry.stat().st_mtime, 1)
            art_cache._swept.clear()
            self.assertEqual(cached_art(source, "sprite", 2, lambda: b"new"), b"new")
            self.assertFalse(stale.exists())
            self.assertFalse(temp.exists())
            self.assertEqual(recent.read_bytes(), b"keep")
            self.assertEqual(custom.read_bytes(), b"keep")
            self.assertFalse(source.exists())

    def test_rendered_art_cache_survives_reopen_and_rebuilds_stale_or_damaged_entries(self):
        source = self.root / "art.bundle"
        directory = self.root / "cache"
        with patch.dict(os.environ, LOCALAPPDATA=str(directory)):

            def render(stamp, data):
                return cached_art(source, "sprite", stamp, lambda: data)

            self.assertEqual(render(1, b"original"), b"original")
            self.assertEqual(render(1, b"unexpected"), b"original")
            self.assertEqual(render(2, b"updated"), b"updated")
            (entry,) = [path for path in directory.rglob("*") if path.is_file()]
            entry.write_bytes(entry.read_bytes()[:-1])
            self.assertEqual(render(2, b"repaired"), b"repaired")
            with patch("guardian_tales.panel_common.art_cache.MAX_CACHED_ART", 4):
                previous = entry.read_bytes()
                self.assertEqual(render(2, b"larger render"), b"larger render")
                self.assertEqual(entry.read_bytes(), previous)
                self.assertEqual(render(2, b"tiny"), b"tiny")
                self.assertEqual(render(2, b"unexpected"), b"tiny")

        source.touch()
        with patch.dict(os.environ, LOCALAPPDATA=str(source)):
            self.assertEqual(render(3, b"uncached"), b"uncached")

    def test_open_reuses_the_running_inventory_service_for_this_save(self):
        with (
            register("inventory", self.server.database, self.server.server_port, lambda: None),
            patch.object(server, "InventoryServer") as create,
            patch.object(server, "ensure_display_readers") as prepare,
            patch.object(server.webbrowser, "open") as launch,
            redirect_stdout(StringIO()) as output,
        ):
            server.main(
                ["--data-dir", str(self.root), "--port", str(self.server.server_port), "--open"]
            )
        create.assert_not_called()
        prepare.assert_not_called()
        launch.assert_called_once_with(self.origin + "/")
        self.assertIn("already running", output.getvalue())

    def test_exclusive_hero_is_independent_of_weapon_copy_rarity(self):
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            profile = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
            weapons = profile["User"]["ItemWeapons"]
            weapons.append(dict(weapons[1], Id=99, ItemId=50))
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        for path in ("/api/game/equipment", "/api/inventory"):
            with self.subTest(path=path):
                rows = {row["id"]: row for row in self.call(path)["rows"]}
                self.assertIsNone(rows[11]["exclusiveHero"])
                self.assertEqual((rows[15]["exclusiveHero"], rows[15]["stars"]), (1, 5))
                self.assertEqual((rows[99]["exclusiveHero"], rows[99]["stars"]), (1, 6))

    def test_hero_face_prefers_native_myth_and_falls_back_to_linked_hero(self):
        with patch("guardian_tales.inventory_panel.hero_portraits.PORTRAITS") as atlas:
            atlas.read.side_effect = lambda refs, *, frame: frame.encode()
            self.assertEqual(self.call("/hero-face/1.png"), b"swordsman_myth")
            self.assertEqual(self.call("/hero-face/3.png"), b"swordsman_myth")
            self.assertEqual(self.call("/hero-face/4.png"), b"archer")
            atlas.read.side_effect = [FileNotFoundError(), b"swordsman"]
            self.assertEqual(self.call("/hero-face/1.png"), b"swordsman")
            self.assertEqual(atlas.read.call_args.kwargs["frame"], "swordsman")
            with self.assertRaises(HTTPError) as missing:
                self.call("/hero-face/999.png")
            self.assertEqual(missing.exception.code, 404)
            missing.exception.close()

    def test_views_and_referenced_static_assets(self):
        import re

        for section in (
            "equipment",
            "card",
            "costume",
            "relics",
            "merch",
            "heroes",
            "consumables",
            "mastery",
            "account",
        ):
            page = self.call("/" + section)
            self.assertIn(b'lang="en"', page)
            self.assertIn(b'href="/account"', page)
            self.assertIn(b'href="/heroes"', page)
            self.assertLess(page.index(b'href="/relics"'), page.index(b'href="/merch"'))
            self.assertIn(f'href="/{section}" aria-current="page"'.encode(), page)
            self.assertEqual(page.count(b'aria-current="page"'), 1)
            self.assertEqual(b'id="preview-link"' in page, section == "equipment")
            for asset in re.findall(rb'(?:href|src)="(/[^"]+\.(?:css|js))"', page):
                self.assertTrue(self.call(asset.decode()))
        equipment = self.call("/equipment")
        for alias in ("/", "/equipment/preview", "/items", "/necklaces"):
            self.assertEqual(self.call(alias), equipment)
        with self.assertRaises(HTTPError) as missing_art:
            self.call("/mastery-training.png")
        self.assertEqual(missing_art.exception.code, 404)
        self.assertTrue(self.call("/inventory-dom.js"))
        self.assertTrue(self.call("/equipment-options.js"))
        self.assertTrue(self.call("/equipment-add.js"))
        self.assertTrue(self.call("/catalog-picker.js"))

    def test_card_collection_and_versioned_single_and_bulk_grants(self):
        profile = self.seed_wallet()
        original = profile["User"]
        original["Characters"] = [dict(CharacterId=4, Orb1=0, Orb2=21)]
        original["ItemMiscs"].append(dict(Id=21, ItemId=40001, Amount=1))
        original["ItemIdCounter"] = 21
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        api = "/api/game/card"
        with StateLock(self.root):
            listing = self.call(api)
            self.assertFalse(listing["writable"])
            payload = dict(version=listing["version"], specs=[40002])
            with self.assertRaises(HTTPError) as locked:
                self.call(api + "/add", payload)
            self.assertEqual(locked.exception.code, 423)
            locked.exception.close()
        cards = listing["cards"]
        self.assertEqual([c["spec"] for c in cards], [40001, 40002, 40005, 40006])
        self.assertEqual([c["owned"] for c in cards], [True, False, False, False])
        self.assertEqual(cards[0]["hero"], 4)
        self.assertEqual(cards[0]["bonuses"], [dict(name="HP", value="+6%")])
        for specs in ([], [True], [2], [40001], [40003], [40004], [40002, 40002], [40002, 40005]):
            with self.subTest(specs=specs), self.assertRaises(HTTPError) as invalid:
                self.call(api + "/add", dict(payload, specs=specs))
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
        single = self.call(api + "/add", payload)
        self.assertEqual(single["added"], 1)
        with self.assertRaises(HTTPError) as stale:
            self.call(api + "/add", dict(payload, specs=[40005]))
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        bulk = dict(version=single["version"], specs=[40005, 40006])
        self.assertEqual(self.call(api + "/add", bulk)["added"], 2)
        self.assertTrue(all(c["owned"] for c in self.call(api)["cards"]))
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            user = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])["User"]
        self.assertEqual(user["Characters"], original["Characters"])
        self.assertEqual(user["Assets"], original["Assets"])
        self.assertEqual(user["ItemMiscs"][:-3], original["ItemMiscs"])
        self.assertEqual(
            [(i["Id"], i["ItemId"], i["Amount"]) for i in user["ItemMiscs"][-3:]],
            [(22, 40002, 1), (23, 40005, 1), (24, 40006, 1)],
        )
        self.assertEqual((user["ItemIdCounter"], user["Cas"]), (24, original["Cas"] + 2))

    def test_hidden_cards_require_separate_grants_and_cannot_remove_regular_items(self):
        profile = self.seed_wallet()
        profile["User"].update(TrainingSlots={}, Characters=[])
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
        api = "/api/game/card"
        editor = self.server.inventory.cards
        icon = self.enterContext(patch.object(editor.catalog, "icon", return_value=b"png"))
        listing = self.call(api)
        hidden = [card for card in listing["cards"] if card.get("hidden")]
        self.assertEqual([card["spec"] for card in hidden], [40007, 40085])
        self.assertEqual(hidden[0]["bonuses"], [dict(name="HP", value="+6%")])
        version = listing["version"]
        regular = [40001, 40002, 40005, 40006]
        for body in (
            dict(specs=[40007]),
            dict(specs=regular + [40007]),
            dict(specs=[40007, 40085], hidden=True),
            dict(specs=[40003], hidden=True),
            dict(specs=[40001], hidden=True),
        ):
            with self.assertRaises(HTTPError) as invalid:
                self.call(api + "/add", dict(body, version=version))
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
        bulk = self.call(api + "/add", dict(specs=regular, version=version))
        self.assertEqual(bulk["added"], 4)
        added = self.call(api + "/add", dict(specs=[40007], hidden=True, version=bulk["version"]))
        version = added["version"]
        for route, payload in (
            ("/add", dict(specs=[40007], hidden=True)),
            ("/remove", dict(spec=40001)),
            ("/remove", dict(spec=40085)),
            ("/remove", dict(spec=10510)),
        ):
            with self.assertRaises(HTTPError) as invalid:
                self.call(api + route, dict(payload, version=version))
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
        icon.side_effect = FileNotFoundError
        self.assertEqual([c["spec"] for c in self.call(api)["cards"] if c.get("hidden")], [40007])
        self.call(api + "/remove", dict(spec=40007, version=version))
        self.assertEqual([c["spec"] for c in self.call(api)["cards"] if c["owned"]], regular)

    def test_hidden_card_removal_only_clears_its_own_slots_and_preset_references(self):
        profile = self.seed_wallet()
        user = profile["User"]
        api = "/api/game/card"
        user["ItemMiscs"].extend(
            dict(Id=i, ItemId=spec, Amount=1, Locked=False)
            for i, spec in ((21, 40001), (22, 40007), (23, 40085))
        )
        hero = dict(CharacterId=4, Orb1=21, Orb2=22)
        user.update(TrainingSlots={}, Characters=[hero], ItemIdCounter=23)
        preset = {"Cas": 4, "Presets": [{"Characters": [dict(Id=1, Orb1=22, Orb2=23)]}]}
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            raw = {"/preset/get-presets": {"value": {"UserPartyPreset2": preset}}}
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
            db.execute("INSERT INTO imported_account VALUES(1,?)", (json.dumps(raw),))
        listing = self.call(api)
        card = next(c for c in listing["cards"] if c["spec"] == 40007)
        self.assertEqual(card["hero"], 4)
        payload = dict(spec=40007, version=listing["version"])
        self.call(api + "/remove", payload)
        with self.assertRaises(HTTPError) as stale:
            self.call(api + "/remove", dict(payload, spec=40085))
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        hero["Orb2"] = None
        user["Cas"] += 1
        del user["ItemMiscs"][-2]
        preset["Cas"] += 1
        preset["Presets"][0]["Characters"][0]["Orb1"] = None
        self.assertEqual(self.server.inventory.cards.profile(db), profile)
        self.assertEqual(preserved_read(db, "/preset/get-presets")["UserPartyPreset2"], preset)

    def test_costumes_match_slot_copies_and_grant_only_one_category(self):
        profile = self.seed_wallet()
        original = profile["User"]
        original["Characters"] = [
            dict(CharacterId=1, Costume=21, EquipCostumes={"1": 22}),
            dict(CharacterId=2, Costume=23, EquipCostumes=None),
        ]
        for copy, spec in enumerate((10001, 130001, 170002), 21):
            original["ItemMiscs"].append(dict(Id=copy, ItemId=spec, Amount=1))
        original["ItemIdCounter"] = 23
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        api = "/api/game/costume"
        listing = self.call(api)
        items = {row["spec"]: row for row in listing["costumes"]}
        self.assertEqual(set(items), {10001, 10002, 130001, 130002, 170001, 170002})
        self.assertEqual(
            {i: r["hero"] for i, r in items.items() if r["owned"]}, {10001: 1, 130001: 1, 170002: 2}
        )
        self.assertEqual(items[130001]["targets"], ["One-Handed Sword"])
        self.assertEqual(len(items[10001]["targets"]), 2)
        self.assertEqual(items[170001]["kind"], "supercostume")
        self.assertIs(items[170001]["special"], False)
        self.assertIs(items[170002]["special"], True)
        self.assertNotIn("special", items[10001])
        self.assertNotIn("special", items[130001])
        version = listing["version"]
        for specs in ([40001], [10003], [10004], [10001], [10002, 130002], [170001, 170001]):
            with self.subTest(specs=specs), self.assertRaises(HTTPError) as invalid:
                self.call(api + "/add", dict(version=version, specs=specs))
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
        for spec in (10002, 130002, 170001):
            result = self.call(api + "/add", dict(version=version, specs=[spec]))
            self.assertEqual(result["added"], 1)
            version = result["version"]
        self.assertTrue(all(c["owned"] for c in self.call(api)["costumes"]))
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            user = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])["User"]
        self.assertEqual(user["Characters"], original["Characters"])
        self.assertEqual(user["ItemMiscs"][:-3], original["ItemMiscs"])
        self.assertEqual([r["ItemId"] for r in user["ItemMiscs"][-3:]], [10002, 130002, 170001])

    def test_costume_bulk_preserves_missing_outfits_in_other_categories(self):
        self.seed_wallet()
        api = "/api/game/costume"
        listing = self.call(api)
        payload = dict(version=listing["version"], specs=[10001, 10002])
        self.assertEqual(self.call(api + "/add", payload)["added"], 2)
        updated = self.call(api)
        self.assertEqual([i["spec"] for i in updated["costumes"] if i["owned"]], payload["specs"])
        with self.assertRaises(HTTPError) as stale:
            self.call(api + "/add", dict(payload, specs=[170001]))
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()

    def test_hidden_costumes_require_art_explicit_single_grants_and_leave_bulk_unchanged(self):
        self.seed_wallet()
        api = "/api/game/costume"
        editor = self.server.inventory.costumes
        assets = self.root / "resources/files/AssetBundles/Android/characters"
        assets.mkdir(parents=True)
        self.enterContext(patch.object(editor.catalog.refs, "directory", self.root / "reference"))
        icon = self.enterContext(patch.object(editor.catalog, "icon", return_value=b"png"))
        sprite = "cyborg_monk_swan"
        hero = dict(
            Id=10510,
            Name=sprite,
            Type="costume",
            SpriteName={"default": sprite},
            AssetName={"default": sprite},
            TargetCharacterIds=[530],
            VersionFrom={"KakaoGlobal": "v9.99"},
        )
        skin = dict(
            Id=130292,
            Name="gauntlet_tea_cup",
            Type="equipcostume",
            SpriteName={"default": "gauntlet_tea_cup"},
            TargetWeaponType="gauntlet",
            VersionFrom={"KakaoGlobal": "v9.99"},
        )
        editor.specs.update({10510: hero, 130292: skin, 10559: dict(hero, Id=10559)})

        def hidden():
            return {r["spec"] for r in self.call(api)["costumes"] if r.get("hidden")}

        self.assertEqual(hidden(), {130292})
        (assets / sprite).write_bytes(b"UnityFS\0")
        self.assertEqual(hidden(), {10510, 130292})
        icon.side_effect = FileNotFoundError
        self.assertFalse(hidden())
        icon.side_effect = None
        version = self.call(api)["version"]
        for extra, ids in (
            ({}, [10510]),
            ({"hidden": True}, [10510, 130292]),
            ({"hidden": True}, [10001]),
            ({"hidden": True}, [10559]),
            ({"hidden": True}, [10004]),
            ({"hidden": 1}, [10510]),
        ):
            with self.assertRaises(HTTPError) as invalid:
                self.call(api + "/add", dict(version=version, specs=ids, **extra))
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
        bulk = self.call(api + "/add", dict(version=version, specs=[10001, 10002]))
        self.assertEqual(bulk["added"], 2)
        self.assertFalse(any(c["owned"] for c in self.call(api)["costumes"] if c.get("hidden")))
        body = dict(version=bulk["version"], specs=[10510], hidden=True)
        hero["TargetCharacterIds"] = [999]
        with self.assertRaises(HTTPError) as wrong_target:
            self.call(api + "/add", body)
        wrong_target.exception.close()
        hero["TargetCharacterIds"] = [530]
        result = self.call(api + "/add", body)
        self.assertEqual(result["added"], 1)
        body["version"] = result["version"]
        with self.assertRaises(HTTPError) as duplicate:
            self.call(api + "/add", body)
        duplicate.exception.close()
        hero.pop("VersionFrom")
        rows = [c for c in self.call(api)["costumes"] if c["spec"] == 10510]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["owned"])
        self.assertFalse(rows[0].get("hidden"))
        self.assertIsNone(rows[0]["hero"])

    def test_hidden_costume_removal_recovers_equipped_copies_even_without_art(self):
        profile = self.seed_wallet()
        user = profile["User"]
        editor = self.server.inventory.costumes
        api = "/api/game/costume"
        for spec, kind, target in (
            (10510, "costume", {"TargetCharacterIds": [530]}),
            (130292, "equipcostume", {"TargetWeaponType": "gauntlet"}),
        ):
            editor.specs[spec] = dict(
                Id=spec, Name="test", Type=kind, VersionFrom={"KakaoGlobal": "v9.99"}, **target
            )
        user["ItemMiscs"].extend(
            dict(Id=i, ItemId=spec, Amount=1, Locked=False)
            for i, spec in ((21, 10510), (22, 130292), (23, 10001), (24, 130001))
        )
        hero = dict(CharacterId=1, Costume=21, EquipCostumes={"1": 24, "7": 22})
        user.update(TrainingSlots={}, Characters=[hero], ItemIdCounter=24)
        party = {"Cas": 3, "Presets": [{"Characters": [hero]}]}
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            raw = {"/preset/get-presets": {"value": {"UserPartyPreset2": party}}}
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
            db.execute("INSERT INTO imported_account VALUES(1,?)", (json.dumps(raw),))
        listing = self.call(api)
        hidden = {c["spec"]: c["hero"] for c in listing["costumes"] if c.get("hidden")}
        self.assertEqual(hidden, {10510: 1, 130292: 1})
        version = listing["version"]
        for spec in (10001, 130001, 10004, True, [10510, 130292]):
            with self.assertRaises(HTTPError) as invalid:
                self.call(api + "/remove", dict(spec=spec, version=version))
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
        body = dict(spec=10510, version=version)
        with StateLock(self.root), self.assertRaises(HTTPError) as busy:
            self.call(api + "/remove", body)
        self.assertEqual(busy.exception.code, 423)
        busy.exception.close()
        user["ItemMiscs"][-4]["Locked"] = True
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        with self.assertRaises(HTTPError) as locked:
            self.call(api + "/remove", body)
        locked.exception.close()
        self.assertEqual(editor.profile(db), profile)
        self.assertEqual(preserved_read(db, "/preset/get-presets")["UserPartyPreset2"], party)
        user["ItemMiscs"][-4]["Locked"] = False
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        result = self.call(api + "/remove", body)
        with self.assertRaises(HTTPError) as stale:
            self.call(api + "/remove", dict(spec=130292, version=version))
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        self.call(api + "/remove", dict(spec=130292, version=result["version"]))
        hero["Costume"] = None
        del hero["EquipCostumes"]["7"]
        party["Cas"] += 2
        user["Cas"] += 2
        del user["ItemMiscs"][-4:-2]
        self.assertEqual(editor.profile(db), profile)
        self.assertEqual(preserved_read(db, "/preset/get-presets")["UserPartyPreset2"], party)
        self.assertFalse(any(c.get("hidden") for c in self.call(api)["costumes"]))

    def test_merch_lists_each_owned_copy_with_its_own_level_and_holder(self):
        api = "/api/game/merch"
        self.assertEqual(self.call(api)["copies"], [])
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            profile = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
            user = profile["User"]
            user["ItemMiscs"].extend(
                [
                    dict(Id=21, ItemId=88, Experience=19, Locked=False),
                    dict(Id=22, ItemId=88, Experience=20, Locked=True),
                ]
            )
            user["ItemStackables"].append(dict(Id=23, ItemId=89, Amount=4))
            user["Characters"] = [dict(CharacterId=4, Merch=22)]
            user["TrainingSlots"] = {"3": {"ItemId": 21}}
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        with StateLock(self.root):
            copies = self.call(api)["copies"]
        self.assertEqual(
            copies,
            [
                dict(
                    id=21,
                    spec=88,
                    name="Figure",
                    kind="2",
                    stars=5,
                    level=1,
                    locked=False,
                    equipped=False,
                    training=True,
                    hero=None,
                ),
                dict(
                    id=22,
                    spec=88,
                    name="Figure",
                    kind="2",
                    stars=5,
                    level=2,
                    locked=True,
                    equipped=True,
                    training=False,
                    hero=None,
                ),
            ],
        )
        with self.assertRaises(HTTPError) as rejected:
            self.call(api, {})
        self.assertEqual(rejected.exception.code, 404)
        rejected.exception.close()

    def test_merch_bulk_actions_preserve_relics_and_unselected_merch_copies(self):
        api = "/api/game/merch"
        profile = self.seed_wallet()
        user = profile["User"]
        user.update(
            TrainingSlots={"3": {"ItemId": 22}},
            Characters=[{"Merch": 21, "Relic": 12}],
            ItemIdCounter=23,
        )
        merch = dict(Id=21, ItemId=88, Amount=1, Locked=False)
        user["ItemMiscs"].extend([merch, dict(merch, Id=22), dict(merch, Id=23)])
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
        copies = [dict(id=i, spec=88) for i in (21, 22)]
        body = dict(copies=copies, version=self.call(api)["version"])
        relic = user["ItemMiscs"][0]
        mixed = dict(body, copies=[copies[0], dict(id=relic["Id"], spec=relic["ItemId"])])

        def saved():
            return json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])

        for action in ("lock", "unlock", "delete", "force-delete"):
            with self.subTest(action=action), self.assertRaises(HTTPError) as error:
                self.call(api + "/" + action, mixed)
            self.assertEqual(error.exception.code, 400)
            error.exception.close()
            self.assertEqual(saved(), profile)
        for action, locked in (("lock", True), ("unlock", False)):
            body["version"] = self.call(api + "/" + action, body)["inventoryVersion"]
            for row in user["ItemMiscs"]:
                if row["Id"] in (21, 22):
                    row["Locked"] = locked
            user["Cas"] += 1
            self.assertEqual(saved(), profile)
        with self.assertRaises(HTTPError) as training:
            self.call(api + "/delete", body)
        self.assertEqual(training.exception.code, 400)
        training.exception.close()
        self.assertEqual(saved(), profile)
        self.assertEqual(self.call(api + "/force-delete", body)["ids"], [21, 22])
        user["Cas"] += 1
        user["ItemMiscs"] = [row for row in user["ItemMiscs"] if row["Id"] not in (21, 22)]
        user["TrainingSlots"]["3"]["ItemId"] = 0
        user["Characters"][0]["Merch"] = None
        self.assertEqual(saved(), profile)

    def test_free_merch_grants_and_max_respect_the_family_copy_and_slot_limit(self):
        api = "/api/game/merch"
        profile = self.seed_wallet()
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:

            def saved():
                return json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])

            user = profile["User"]
            user["ItemStackables"].append(dict(Id=21, ItemId=89, Amount=500))
            user["ItemIdCounter"] = 21
            with db:
                db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            catalog = self.call(api + "/catalog")
            self.assertEqual({i["spec"] for i in catalog["items"]}, {90, 91})
            first = dict(spec=90, version=catalog["version"])

            def rejected(path, body, code):
                with self.assertRaises(HTTPError) as err:
                    self.call(api + path, body)
                self.assertEqual(err.exception.code, code)
                err.exception.close()

            rejected("/add", dict(first, spec=88), 400)
            with StateLock(self.root):
                rejected("/add", first, 423)
            self.assertEqual(saved(), profile)
            self.assertEqual(self.call(api + "/add", first), dict(id=22, spec=90))
            rejected("/add", first, 409)
            second = dict(spec=91, version=self.call(api)["version"])
            self.assertEqual(self.call(api + "/add", second), dict(id=23, spec=91))
            self.assertFalse(self.call(api + "/catalog")["spaceAvailable"])
            version = self.call(api)["version"]
            rejected("/add", dict(spec=90, version=version), 400)
            before = saved()
            self.assertEqual(before["User"]["Assets"], user["Assets"])
            self.assertEqual(before["User"]["ItemStackables"], user["ItemStackables"])
            selected, other = before["User"]["ItemMiscs"][-2:]
            self.assertEqual((other["Experience"], other["EvolveProgress"]), (0, 30))
            selected["Locked"] = True
            before["User"]["Characters"] = [dict(CharacterId=4, Merch=22)]
            with db:
                db.execute("UPDATE local_account SET profile=?", (json.dumps(before),))
            upgrade = dict(id=22, spec=90, version=version)
            rejected("/max", dict(upgrade, id=23), 400)
            with StateLock(self.root):
                rejected("/max", upgrade, 423)
            self.assertEqual(saved(), before)
            self.assertEqual(self.call(api + "/max", upgrade), dict(id=22, spec=91))
            selected.update(ItemId=91, Experience=20, EvolveProgress=30)
            before["User"]["Cas"] += 1
            self.assertEqual(saved(), before)
            rejected("/max", upgrade, 409)
            listing = self.call(api)
            self.assertEqual(listing["limits"]["90"], dict(level=2, stars=3))
            self.call(api + "/max", dict(id=22, spec=91, version=listing["version"]))
            self.assertEqual(saved(), before)

    def test_hero_stars_follow_current_form_and_family(self):
        editor = self.server.inventory.heroes
        for category, rank, collaboration, stars, style in (
            ("Normal", 0, False, 1, "bronze"),
            ("Normal", 4, False, 5, "bronze"),
            ("Story", 1, False, 2, "silver"),
            ("Story", 4, False, 5, "silver"),
            ("Unique", 2, False, 3, "gold"),
            ("Unique", 3, False, 4, "gold"),
            ("Unique", 4, False, 5, "gold"),
            ("Story", 5, False, 5, "promote_silver"),
            ("Story", 6, False, 6, "promote_silver"),
            ("Unique", 6, False, 6, "myth_red"),
            ("Unique", 4, True, 5, "collab"),
            ("Unique", 6, True, 6, "collab"),
        ):
            with self.subTest(category=category, rank=rank, collaboration=collaboration):
                editor.specs = {
                    10: {"SummonCategory": category, "CollaborationId": int(collaboration)},
                    20: {"OriginId": 10, "Rank": rank},
                }
                hero = editor.summary(new_character(1, 20))
                self.assertEqual((hero["stars"], hero["starStyle"]), (stars, style))

    def seed_recruitment_roster(self):
        editor = self.server.inventory.heroes
        editor.specs[1]["SummonCategory"] = "Unique"
        editor.specs[4].update(SummonCategory="Unique", CollaborationId=3)
        editor.specs[5].update(SummonCategory="Normal", Rank=0)
        editor.specs[14] = dict(editor.specs[4], Id=14, Rank=4)
        editor.specs[15] = dict(editor.specs[5], Id=15, OriginId=15, Rank=1, SummonCategory="Story")
        editor.specs[16] = dict(editor.specs[5], Id=16, OriginId=16, SummonCategory="None")
        editor.specs[17] = dict(editor.specs[5], Id=17, OriginId=17, Playable=False)
        editor.specs[19] = dict(
            editor.specs[4], Id=19, OriginId=19, VersionFrom={"KakaoGlobal": "v999.0"}
        )
        with closing(sqlite3.connect(editor.database)) as db, db:
            profile = editor.profile(db)
            profile["User"].update(Characters=[new_character(27, 2)], CharacterIdCounter=38)
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO imported_account VALUES (1)")
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        return editor, profile

    def test_hero_grants_check_origin_and_serialize_competing_requests(self):
        editor, profile = self.seed_recruitment_roster()
        api = "/api/game/heroes"
        catalog = self.call(api + "/catalog")
        self.assertCountEqual(
            [(h["spec"], h["level"], h["stars"]) for h in catalog["heroes"]],
            [(4, 1, 3), (5, 1, 1), (15, 1, 2)],
        )
        body = dict(spec=5, version=catalog["version"])
        for spec in (1, 2, 3, 14, 16, 17, 19, 27, True):
            with self.subTest(spec=spec), self.assertRaises(HTTPError) as rejected:
                self.call(api + "/add", body | {"spec": spec})
            self.assertEqual(rejected.exception.code, 400)
            rejected.exception.close()
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(api + "/add", body)
        self.assertEqual(locked.exception.code, 423)
        locked.exception.close()
        barrier = Barrier(2)

        def recruit():
            barrier.wait(timeout=5)
            try:
                return self.call(api + "/add", body)
            except HTTPError as exc:
                with exc:
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = [workers.submit(recruit) for _ in range(2)]
            outcomes = [future.result() for future in results]
        self.assertIn({"id": 39, "spec": 5}, outcomes)
        self.assertTrue(any(status in (409, 423) for status in outcomes))
        current = self.call(api + "/catalog")
        self.assertCountEqual([h["spec"] for h in current["heroes"]], [4, 15])
        for version, code in ((body["version"], 409), (current["version"], 400)):
            with self.assertRaises(HTTPError) as replay:
                self.call(api + "/add", body | {"version": version})
            self.assertEqual(replay.exception.code, code)
            replay.exception.close()
        profile["User"]["Characters"].append(new_character(39, 5))
        profile["User"]["CharacterIdCounter"] = 39
        profile["User"]["Cas"] += 1
        with editor.reader() as db:
            self.assertEqual(editor.profile(db), profile)
        for copy_id, spec in ((40, 4), (41, 15)):
            self.assertEqual(
                self.call(api + "/add", dict(spec=spec, version=current["version"])),
                {"id": copy_id, "spec": spec},
            )
            current = self.call(api + "/catalog")
        self.assertEqual(current["heroes"], [])

    def seed_experimental_heroes(self):
        editor, profile = self.seed_recruitment_roster()
        for spec, name, rank in (
            (284, "knight_zaco_5", 4),
            (287, "slime_knight", 1),
            (288, "succubus_researcher_escort", 4),
            (295, "super_gnome", 1),
            (296, "super_gnome", 1),
        ):
            editor.specs[spec] = dict(
                Id=spec,
                OriginId=spec,
                Name=name,
                Rank=rank,
                Playable=True,
                SortingNumber=-1,
                SummonCategory="None",
                EvolveTo=0,
                SpineAssetName={"default": "knight_zaco"},
            )
        with closing(sqlite3.connect(editor.database)) as db, db:
            db.execute("ALTER TABLE imported_account ADD COLUMN startup_reads TEXT DEFAULT '{}'")
        return editor, profile

    def test_experimental_heroes_are_separate_and_reversible(self):
        editor, profile = self.seed_experimental_heroes()
        api = "/api/game/heroes/experimental"
        catalog = self.call(api)
        self.assertEqual([h["spec"] for h in catalog["heroes"]], [284, 287, 288, 295])
        knight = catalog["heroes"][0]
        self.assertEqual(
            (knight["name"], knight["sprite"]), ("Knight Zaco", "/heroes/sprites/knight_zaco.png")
        )
        self.assertFalse(any(h["owned"] for h in catalog["heroes"]))
        self.assertFalse(
            any(h.get("experimental") for h in self.call("/api/game/heroes/catalog")["heroes"])
        )
        body = dict(spec=284, version=catalog["version"])
        with self.assertRaises(HTTPError) as normal:
            self.call("/api/game/heroes/add", body)
        self.assertEqual(normal.exception.code, 400)
        normal.exception.close()
        add = dict(body, action="add")
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(api, add)
        self.assertEqual(locked.exception.code, 423)
        locked.exception.close()
        self.assertEqual(self.call(api, add), {"id": 39, "spec": 284})
        current = self.call(api)
        self.assertTrue(current["heroes"][0]["owned"])
        self.assertEqual(current["heroes"][0]["level"], 1)
        remove = dict(action="remove", spec=284, id=39, version=current["version"])
        for change, code in (
            (add, 409),
            (dict(add, version=current["version"]), 400),
            (dict(remove, spec=2, id=27), 400),
            (dict(remove, id=27), 400),
            (dict(remove, id=True), 400),
            (dict(remove, spec=287), 400),
            (dict(add, spec=296), 400),
        ):
            with self.subTest(change=change), self.assertRaises(HTTPError) as rejected:
                self.call(api, change)
            self.assertEqual(rejected.exception.code, code)
            rejected.exception.close()
        with closing(sqlite3.connect(editor.database)) as db, db:
            saved = editor.profile(db)
            hero = saved["User"]["Characters"][-1]
            hero.update(Experience=200, Weapon1=saved["User"]["ItemWeapons"][0]["Id"])
            db.execute("UPDATE local_account SET profile=?", (json.dumps(saved),))
        self.assertEqual(self.call(api, remove), {"removed": 39, "spec": 284})
        profile["User"]["CharacterIdCounter"] = 39
        profile["User"]["Cas"] += 2
        with editor.reader() as db:
            self.assertEqual(editor.profile(db), profile)
        editor.specs[284]["Name"] = "another_form"
        fresh = self.call(api)
        self.assertNotIn(284, [h["spec"] for h in fresh["heroes"]])
        with self.assertRaisesRegex(ValueError, "experimental"):
            self.server.inventory.experimental_heroes.write(dict(add, version=fresh["version"]))

    def portrait_spec(self):
        return dict(
            Id=98,
            OriginId=98,
            Name="npc_portrait",
            Rank=0,
            Playable=False,
            SortingNumber=-1,
            EvolveTo=0,
            SummonCategory="None",
            Class=None,
            CompatibleWeapons={"default": None},
            SpineAssetName={"default": "boss_portrait"},
        )

    def test_portrait_requires_supported_catalog_and_uses_primary_weapons(self):
        editor, profile = self.seed_experimental_heroes()
        editor.specs[98] = self.portrait_spec()
        panel = self.server.inventory.experimental_heroes
        self.assertNotIn(98, [h["spec"] for h in panel.info()["heroes"]])
        with self.assertRaisesRegex(ValueError, "catalog"):
            panel.write(dict(action="add", spec=98, version=panel.info()["version"]))
        editor.portrait_supported = True
        profile["User"]["ItemWeapons"] = []
        for i, kind in enumerate(["shield", *experimental_static.PRIMARY_CLASSES], start=500):
            editor.catalog.specs[9000000 + i] = dict(
                Id=9000000 + i,
                Type="weapon",
                WeaponType=kind,
                Rarity=4,
                Damage=0,
                DarknessDamage=25,
            )
            profile["User"]["ItemWeapons"].append(
                dict(Id=i, ItemId=9000000 + i, Amount=1, Experience=0)
            )
        with closing(sqlite3.connect(editor.database)) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))

        def edit(action, **kw):
            return panel.write(dict(action=action, spec=98, version=panel.info()["version"], **kw))

        self.assertEqual(edit("add")[0], 200)

        def entry():
            return next(h for h in panel.info()["heroes"] if h["spec"] == 98)

        hero = entry()
        self.assertEqual(
            (hero["name"], hero["types"], hero["stars"], hero["weapon"]),
            ("Boss Portrait", list(experimental_static.PRIMARY_CLASSES), 1, None),
        )
        self.assertEqual(hero["sprite"], "/towers/bosses/100091.png")
        with self.assertRaisesRegex(ValueError, "compatible"):
            edit("equip", id=hero["id"], current=None, weapon=500, item=9000500, fromHero=None)
        for i, kind in enumerate(experimental_static.PRIMARY_CLASSES, start=501):
            with self.subTest(kind=kind):
                status, _ = edit(
                    "equip", id=hero["id"], current=None, weapon=i, item=9000000 + i, fromHero=None
                )
                self.assertEqual(status, 200)
                self.assertEqual(entry()["weapon"], i)
                self.assertEqual(edit("unequip", id=hero["id"], current=i)[0], 200)
                self.assertIsNone(entry()["weapon"])
        self.assertEqual(edit("remove", id=hero["id"])[0], 200)
        self.assertFalse(entry()["owned"])
        self.assertEqual(editor.specs[98], self.portrait_spec())

    def test_experimental_raid_boss_is_opt_in_and_removal_is_scoped(self):
        editor, _ = self.seed_experimental_heroes()
        panel = self.server.inventory.experimental_heroes
        portrait = self.portrait_spec()
        monster = dict(
            Id=790091,
            Name="erina_guild_v2_light",
            Class="erina",
            SpineAssetName={"default": "erina"},
            ElementalType="Light",
        )

        def source(*, ai="Erina", key=123, native=monster):
            def packed(row, ident):
                return pack_rows([(row["Id"], ident, json.dumps(row).encode())])

            lines = []
            for name, value in (
                ("heroes", json.dumps([portrait])),
                ("heroes-bin", packed(portrait, 100)),
                ("monsters", json.dumps([monster])),
                ("monsters-bin", packed(native, key)),
                ("battleais", json.dumps([dict(Name=ai)])),
                (
                    "battlestyles",
                    json.dumps(
                        {
                            "BattleStyles": [
                                dict(
                                    Class="monster_boss_portrait",
                                    Ai="BossPortrait",
                                    BattleActions=["meteor"],
                                ),
                                dict(Class="erina", Ai="Erina", BattleActions=["attack"]),
                            ]
                        }
                    ),
                ),
                ("__checksum__", "stock"),
            ):
                lines.extend([name, value, "1", digest(static_tables.record_bytes(name, value))])
            return compress(("\n".join(lines) + "\n").encode())

        self.assertFalse(experimental_static.raid_forms(source(ai="other")))
        self.assertFalse(experimental_static.raid_forms(source(key=100)))
        self.assertFalse(
            experimental_static.raid_forms(source(native=dict(monster, Class="other")))
        )
        body = source()
        experimental_static.add_raid_specs(editor.specs, body)
        self.assertNotIn(
            9501, [h["spec"] for h in self.server.inventory.hero_grants.info()["heroes"]]
        )

        def edit(**kwargs):
            return panel.write(dict(version=panel.info()["version"], **kwargs))

        self.assertEqual(edit(action="add", spec=295)[0], 200)
        self.assertEqual(edit(action="add", spec=9501)[0], 200)
        owned = {h["spec"]: h for h in panel.info()["heroes"] if h["owned"]}
        boss = owned[9501]
        self.assertTrue(boss["raidBoss"])
        self.assertEqual(boss["sprite"], "/towers/bosses/790091.png")
        self.assertEqual(
            set(boss["types"]),
            {
                "staff",
                "onehandsword",
                "twohandsword",
                "assaultrifle",
                "bow",
                "basket",
                "gauntlet",
                "claw",
            },
        )
        result, _ = experimental_static.prepare(body, (9501,), 1)
        tables = static_tables.records(static_tables.decode(result))[1]
        heroes = json.loads(tables["heroes"][1])
        self.assertEqual(heroes, [portrait, editor.specs[9501]])
        self.assertEqual(binary_rows(tables["heroes-bin"][1])[-1][:2], (9501, 123))
        self.assertEqual(
            [json.loads(r) for _, _, r in binary_rows(tables["heroes-bin"][1])], heroes
        )
        self.assertEqual(
            edit(action="remove_bosses", ids=sorted(h["id"] for h in owned.values()), presets=[])[
                0
            ],
            409,
        )
        editor.specs[9501] = dict(Id=9501, OriginId=9501, removal_only=True)
        self.assertTrue(next(h for h in panel.info()["heroes"] if h["spec"] == 9501)["removalOnly"])
        self.assertEqual(edit(action="remove_bosses", ids=[boss["id"]], presets=[])[0], 200)
        with self.assertRaisesRegex(ValueError, "only supports removing"):
            edit(action="add", spec=9501)
        self.assertNotIn(9501, [h["spec"] for h in panel.info()["heroes"]])
        self.assertEqual([h["spec"] for h in panel.info()["heroes"] if h["owned"]], [295])

    def test_experimental_cyborg_and_portrait_keep_both_catalogs_in_sync(self):
        editor, profile = self.seed_experimental_heroes()
        panel = self.server.inventory.experimental_heroes
        family = [
            dict(
                Id=i,
                Name=f"mystery_cyborg_{i-263}",
                OriginId=264,
                Rank=i - 264,
                EvolveTo=i + 1 if i < 268 else 0,
                Playable=False,
                SummonCategory="None",
                SortingNumber=-1,
                Class="rifle_weak",
                CompatibleWeapons={"default": ["assaultrifle"]},
                SpineAssetName={"default": "mystery_cyborg"},
            )
            for i in range(264, 269)
        ]
        portrait = self.portrait_spec()
        rows = family + [portrait, dict(Id=292, Name="other", Playable=False)]
        binary = pack_rows([(h["Id"], 0, json.dumps(h).encode()) for h in rows])
        lines = []
        for name, value in (
            ("heroes", json.dumps(rows)),
            ("heroes-bin", binary),
            (
                "battlestyles",
                json.dumps(
                    {
                        "BattleStyles": [
                            dict(
                                Class="monster_boss_portrait",
                                Ai="BossPortrait",
                                BattleActions=["BossPortraitMeteor"],
                            )
                        ]
                    }
                ),
            ),
            ("__checksum__", "stock"),
        ):
            lines.extend([name, value, "1", digest(static_tables.record_bytes(name, value))])
        source = compress(("\n".join(lines) + "\n").encode())
        tables = static_tables.records(static_tables.decode(source))[1]
        editor.specs.update({h["Id"]: h for h in family})
        add = dict(action="add", spec=268, version=panel.info()["version"])
        with self.assertRaisesRegex(ValueError, "catalog"):
            panel.write(add)
        editor.cyborg_supported = experimental_static.supported(editor.specs, tables, 268)
        self.assertTrue(editor.cyborg_supported)
        self.assertFalse(
            experimental_static.supported(
                {**editor.specs, 268: dict(family[-1], Class="other")}, tables, 268
            )
        )
        entry = panel.info()["heroes"][-1]
        self.assertEqual(
            (entry["name"], entry["stars"], entry["types"]), ("Mystery Cyborg", 5, ["assaultrifle"])
        )

        def fetch(filename="static_data_get.bin", request=None):
            with panel.reader() as db:
                account = AccountStore(db, self.root, initialize=False)
                return experimental_static.bootstrap_seed(
                    account, account.references, filename, request, lambda *_: source
                )

        self.assertEqual(fetch(), source)
        self.assertEqual(panel.write(add)[0], 200)
        with self.assertRaisesRegex(ValueError, "already"):
            panel.write(dict(add, version=panel.info()["version"]))
        self.assertFalse(
            any(
                h["spec"] in range(264, 269)
                for h in self.server.inventory.hero_grants.info()["heroes"]
            )
        )
        result = static_tables.records(static_tables.decode(fetch()))[1]
        expected = [dict(h, Playable=True) for h in family] + rows[-2:]
        self.assertEqual(json.loads(result["heroes"][1]), expected)
        self.assertEqual(
            [json.loads(r) for _, _, r in binary_rows(result["heroes-bin"][1])], expected
        )
        for checksum, current in (("stock", False), (result["__checksum__"][1], True)):
            self.assertEqual(
                json.loads(fetch("static_data_check.bin", {"Checksum": checksum}))["UpToDate"],
                current,
            )
        editor.specs[98] = portrait
        editor.portrait_supported = experimental_static.supported(editor.specs, tables, 98)
        self.assertTrue(editor.portrait_supported)
        self.assertFalse(
            experimental_static.supported(
                editor.specs, dict(tables, battlestyles=(0, '{"BattleStyles":[]}')), 98
            )
        )
        self.assertFalse(
            experimental_static.supported({**editor.specs, 98: dict(portrait, Atk=2)}, tables, 98)
        )
        self.assertEqual(
            panel.write(dict(action="add", spec=98, version=panel.info()["version"]))[0], 200
        )
        both = static_tables.records(static_tables.decode(fetch()))[1]
        self.assertNotEqual(both["__checksum__"][1], result["__checksum__"][1])
        expected[-2] = dict(
            portrait,
            Playable=True,
            Class="monster_boss_portrait",
            PortraitAssetName="dummy_beast",
            BattleClass={"default": list(experimental_static.PRIMARY_CLASSES.values())},
            CompatibleWeapons={"default": list(experimental_static.PRIMARY_CLASSES)},
        )
        self.assertEqual(json.loads(both["heroes"][1]), expected)
        self.assertEqual(
            [json.loads(r) for _, _, r in binary_rows(both["heroes-bin"][1])], expected
        )
        self.assertEqual(both["battlestyles"], tables["battlestyles"])
        self.assertEqual(
            panel.write(dict(action="remove", spec=268, id=39, version=panel.info()["version"]))[0],
            200,
        )
        only = static_tables.records(static_tables.decode(fetch()))[1]
        self.assertEqual(json.loads(only["heroes"][1]), family + expected[-2:])
        self.assertEqual(
            panel.write(dict(action="remove", spec=98, id=40, version=panel.info()["version"]))[0],
            200,
        )
        self.assertEqual(fetch(), source)

    def test_experimental_bulk_removal_confirms_presets_and_keeps_other_heroes(self):
        editor, profile = self.seed_experimental_heroes()
        panel = self.server.inventory.experimental_heroes
        user = profile["User"]
        user["Characters"].extend([new_character(37, 284, 11), new_character(38, 287)])
        user["SelectedPresetId"] = {"Tower": 500, "Expedition": 901, "GuildRaidAndConquest": 700}
        group = {
            "Cas": 4,
            "Presets": [
                {"Id": 500, "Name": "Shared", "Characters": [{"Id": 37}, {"Id": 38}, {"Id": 27}]},
                {"Id": 700, "Characters": [{"Id": 27}]},
            ],
        }
        multi = {
            "Cas": 3,
            "Presets": [{"Id": 901, "Parties": [{"Characters": []}, {"Characters": [{"Id": 38}]}]}],
        }
        captured = {
            "UserPartyPreset2": group,
            "UserMultiPartyPreset": multi,
            "CoopExpeditionSlots": {"0": {"Dealer": {"Id": 37}}},
        }
        with closing(sqlite3.connect(editor.database)) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute(
                "UPDATE imported_account SET startup_reads=?",
                (json.dumps({"/preset/get-presets": {"value": captured}}),),
            )
            db.execute("CREATE TABLE free_awakening_nodes (hero INTEGER,node INTEGER)")
            db.executemany("INSERT INTO free_awakening_nodes VALUES(?,1)", [(27,), (37,)])
        state = panel.info()
        tokens = sorted({p["token"] for h in state["heroes"] for p in h["presets"]})
        self.assertEqual(len(tokens), 3)
        body = dict(action="remove_all", ids=[37, 38], presets=tokens, version=state["version"])
        for invalid in (
            dict(ids=[37]),
            dict(ids=[27, 37, 38]),
            dict(presets=[]),
            dict(version="stale"),
        ):
            self.assertEqual(panel.write(body | invalid)[0], 409)
        with closing(sqlite3.connect(editor.database)) as db, db:
            self.assertEqual(panel.profile(db), profile)
            self.assertEqual(preserved_read(db, "/preset/get-presets"), captured)
            user["Party"] = {"Characters": [38]}
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        with self.assertRaisesRegex(ValueError, "active party"):
            panel.write(body)
        with closing(sqlite3.connect(editor.database)) as db, db:
            self.assertEqual(panel.profile(db), profile)
            user.pop("Party")
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        self.assertEqual(panel.write(body), (200, {"removed": [37, 38], "deletedPresets": 3}))
        with panel.reader() as db:
            user["Characters"] = user["Characters"][:1]
            user["SelectedPresetId"].update(Tower=0, Expedition=0)
            user["Cas"] += 1
            self.assertEqual(panel.profile(db), profile)
            actual = preserved_read(db, "/preset/get-presets")
            self.assertEqual(
                actual["UserPartyPreset2"], {"Cas": 5, "Presets": group["Presets"][1:]}
            )
            self.assertEqual(actual["UserMultiPartyPreset"], {"Cas": 4, "Presets": []})
            self.assertIsNone(actual["CoopExpeditionSlots"]["0"]["Dealer"])
            self.assertEqual(
                db.execute("SELECT hero FROM free_awakening_nodes").fetchall(), [(27,)]
            )

    def test_experimental_single_removal_rechecks_linked_presets_and_keeps_defense(self):
        editor, profile = self.seed_experimental_heroes()
        panel = self.server.inventory.experimental_heroes
        user = profile["User"]
        user["Characters"].append(new_character(38, 287))
        user["SelectedPresetId"] = {"ColosseumAttack": 600}
        defense = {"Preset": {"Id": 600, "Characters": [{"Id": 27}]}}
        profile["UserColosseum"] = {"Formations": {"600": [2]}, "DefensePartyInfo": defense}
        group = {"Cas": 2, "Presets": [{"Id": 600, "Characters": [{"Id": 38}]}]}
        with closing(sqlite3.connect(editor.database)) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE party_preset_state (id INTEGER PRIMARY KEY, value TEXT)")
            db.execute("INSERT INTO party_preset_state VALUES (1,?)", (json.dumps(group),))
            db.execute("CREATE TABLE colosseum_attack_formations (preset_id INTEGER)")
            db.execute("INSERT INTO colosseum_attack_formations VALUES (600)")
        state = panel.info()
        body = dict(
            action="remove",
            spec=287,
            id=38,
            version=state["version"],
            presets=[state["heroes"][1]["presets"][0]["token"]],
        )
        with closing(sqlite3.connect(editor.database)) as db, db:
            group["Presets"][0]["Characters"].append({"Id": 27})
            db.execute("UPDATE party_preset_state SET value=?", (json.dumps(group),))
        self.assertEqual(panel.write(body)[0], 409)
        body["presets"] = [panel.info()["heroes"][1]["presets"][0]["token"]]
        self.assertEqual(panel.write(body)[0], 200)
        with panel.reader() as db:
            saved = panel.profile(db)
            self.assertEqual(
                saved["UserColosseum"], {"Formations": {}, "DefensePartyInfo": defense}
            )
            self.assertEqual(saved["User"]["SelectedPresetId"]["ColosseumAttack"], 0)
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM colosseum_attack_formations").fetchone()[0], 0
            )
            self.assertEqual(
                json.loads(db.execute("SELECT value FROM party_preset_state").fetchone()[0]),
                {"Cas": 3, "Presets": []},
            )

    def test_experimental_weapons_validate_owners_and_keep_presets(self):
        editor, profile = self.seed_experimental_heroes()
        api = "/api/game/heroes/experimental"
        editor.specs[287]["CompatibleWeapons"] = {"default": ["assaultrifle", "accessory"]}
        user = profile["User"]
        user["Characters"].append(new_character(38, 287))
        user["Characters"][0]["Weapon1"] = 501
        user["ItemWeapons"] = []
        for ident, kind in enumerate(
            ("assaultrifle", "assaultrifle", "bow", "assaultrifle", "shield", "assaultrifle"), 501
        ):
            item_id = 9000000 + ident
            editor.catalog.specs[item_id] = dict(
                Id=item_id,
                Type="weapon",
                WeaponType=kind,
                Rarity=4,
                Damage=0,
                IceDamage=0 if ident == 504 else 10,
            )
            user["ItemWeapons"].append(dict(Id=ident, ItemId=item_id, Amount=1, Experience=0))
        preset = {
            "Presets": [{"Id": 901, "Parties": [{"Characters": [{"Id": 38, "Weapon1": 502}]}]}]
        }
        with closing(sqlite3.connect(editor.database)) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE multi_party_preset_state (id INTEGER PRIMARY KEY, value TEXT)")
            db.execute("INSERT INTO multi_party_preset_state VALUES (1,?)", (json.dumps(preset),))
            db.execute(
                "CREATE TABLE IF NOT EXISTS weapon_option_proposals (item_id INTEGER PRIMARY KEY)"
            )
            db.execute("INSERT INTO weapon_option_proposals (item_id) VALUES (506)")
        state = self.call(api)
        hero = state["heroes"][1]
        self.assertIn("#901", hero["presets"][0]["label"])
        self.assertEqual(hero["types"], ["assaultrifle"])
        self.assertEqual(
            {w["id"]: w["owner"] for w in state["weapons"]}, {501: 27, 502: None, 503: None}
        )
        equip = dict(
            action="equip",
            spec=287,
            id=38,
            weapon=502,
            item=9000502,
            current=None,
            fromHero=None,
            version=state["version"],
        )
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(api, equip)
        self.assertEqual(locked.exception.code, 423)
        locked.exception.close()
        for change, code in (
            (dict(spec=2, id=27), 400),
            (dict(id=27), 400),
            (dict(weapon=True), 400),
            (dict(weapon=501, item=9000501), 409),
            (dict(fromHero=27), 409),
            (dict(item=9000501), 400),
            (dict(current=501), 409),
            (dict(weapon=999), 400),
            (dict(weapon=503, item=9000503), 400),
            (dict(weapon=504, item=9000504), 400),
            (dict(weapon=505, item=9000505), 400),
            (dict(weapon=506, item=9000506), 400),
        ):
            with self.subTest(change=change), self.assertRaises(HTTPError) as rejected:
                self.call(api, dict(equip, **change))
            self.assertEqual(rejected.exception.code, code)
            rejected.exception.close()
        with editor.reader() as db:
            self.assertEqual(editor.profile(db), profile)
        self.assertEqual(self.call(api, equip), dict(id=38, weapon=502))
        with self.assertRaises(HTTPError) as stale:
            self.call(api, equip)
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        current = self.call(api)
        self.assertEqual(current["heroes"][1]["weapon"], 502)
        transfer = dict(
            equip, version=current["version"], weapon=501, item=9000501, fromHero=27, current=502
        )
        self.assertEqual(self.call(api, transfer), dict(id=38, weapon=501))
        with editor.reader() as db:
            self.assertEqual(
                [c["Weapon1"] for c in editor.profile(db)["User"]["Characters"]], [None, 501]
            )
        # Unequip must still work when an obsolete weapon is no longer offered.
        del editor.catalog.specs[9000501]
        remove = dict(
            action="unequip", id=38, spec=287, current=501, version=self.call(api)["version"]
        )
        self.assertEqual(self.call(api, remove), dict(id=38, weapon=None))
        user["Characters"][0]["Weapon1"] = None
        user["Cas"] += 3
        with editor.reader() as db:
            self.assertEqual(editor.profile(db), profile)
            self.assertEqual(
                json.loads(db.execute("SELECT value FROM multi_party_preset_state").fetchone()[0]),
                preset,
            )

    def test_knight_zaco_shield_requires_sword_and_preserves_both_loadouts(self):
        editor, profile = self.seed_experimental_heroes()
        panel = self.server.inventory.experimental_heroes
        user = profile["User"]
        editor.specs[284]["CompatibleWeapons"] = {
            "default": ["onehandsword", "shield", "twohandsword"]
        }
        # An erroneous compatibility flag must not enable shields on another form.
        editor.specs[287]["CompatibleWeapons"] = editor.specs[284]["CompatibleWeapons"]
        user["Characters"].extend([new_character(37, 287, 107), new_character(38, 284)])
        user["Characters"][0].update(Weapon1=106, Weapon2=104)
        user["ItemWeapons"] = []
        for number, kind in enumerate(
            (
                "onehandsword",
                "twohandsword",
                "shield",
                "shield",
                "shield",
                "onehandsword",
                "onehandsword",
            ),
            101,
        ):
            key = 9000000 + number
            editor.catalog.specs[key] = dict(
                Id=key,
                Type="weapon",
                WeaponType=kind,
                Rarity=4,
                Defense=30 if number in (103, 104) else 0,
                Damage=0 if kind == "shield" else 10,
            )
            user["ItemWeapons"].append(dict(Id=number, ItemId=key, Amount=1, Experience=0))
        with closing(sqlite3.connect(editor.database)) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))

        def change(copy_id, current=None, shield=False, **extra):
            req = dict(
                action="equip" if copy_id else "unequip",
                id=38,
                spec=284,
                version=panel.info()["version"],
                current=current,
            )
            if shield:
                req["slot"] = "shield"
            if copy_id:
                req.update(weapon=copy_id, item=9000000 + copy_id, fromHero=None)
            req.update(extra)
            return panel.write(req)[0]

        state = panel.info()
        self.assertFalse(state["heroes"][0]["shield"]["enabled"])
        self.assertIsNone(state["heroes"][1]["shield"])
        with self.assertRaises(ValueError):
            change(103, shield=True)
        with self.assertRaises(ValueError):
            change(103, shield=True, id=37, spec=287)
        self.assertEqual(change(102), 200)
        with self.assertRaises(ValueError):
            change(103, shield=True)
        self.assertEqual(change(101, 102), 200)
        self.assertTrue(panel.info()["heroes"][0]["shield"]["enabled"])
        for copy_id, current, shield in ((103, 101, False), (102, None, True), (105, None, True)):
            with self.assertRaises(ValueError):
                change(copy_id, current, shield)
        self.assertEqual(change(103, shield=True), 200)
        self.assertEqual(panel.info()["heroes"][0]["shield"]["current"], 103)
        with self.assertRaises(ValueError):
            change(102, 101)
        with self.assertRaises(ValueError):
            change(None, 101)
        with self.assertRaises(ValueError):
            change(106, 101, fromHero=27)
        self.assertEqual(change(104, 103, True), 409)
        self.assertEqual(change(104, None, True, fromHero=27), 409)
        self.assertEqual(change(104, 103, True, fromHero=27), 200)
        user["Characters"][0]["Weapon2"] = None
        user["Characters"][-1].update(Weapon1=101, Weapon2=104)
        user["Cas"] += 4
        with editor.reader() as db:
            self.assertEqual(editor.profile(db), profile)
        # Removal must work even when the catalog no longer has the shield.
        del editor.catalog.specs[9000104]
        self.assertEqual(change(None, 104, True), 200)
        self.assertEqual(change(102, 101), 200)
        user["Characters"][-1].update(Weapon1=102, Weapon2=None)
        user["Cas"] += 2
        with editor.reader() as db:
            self.assertEqual(editor.profile(db), profile)

    def test_experimental_removal_rechecks_assignments_without_editing_presets(self):
        editor, profile = self.seed_experimental_heroes()
        panel = self.server.inventory.experimental_heroes
        profile["User"]["Characters"].append(new_character(38, 287))
        body = dict(action="remove", spec=287, id=38, version=panel.info()["version"])
        with closing(sqlite3.connect(editor.database)) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE multi_party_preset_state (id INTEGER PRIMARY KEY, value TEXT)")
            group = {"Presets": [{"Id": 901, "Parties": [{"Characters": [{"Id": 38}]}]}]}
            db.execute("INSERT INTO multi_party_preset_state VALUES (1,?)", (json.dumps(group),))
        self.assertIn("#901", panel.info()["heroes"][1]["presets"][0]["label"])
        with self.assertRaisesRegex(ValueError, "#901"):
            panel.write(body)
        with closing(sqlite3.connect(editor.database)) as db, db:
            self.assertEqual(editor.profile(db), profile)
            self.assertEqual(
                json.loads(db.execute("SELECT value FROM multi_party_preset_state").fetchone()[0]),
                group,
            )
            db.execute("DELETE FROM multi_party_preset_state")
        for key, value, reason in (
            ("Party", {"Characters": [38]}, "active party"),
            ("TrainingSlots", {"1": {"CharacterId": 38}}, "Training Room"),
            ("RepresentativeCharacterId", 38, "representative"),
        ):
            saved = dict(profile, User=dict(profile["User"], **{key: value}))
            with closing(sqlite3.connect(editor.database)) as db, db:
                db.execute("UPDATE local_account SET profile=?", (json.dumps(saved),))
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, reason):
                panel.write(body)

    def test_owned_hero_is_excluded_at_every_evolution_rank(self):
        editor, profile = self.seed_recruitment_roster()
        editor.specs[18] = dict(editor.specs[1], Id=18, Rank=5)
        api = "/api/game/heroes"
        for form in (1, 3, 18, 2):
            with self.subTest(form=form):
                profile["User"]["Characters"] = [new_character(27, form)]
                with closing(sqlite3.connect(editor.database)) as db, db:
                    db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
                catalog = self.call(api + "/catalog")
                self.assertCountEqual([h["spec"] for h in catalog["heroes"]], [4, 5, 15])
                with self.assertRaises(HTTPError) as rejected:
                    self.call(api + "/add", dict(spec=1, version=catalog["version"]))
                self.assertEqual(rejected.exception.code, 400)
                rejected.exception.close()
                with editor.reader() as db:
                    self.assertEqual(editor.profile(db), profile)

    def test_recruitment_respects_both_story_choices_in_evolved_forms(self):
        editor, profile = self.seed_recruitment_roster()
        api = "/api/game/heroes"
        for origin in (1, 2, 52, 53):
            editor.specs[origin] = dict(editor.specs[1], Id=origin, OriginId=origin)
            editor.specs[origin + 100] = dict(editor.specs[origin], Id=origin + 100, Rank=6)
        for knight, artist, other_knight, other_artist in ((1, 52, 2, 53), (2, 53, 1, 52)):
            with self.subTest(knight=knight, artist=artist):
                profile["User"]["Characters"] = [new_character(27, knight + 100)]
                with closing(sqlite3.connect(editor.database)) as db, db:
                    db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
                catalog = self.call(api + "/catalog")
                self.assertCountEqual([h["spec"] for h in catalog["heroes"]], [4, 5, 15, 52, 53])
                self.call(api + "/add", dict(spec=artist, version=catalog["version"]))
                for form in (artist, artist + 100):
                    with closing(sqlite3.connect(editor.database)) as db, db:
                        saved = editor.profile(db)
                        saved["User"]["Characters"][-1]["CharacterId"] = form
                        db.execute("UPDATE local_account SET profile=?", (json.dumps(saved),))
                    current = self.call(api + "/catalog")
                    self.assertCountEqual([h["spec"] for h in current["heroes"]], [4, 5, 15])
                    for excluded in (other_knight, other_artist):
                        with self.assertRaises(HTTPError) as rejected:
                            self.call(api + "/add", dict(spec=excluded, version=current["version"]))
                        self.assertEqual(rejected.exception.code, 400)
                        rejected.exception.close()
                    with editor.reader() as db:
                        self.assertEqual(editor.profile(db), saved)

    def test_hero_grant_fails_closed_for_unverifiable_rosters(self):
        editor, profile = self.seed_recruitment_roster()
        api = "/api/game/heroes"
        body = dict(spec=4, version=self.call(api + "/catalog")["version"])
        for roster, counter in (
            ([new_character(3, 999)], 3),
            ([new_character(3, 1), new_character(4, 3)], 4),
            ([new_character(3, 1), new_character(3, 5)], 3),
            ([new_character(3, 1)], 2),
            ([new_character(3, 1)], 0x7FFFFFFF),
        ):
            with self.subTest(roster=roster, counter=counter):
                profile["User"].update(Characters=roster, CharacterIdCounter=counter)
                with closing(sqlite3.connect(editor.database)) as db, db:
                    db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
                with self.assertRaises(HTTPError) as rejected:
                    self.call(api + "/add", body)
                self.assertEqual(rejected.exception.code, 400)
                rejected.exception.close()
                with editor.reader() as db:
                    self.assertEqual(editor.profile(db), profile)

    def seed_hero_upgrades(self):
        api = "/api/game/heroes"
        self.assertEqual(self.call(api)["heroes"], [])
        editor = self.server.inventory.heroes
        tree = Tree(
            (
                Node(0, 0, False, frozenset({1}), 10, ((70, 2),)),
                Node(0, 0, False, frozenset({0}), 10, ((70, 2),)),
            ),
            (),
            (),
        )
        editor.specs = {
            i: dict(
                Id=i,
                Name=f"archer_{i}",
                Rank=rank,
                Playable=True,
                OriginId=31,
                SummonCategory="Unique",
            )
            for i, rank in ((31, 3), (32, 4), (33, 6))
        }
        editor.specs[33]["SpineAssetName"] = {"default": "archer#archer_myth_model"}
        rules = {
            "hero_blessing.rules": ({32: 2, 33: 2}, (10, 20), 88, 39),
            "hero_evolution.rules": ({31: (3, 32, 81, 1)}, {3: {0: (40, True)}}, 90),
            "hero_limit_break.rules": ({32: (100,), 33: (100,)}, 91),
            "hero_myth.rules": ({32: (33, 93, 400)}, 1, 94, 1),
            "awakening_catalog.catalog": (
                {i: (tree, s["Rank"]) for i, s in editor.specs.items()},
                0.3,
            ),
        }
        rules["hero_awakening.catalog"] = rules["awakening_catalog.catalog"]
        for name, values in rules.items():
            self.enterContext(patch("guardian_tales.heroes." + name, return_value=values))
        policy = dict(
            client=CLIENT,
            free_experience=True,
            experience_by_level=[0, 37, 111, 222, 370, 555],
            caps=[{"opened_stage_id": 0, "max_level": 1}],
            limit_break_coefficient=1,
            blessing_coefficient=1,
            myth_coefficient=1,
            max_limit_breaks=1,
            max_bless_level=2,
            character_ids=[31, 32, 33],
            myth_ids=[33],
        )
        (self.root / "imported_training_catalog.json").write_text(json.dumps(policy))
        other = new_character(2, 31)
        with closing(sqlite3.connect(editor.database)) as db, db:
            profile = editor.profile(db)
            profile["User"].update(
                Characters=[new_character(1, 31), other], Assets=[], ItemStackables=[]
            )
            profile["UserProgress"] = {
                "StageStates": {"100010001": 7},
                "QuestProgresses": [{"Id": 39, "Grade": 0}],
            }
            profile["UserRecord"] = {"Cas": 2, "AddCharacterExperienceAmount": 0}
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO imported_account VALUES (1)")
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        return editor, other

    def test_owned_hero_upgrades_are_free_versioned_and_limited_to_the_current_form(self):
        api = "/api/game/heroes"
        editor, other = self.seed_hero_upgrades()
        roster = self.call(api)["heroes"]
        self.assertEqual([h["id"] for h in roster], [1, 2])
        self.assertTrue(all(h["upgradable"] for h in roster))
        detail = self.call(api + "/1")
        original = dict(id=1, action="evolve", value=1, version=detail["version"])
        with StateLock(self.root), self.assertRaises(HTTPError) as in_use:
            self.call(api, original)
        self.assertEqual(in_use.exception.code, 423)
        in_use.exception.close()
        for invalid in (dict(id=999), dict(action="myth"), dict(action="level", value=6)):
            with self.assertRaises(HTTPError) as rejected:
                self.call(api, original | invalid)
            self.assertEqual(rejected.exception.code, 400)
            rejected.exception.close()
        for action, value in (
            ("evolve", 1),
            ("break", 1),
            ("bless", 2),
            ("myth", 1),
            ("level", 6),
            ("awaken", 1),
            ("awaken", -1),
        ):
            detail = self.call(
                api, dict(id=1, action=action, value=value, version=detail["version"])
            )
        self.assertEqual(detail["actions"], {})
        self.assertEqual(detail["hero"]["sprite"], "/heroes/sprites/archer_33.png")
        self.assertEqual(
            detail["stats"],
            {"Level": "6 / 6", "Blessing": "2 / 2", "Limit breaks": "1 / 1", "Awakening": "2 / 2"},
        )
        with self.assertRaises(HTTPError) as stale:
            self.call(api, original)
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        with editor.reader() as db:
            user = editor.profile(db)["User"]
        self.assertEqual((user["Assets"], user["ItemStackables"]), ([], []))
        self.assertEqual(user["Characters"][1], other)
        self.assertEqual(user["Characters"][0]["AwakeningTreeGold"], 0)

    def test_panel_hero_reset_matches_preview_preserves_inventory_and_rejects_stale_requests(self):
        api = "/api/game/heroes"
        editor, other = self.seed_hero_upgrades()
        with closing(sqlite3.connect(editor.database)) as db, db:
            profile = editor.profile(db)
            user = profile["User"]
            user["Characters"][0].update(Weapon1=151, Costume=201)
            user["ItemStackables"] = [dict(Id=10, ItemId=110003, Amount=2)]
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        initial = self.call(api + "/1")
        self.assertIn("reason", initial["reset"])
        myth = self.call(api, dict(id=1, action="max", version=initial["version"]))
        self.assertEqual(myth["hero"]["form"], "Myth")
        self.assertEqual(myth["actions"], {})
        target = myth["reset"]["target"]
        self.assertEqual(target, initial["hero"])
        body = dict(id=1, action="reset", version=myth["version"])
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(api, body)
        self.assertEqual(locked.exception.code, 423)
        locked.exception.close()
        with editor.reader() as db:
            before = editor.profile(db)
        result = self.call(api, body)
        self.assertEqual(result["hero"], target)
        self.assertEqual(result["reset"], initial["reset"])
        self.assertEqual(self.call(api + "/1"), result)
        with self.assertRaises(HTTPError) as stale:
            self.call(api, body)
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        with self.assertRaises(HTTPError) as repeated:
            self.call(api, body | {"version": result["version"]})
        self.assertEqual(repeated.exception.code, 400)
        repeated.exception.close()
        before["User"]["Characters"] = [user["Characters"][0], other]
        before["User"]["Cas"] += 1
        with editor.reader() as db:
            self.assertEqual(editor.profile(db), before)

    def test_panel_hero_reset_respects_story_evolution_and_training_room(self):
        api = "/api/game/heroes"
        editor, _ = self.seed_hero_upgrades()
        for spec in editor.specs.values():
            spec["SummonCategory"] = "Story"
        with closing(sqlite3.connect(editor.database)) as db, db:
            profile = editor.profile(db)
            profile["User"]["Characters"][0].update(CharacterId=33, Experience=37)
            profile["User"]["Characters"][1]["Experience"] = 37
            profile["User"]["TrainingSlots"] = {"1": {"CharacterId": 2, "IsLevel": True}}
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        first = self.call(api + "/1")
        second = self.call(api + "/2")
        self.assertIn("Training Room", second["reset"]["reason"])
        with self.assertRaises(HTTPError) as blocked:
            self.call(api, dict(id=2, action="reset", version=second["version"]))
        self.assertEqual(blocked.exception.code, 400)
        blocked.exception.close()
        result = self.call(api, dict(id=1, action="reset", version=first["version"]))
        self.assertEqual(result["hero"], first["reset"]["target"])
        self.assertEqual((result["hero"]["spec"], result["hero"]["stars"]), (32, 5))

    def test_max_hero_is_atomic_and_stops_at_the_selected_heros_available_form(self):
        api = "/api/game/heroes"
        editor, other = self.seed_hero_upgrades()
        body = dict(id=1, action="max", version=self.call(api + "/1")["version"])
        with editor.reader() as db:
            original = editor.profile(db)
        with patch(
            "guardian_tales.heroes.hero_awakening.awaken", side_effect=ValueError("invalid tree")
        ):
            with self.assertRaises(HTTPError) as aborted:
                self.call(api, body)
            self.assertEqual(aborted.exception.code, 400)
            aborted.exception.close()
        with editor.reader() as db:
            self.assertEqual(editor.profile(db), original)
            self.assertIsNone(
                db.execute(
                    "SELECT name FROM sqlite_master WHERE name='hero_myth_requests'"
                ).fetchone()
            )

        myth = self.call(api, body)
        self.assertEqual(myth["hero"]["form"], "Myth")
        self.assertEqual(myth["stats"]["Level"], "6 / 6")
        self.assertEqual(myth["stats"]["Awakening"], "2 / 2")
        self.assertEqual(myth["actions"], {})
        self.assertEqual(self.call(api, body | {"version": myth["version"]}), myth)
        with self.assertRaises(HTTPError) as stale:
            self.call(api, body)
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        with editor.reader() as db:
            user = editor.profile(db)["User"]
        self.assertEqual(user["Characters"][1], other)
        self.assertEqual((user["Assets"], user["ItemStackables"]), ([], []))
        with patch("guardian_tales.heroes.hero_myth.rules", return_value=({}, 1, 94, 1)):
            ordinary = self.call(api, body | {"id": 2, "version": myth["version"]})
        self.assertEqual(ordinary["hero"]["spec"], 32)
        self.assertEqual(ordinary["stats"]["Level"], "5 / 5")
        self.assertEqual(ordinary["stats"]["Awakening"], "2 / 2")
        self.assertEqual(ordinary["actions"], {})

    def test_max_hero_follows_regional_ascent_before_myth_and_respects_training_locks(self):
        api = "/api/game/heroes"
        editor, _ = self.seed_hero_upgrades()
        editor.ascent_rank, editor.ascent_categories = 5, {"Story"}
        editor.specs[32].update(
            OriginId=31, SummonCategory="Story", AscendTo={"KakaoGlobal": 34, "Default": 99}
        )
        editor.specs[34] = dict(
            Id=34, OriginId=31, Name="archer_ascent", SummonCategory="Story", Rank=5, Playable=True
        )
        with patch(
            "guardian_tales.heroes.hero_myth.rules", return_value=({34: (33, 93, 400)}, 1, 94, 1)
        ):
            completed = self.call(
                api, dict(id=1, action="max", version=self.call(api + "/1")["version"])
            )
        self.assertEqual(completed["hero"]["form"], "Myth")
        self.assertEqual(completed["actions"], {})
        with closing(sqlite3.connect(editor.database)) as db, db:
            profile = editor.profile(db)
            profile["User"]["TrainingSlots"] = {"1": {"CharacterId": 2, "IsAwakening": True}}
            db.execute("UPDATE local_account SET profile=? WHERE id=1", (json.dumps(profile),))
        restricted = self.call(api, dict(id=2, action="max", version=completed["version"]))
        self.assertTrue(restricted["trainingRoom"])
        self.assertEqual(restricted["hero"]["spec"], 32)
        self.assertEqual(restricted["stats"]["Awakening"], "0 / 2")
        self.assertEqual(restricted["stats"]["Level"], "5 / 5")
        self.assertEqual(restricted["actions"], {})

    def test_custom_relic_only_extends_basic_slots_on_the_created_copy(self):
        profile = self.seed_wallet()
        profile["User"]["TrainingSlots"] = {}
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
        api = "/api/game/relics"
        version = self.call(api + "/catalog")["version"]
        create = dict(version=version, spec=4, custom=True)
        for spec in (61, 62):
            with self.assertRaises(HTTPError) as invalid:
                self.call(api + "/add", dict(create, spec=spec))
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(api + "/add", create)
        self.assertEqual(locked.exception.code, 423)
        locked.exception.close()
        ident = self.call(api + "/add", create)["id"]
        with self.assertRaises(HTTPError) as duplicate:
            self.call(api + "/add", create)
        self.assertEqual(duplicate.exception.code, 409)
        duplicate.exception.close()
        state = self.call(api)
        custom = next(r for r in state["copies"] if r["id"] == ident)
        ordinary = next(r for r in state["copies"] if r["id"] != ident)
        self.assertTrue(custom["custom"])
        self.assertFalse(ordinary["custom"])
        change = dict(group="main", slot=0, option=7, level=100)

        def edit(row, **overrides):
            return self.call(
                api,
                dict(
                    id=row["id"],
                    revision=state["revision"],
                    version=row["version"],
                    changes=[dict(change, **overrides)],
                ),
            )

        for row, overrides in (
            (ordinary, {}),
            (custom, {"group": "bonus"}),
            (custom, {"level": 101}),
            (custom, {"level": 0}),
        ):
            with self.assertRaises(HTTPError) as invalid:
                edit(row, **overrides)
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
        edit(custom)
        state = self.call(api)
        saved = next(r for r in state["copies"] if r["id"] == ident)
        self.assertEqual(saved["main"][0]["Level"], 100)
        self.assertEqual(saved["bonus"], custom["bonus"])
        self.call(api + "/delete", dict(id=ident, spec=4, version=state["inventoryVersion"]))
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM custom_relics").fetchone(), (0,))

    def test_add_relic_uses_native_star_slots_and_separate_capacity(self):
        original = self.seed_wallet()["User"]
        api = "/api/game/relics"
        catalog = self.call(api + "/catalog")
        self.assertEqual({i["spec"]: i["stars"] for i in catalog["items"]}, {4: 5, 61: 1})
        body = dict(spec=61, version=catalog["version"])
        for spec in (3, 62, 63, True):
            with self.subTest(spec=spec), self.assertRaises(HTTPError) as rejected:
                self.call(api + "/add", dict(body, spec=spec))
            self.assertEqual(rejected.exception.code, 400)
            rejected.exception.close()
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(api + "/add", body)
        self.assertEqual(locked.exception.code, 423)
        locked.exception.close()
        self.assertEqual(self.call(api + "/add", body), {"id": 21, "spec": 61})
        with self.assertRaises(HTTPError) as stale:
            self.call(api + "/add", body)
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        version = self.call(api + "/catalog")["version"]
        self.assertEqual(self.call(api + "/add", dict(spec=4, version=version))["id"], 22)
        listing = self.call(api)
        new = {r["id"]: r for r in listing["copies"]}[21]
        self.assertEqual(
            (new["spec"], new["locked"], new["equipped"], new["jewels"]), (61, False, False, 0)
        )
        for source, group in [(1, "main"), (2, "bonus")]:
            (row,) = new[group]
            self.assertEqual(
                (row["OptionSource"], row["OptionId"], row["Locked"]), (source, 7, False)
            )
            self.assertIn(row["Level"], range(1, 4))
        catalog = self.call(api + "/catalog")
        self.assertFalse(catalog["spaceAvailable"])
        with self.assertRaises(HTTPError) as full:
            self.call(api + "/add", dict(body, version=catalog["version"]))
        self.assertEqual(full.exception.code, 400)
        full.exception.close()
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            user = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])["User"]
        self.assertEqual(user["ItemMiscs"][:-2], original["ItemMiscs"])
        self.assertEqual((user["ItemIdCounter"], user["Cas"]), (22, original["Cas"] + 2))
        for field in ("ItemWeapons", "ItemStackables", "Assets", "Characters"):
            self.assertEqual(user[field], original[field])

    def test_hidden_equipment_grants_only_reviewed_missing_variants(self):
        self.seed_wallet()
        api = "/api/game/equipment"
        editor = self.server.inventory.hidden_equipment
        self.assertEqual(self.call(api)["hiddenEquipment"], [])
        version = self.call(api)["inventoryVersion"]
        payload = dict(version=version, spec=9010110)
        path = api + "/hidden/add"
        with self.assertRaises(HTTPError) as missing:
            self.call(path, payload)
        self.assertEqual(missing.exception.code, 400)
        missing.exception.close()
        self.enterContext(patch.object(editor.catalog, "icon", return_value=b"png"))
        listing = self.call(api)
        self.assertEqual([r["spec"] for r in listing["hiddenEquipment"]], [9010110, 9010274])
        blade = listing["hiddenEquipment"][0]
        self.assertEqual(blade["stats"], {"Damage": 8333.33})
        self.assertEqual(blade["skill"], "SuperLaser:MasterBladeBeam")
        for route, spec in [
            (api + "/add", 9010110),
            (path, 3),
            (path, 9010120),
            (path, 9010130),
            (path, 9010999),
            (path, 9020100),
            (api + "/add", 9020100),
        ]:
            with self.subTest(spec=spec), self.assertRaises(HTTPError) as invalid:
                self.call(route, dict(payload, spec=spec))
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(path, payload)
        self.assertEqual(locked.exception.code, 423)
        locked.exception.close()
        self.assertEqual(self.call(path, payload), dict(id=21, spec=9010110))
        with self.assertRaises(HTTPError) as stale:
            self.call(path, payload)
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        payload["version"] = self.call(api)["inventoryVersion"]
        with self.assertRaises(HTTPError) as duplicate:
            self.call(path, payload)
        self.assertEqual(duplicate.exception.code, 400)
        duplicate.exception.close()
        self.call(path, dict(payload, spec=9010274))
        listing = self.call(api)
        self.assertFalse(listing["spaceAvailable"])
        self.assertEqual(listing["rows"][-2]["options"], [])
        self.assertEqual(listing["rows"][-1]["options"][0]["OptionId"], 7)

    def test_existing_myth_copy_has_private_knowledge_chain_without_inventory_edits(self):
        profile = self.seed_wallet()
        user = profile["User"]
        user["ItemWeapons"].append(dict(user["ItemWeapons"][-1], Id=21, ItemId=9019995))
        user["ItemIdCounter"] = 21
        refs = self.server.inventory.catalog.refs
        raw = refs.read_bytes("static_data_get.bin")
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute(
                "CREATE TABLE custom_weapon_copies (owner INTEGER, copy INTEGER, "
                "spec INTEGER, base INTEGER, look INTEGER, PRIMARY KEY(owner, spec))"
            )
            db.execute(
                "INSERT INTO custom_weapon_copies VALUES (?, 21, 9019995, 58, 9010110)",
                (user["Id"],),
            )
            body = test_item_static.bootstrap_seed(
                db, refs, "static_data_get.bin", {}, lambda *_: raw
            )
            self.assertEqual(custom_weapons.bindings(db), {9019995: (58, 9010110)})
            self.assertEqual(
                json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0]), profile
            )
        native = test_item_static.item_definitions(raw)
        actual = test_item_static.item_definitions(body)
        self.assertEqual(actual[:-2], native)
        origin, copy = actual[-2:]
        self.assertEqual(origin["Id"], copy["Id"] - copy["Rarity"] + copy["OriginRarity"])
        self.assertEqual(origin["EvolveTo"], {"Default": 9019995})
        self.assertEqual(copy["Id"], 9019995)
        self.assertEqual(copy["SpriteName"], {"default": "master_sword"})
        self.assertNotIn("EvolveTo", copy)
        for item in (origin, copy):
            self.assertEqual(item["SortingNumber"], -1)
            self.assertFalse(item["Summonable"])
            self.assertFalse(item["Composable"])

    def test_custom_knowledge_chain_handles_three_tiers_and_reserved_ids(self):
        base = dict(Type="weapon", WeaponType="staff", OriginRarity=3, ExclusiveCharacterId=1)
        items = {
            103: dict(base, Id=103, Rarity=3, EvolveTo={"Default": 104}),
            104: dict(base, Id=104, Rarity=4, EvolveTo={"Default": 12, "KakaoGlobal": 105}),
            105: dict(base, Id=105, Rarity=5, SpriteName={"default": "original"}),
        }
        pairs = {9059995: (105, "retired_staff")}
        refs = self.server.inventory.catalog.refs
        family = custom_weapons.catalog_definitions(pairs, items, refs)
        self.assertEqual(family[9059993]["EvolveTo"], {"Default": 9059994})
        self.assertEqual(family[9059994]["EvolveTo"], {"Default": 9059995})
        self.assertEqual(family[9059995]["SpriteName"], items[105]["SpriteName"])
        items[9059993] = dict(Id=9059993, Type="weapon")
        standalone = custom_weapons.catalog_definitions(pairs, items, refs)
        self.assertEqual(list(standalone), [9059995])
        self.assertEqual(standalone[9059995]["OriginRarity"], 5)
        self.assertEqual(items[105]["OriginRarity"], 3)

    def test_custom_appearances_exclude_costumes_and_require_consent_for_untyped_art(self):
        profile = self.seed_wallet()
        user = profile["User"]
        user["TrainingSlots"] = {}
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
            # Databases from the original creator store numeric appearance IDs.
            db.execute(
                "CREATE TABLE custom_weapon_copies (owner INTEGER, copy INTEGER, "
                "spec INTEGER, base INTEGER, look INTEGER, PRIMARY KEY(owner, spec))"
            )
        editor = self.server.inventory.custom_weapons
        frames = {
            "staff_event": (10, 0, 20, 20),
            "tea_sword": (10, 0, 20, 20),
            "boss_sword": (30, 0, 20, 20),
            "staff_test": (50, 0, 20, 20),
            "potion": (70, 0, 20, 20),
        }
        art = "guardian_tales.inventory_panel.custom_weapons."
        self.enterContext(patch(art + "item_frames", return_value=frames))
        self.enterContext(patch(art + "ICONS")).read.return_value = b"png"
        self.enterContext(patch(art + "inventory_icon", side_effect=lambda png: png))
        self.enterContext(patch.object(custom_weapons, "item_frames", return_value=frames))
        self.enterContext(
            patch.dict(
                editor.native,
                {
                    710: dict(Id=710, Type="equipcostume", SpriteName={"default": "staff_event"}),
                    711: dict(
                        Id=711,
                        Type="weapon",
                        WeaponType="custom",
                        SpriteName={"default": "boss_sword"},
                    ),
                },
            )
        )
        api = "/api/game/equipment"
        looks = {r["spec"]: r["source"] for r in self.call(api + "/custom")["looks"]}
        self.assertEqual(looks[711], "npc")
        self.assertEqual(looks["staff_test"], "sprite")
        self.assertFalse(looks.keys() & {710, "tea_sword", "staff_event", "potion", "boss_sword"})
        self.assertEqual(self.call("/weapon-sprite/staff_test.png"), b"png")
        with self.assertRaises(HTTPError) as forbidden:
            self.call("/weapon-sprite/tea_sword.png")
        self.assertEqual(forbidden.exception.code, 404)
        forbidden.exception.close()
        payload = dict(
            id=15, look="staff_test", mixed=True, version=self.call(api)["inventoryVersion"]
        )
        for invalid in [
            dict(look=710),
            dict(look="tea_sword"),
            dict(look="../staff_test"),
            dict(look=[]),
            dict(look=711, mixed=False),
            dict(mixed=False),
        ]:
            with self.assertRaises(HTTPError) as rejected:
                self.call(api + "/custom", dict(payload, **invalid))
            self.assertEqual(rejected.exception.code, 400)
            rejected.exception.close()
        result = self.call(api + "/custom", payload)
        listing = self.call(api)
        self.assertEqual(listing["rows"][-1]["appearance"], "staff_test")
        with editor.reader() as db:
            pairs = custom_weapons.bindings(db)
            refs = editor.catalog.refs
            clone = custom_weapons.definitions(pairs, editor.native, refs)[result["spec"]]
            self.assertEqual(clone["SpriteName"], {"default": "staff_test"})
            self.assertEqual(clone["WeaponType"], "onehandsword")
            with patch.object(custom_weapons, "item_frames", return_value={}):
                fallback = custom_weapons.definitions(pairs, editor.native, refs)[result["spec"]]
                self.assertEqual(fallback.get("SpriteName"), editor.native[5].get("SpriteName"))
        self.call(api + "/force-delete", dict(result, version=listing["inventoryVersion"]))
        with editor.reader() as db:
            self.assertFalse(custom_weapons.bindings(db))
            self.assertEqual(editor.profile(db)["User"]["ItemWeapons"], user["ItemWeapons"])

    def test_custom_weapon_copies_owned_exclusive_and_removes_only_the_variant(self):
        profile = self.seed_wallet()
        user = profile["User"]
        user["TrainingSlots"] = {}
        api = "/api/game/equipment"
        editor = self.server.inventory.custom_weapons
        self.enterContext(patch.object(editor.catalog, "icon", return_value=b"png"))
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
        catalog = self.call(api + "/custom")
        self.assertIn("5", catalog["bases"])
        self.assertIn(9010110, [r["spec"] for r in catalog["looks"]])
        payload = dict(id=15, look=9010110, mixed=False, version=self.call(api)["inventoryVersion"])
        for invalid in [dict(id=11), dict(look=5), dict(look=9020100), dict(mixed=1)]:
            with self.assertRaises(HTTPError) as rejected:
                self.call(api + "/custom", dict(payload, **invalid))
            self.assertEqual(rejected.exception.code, 400)
            rejected.exception.close()
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(api + "/custom", payload)
        self.assertEqual(locked.exception.code, 423)
        locked.exception.close()
        with patch.dict(editor.catalog.specs[9010110], WeaponType="basket"):
            with self.assertRaises(HTTPError) as mismatch:
                self.call(api + "/custom", payload)
            self.assertEqual(mismatch.exception.code, 400)
            mismatch.exception.close()
            result = self.call(api + "/custom", dict(payload, mixed=True))
        with self.assertRaises(HTTPError) as stale:
            self.call(api + "/custom", payload)
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        listing = self.call(api)
        self.assertEqual(listing["rows"][-1]["appearance"], 9010110)
        refs = editor.catalog.refs
        raw = refs.read_bytes("static_data_get.bin")

        def overlay(db):
            return test_item_static.bootstrap_seed(
                db, refs, "static_data_get.bin", {}, lambda *_: raw
            )

        with editor.reader() as db:
            actual = editor.profile(db)["User"]["ItemWeapons"]
            original = user["ItemWeapons"]
            self.assertEqual(actual[:-1], original)
            self.assertEqual(actual[-1], dict(original[-1], Id=result["id"], ItemId=result["spec"]))
            items = test_item_static.item_definitions(overlay(db))
            clone = items[-1]
            self.assertEqual(clone["Id"], result["spec"])
            self.assertEqual(clone["WeaponType"], "onehandsword")
            self.assertEqual(clone["SpriteName"], {"default": "master_sword"})
            self.assertNotIn("SuperBattleAction", clone)
            self.assertNotIn("Damage", clone)
            self.assertEqual(clone["ExclusiveCharacterId"], 1)
        self.call(api + "/force-delete", dict(result, version=listing["inventoryVersion"]))
        with editor.reader() as db:
            self.assertEqual(editor.profile(db)["User"]["ItemWeapons"], original)
            self.assertEqual(overlay(db), raw)

    def test_retired_oni_club_remains_removable_from_owned_equipment(self):
        profile = self.seed_wallet()
        user = profile["User"]
        user.update(ItemIdCounter=21, TrainingSlots={})
        user["ItemWeapons"].append(
            dict(Id=21, ItemId=9020100, Amount=1, Locked=False, Experience=0)
        )
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
        api = "/api/game/equipment"
        listing = self.call(api)
        self.assertNotIn(9020100, {item["spec"] for item in listing["hiddenEquipment"]})
        self.assertIn((21, 9020100), {(item["id"], item["spec"]) for item in listing["rows"]})
        self.call(api + "/delete", dict(version=listing["inventoryVersion"], id=21, spec=9020100))
        self.assertEqual(
            self.call(api)["rows"], [row for row in listing["rows"] if row["id"] != 21]
        )

    def test_remove_all_hidden_equipment_is_atomic_and_preserves_teams(self):
        self.check_collection_removal("hidden")

    def test_remove_all_custom_weapons_is_atomic_and_preserves_originals_and_hidden_gear(self):
        self.check_collection_removal("custom")

    def check_collection_removal(self, collection):
        profile = self.seed_wallet()
        user = profile["User"]
        user.update(
            TrainingSlots={"2": {"ItemId": 22}},
            ItemIdCounter=23,
            Characters=[dict(Id=1, Weapon1=21, Accessory1=15)],
        )
        custom = collection == "custom"
        if custom:
            user["ItemWeapons"].append(
                dict(Id=10, ItemId=9010110, Amount=1, Locked=True, Experience=0)
            )
        original = list(user["ItemWeapons"])
        specs = (9019994, 9019984, 9019974) if custom else (9010110, 9010110, 9010274)
        copies = [dict(id=i, spec=spec) for i, spec in enumerate(specs, start=21)]
        user["ItemWeapons"].extend(
            dict(Id=c["id"], ItemId=c["spec"], Amount=1, Locked=True, Experience=0) for c in copies
        )
        member = dict(Id=1, Weapon1=23, Accessory=15)
        defense = dict(Preset=dict(Characters=[member]), Formation=dict(Positions=[13]))
        profile["UserColosseum"] = dict(DefensePartyInfo=defense)
        preset = dict(Cas=2, Presets=[dict(Id=600, Characters=[member])])
        profile["UserPartyPreset"] = preset
        team = dict(
            id="rival",
            members=[member],
            positions=[13],
            items={"23": specs[2], "15": 3},
            upgrades={"23": {}, "15": {}},
        )
        library = dict(revision=2, teams=[team], slots=["rival", None, None])
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))
        with db:
            if custom:
                db.execute(
                    "CREATE TABLE custom_weapon_copies (owner INTEGER, copy INTEGER, "
                    "spec INTEGER, base INTEGER, look, PRIMARY KEY(owner, spec))"
                )
                db.executemany(
                    "INSERT INTO custom_weapon_copies VALUES (?, ?, ?, 5, ?)",
                    [
                        (user["Id"], 21, specs[0], 9010110),
                        (user["Id"], 22, specs[1], "retired_staff"),
                        (user["Id"], 23, specs[2], 9010274),
                        (user["Id"] + 1, 21, specs[0], 9010110),
                    ],
                )
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
            db.execute("CREATE TABLE colosseum_practice (owner INTEGER PRIMARY KEY, value TEXT)")
            db.execute(
                "INSERT INTO colosseum_practice VALUES (?,?)", (user["Id"], json.dumps(library))
            )
            for table, value in (("colosseum_defense", defense), ("party_preset_state", preset)):
                db.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, value TEXT)")
                db.execute(f"INSERT INTO {table} VALUES (1,?)", (json.dumps(value),))

        api = "/api/game/equipment"
        path = f"{api}/{collection}/remove-all"
        listing = self.call(api)
        if custom:
            self.assertEqual(
                [r["id"] for r in listing["rows"] if r.get("appearance")], [21, 22, 23]
            )
        body = dict(version=listing["inventoryVersion"], copies=copies)

        def reject(payload, code):
            with self.assertRaises(HTTPError) as error:
                self.call(path, payload)
            self.assertEqual(error.exception.code, code)
            error.exception.close()

        with StateLock(self.root):
            reject(body, 423)
        reject(dict(body, copies=copies[:-1]), 400)
        reject(dict(body, copies=copies + [dict(id=15, spec=5)]), 400)
        if custom:
            reject(dict(body, copies=copies + [dict(id=10, spec=9010110)]), 400)
        reject(dict(body, copies=copies + copies[:1]), 400)
        # Fail after preset writes and check that all edits roll back together.
        user["TrainingSlots"] = []
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        reject(body, 400)

        def read(table):
            return json.loads(db.execute(f"SELECT value FROM {table}").fetchone()[0])

        self.assertEqual(read("colosseum_practice"), library)
        self.assertEqual(read("colosseum_defense"), defense)
        self.assertEqual(read("party_preset_state"), preset)
        if custom:
            self.assertEqual(len(custom_weapons.owned_copies(db, user)), 3)
        user["TrainingSlots"] = {"2": {"ItemId": 22}}
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        result = self.call(path, body)
        self.assertEqual(result["ids"], [21, 22, 23])
        if custom:
            self.assertEqual(
                db.execute("SELECT owner, copy FROM custom_weapon_copies").fetchall(),
                [(user["Id"] + 1, 21)],
            )
            self.assertFalse(any(row.get("appearance") for row in self.call(api)["rows"]))
        reject(body, 409)
        user["Cas"] += 1
        user["ItemWeapons"] = original
        user["Characters"][0]["Weapon1"] = None
        user["TrainingSlots"]["2"]["ItemId"] = 0
        member["Weapon1"] = None
        preset["Cas"] += 1
        library["revision"] += 1
        del team["items"]["23"], team["upgrades"]["23"]
        self.assertEqual(read("colosseum_practice"), library)
        self.assertEqual(read("colosseum_defense"), defense)
        self.assertEqual(read("party_preset_state"), preset)
        self.assertEqual(
            json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0]), profile
        )

    def test_hidden_equipment_removal_keeps_regular_gear_and_survives_missing_art(self):
        profile = self.seed_wallet()
        user = profile["User"]
        user.update(
            TrainingSlots={"2": {"ItemId": 21}},
            ItemIdCounter=21,
            Characters=[dict(Id=1, Weapon1=21, Weapon2=15)],
        )
        original = list(user["ItemWeapons"])
        user["ItemWeapons"].append(dict(Id=21, ItemId=9010110, Amount=1, Locked=True, Experience=0))
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
        api = "/api/game/equipment"
        listing = self.call(api)
        self.assertEqual([r["spec"] for r in listing["hiddenEquipment"]], [9010110])
        body = dict(version=listing["inventoryVersion"], id=21, spec=9010110)
        with self.assertRaises(HTTPError) as wrong:
            self.call(api + "/force-delete", dict(body, id=15))
        self.assertEqual(wrong.exception.code, 400)
        wrong.exception.close()
        self.call(api + "/force-delete", body)
        saved = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])["User"]
        self.assertEqual(saved["ItemWeapons"], original)
        self.assertEqual(saved["Characters"], [dict(Id=1, Weapon1=None, Weapon2=15)])
        self.assertEqual(saved["TrainingSlots"]["2"]["ItemId"], 0)
        self.assertEqual(self.call(api)["hiddenEquipment"], [])

    def test_add_standard_equipment_and_reject_replayed_or_unlisted_grants(self):
        original = self.seed_wallet()["User"]
        catalog = self.call("/api/game/equipment/catalog")
        # A formerly hidden variant released by the installed catalog belongs here.
        self.assertEqual({i["spec"] for i in catalog["items"]}, {3, 5, 10, 56, 57, 58, 9010130})
        path = "/api/game/equipment/add"
        payload = dict(spec=3, version=catalog["version"])
        for spec in (1, 50, 51, 52, 53, 54, 55, 59, True):
            with self.subTest(spec=spec), self.assertRaises(HTTPError) as invalid:
                self.call(path, dict(payload, spec=spec))
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(path, payload)
        self.assertEqual(locked.exception.code, 423)
        locked.exception.close()
        self.assertEqual(self.call(path, payload), {"id": 21, "spec": 3})
        with self.assertRaises(HTTPError) as stale:
            self.call(path, payload)
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        version = self.call("/api/game/equipment/catalog")["version"]
        self.assertEqual(self.call(path, dict(spec=10, version=version))["id"], 22)
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            user = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])["User"]
        self.assertEqual(user["ItemWeapons"][:-2], original["ItemWeapons"])
        self.assertEqual(user["ItemMiscs"], original["ItemMiscs"])
        self.assertEqual(user["ItemStackables"], original["ItemStackables"])
        self.assertEqual(user["Assets"], original["Assets"])
        self.assertEqual((user["ItemIdCounter"], user["Cas"]), (22, original["Cas"] + 2))
        ring, shield = user["ItemWeapons"][-2:]
        self.assertEqual((ring["Experience"], ring["LimitBreaks"], ring["Locked"]), (0, 0, False))
        (option,) = ring["Options"]
        self.assertIn(option["Level"], (1, 2, 3))
        self.assertEqual(
            (option["OptionId"], option["Locked"], option["OptionSource"]), (7, False, 0)
        )
        self.assertIsNone(shield["Options"])
        catalog = self.call("/api/game/equipment/catalog")
        self.assertFalse(catalog["spaceAvailable"])
        with self.assertRaises(HTTPError) as full:
            self.call(path, dict(spec=5, version=catalog["version"]))
        self.assertEqual(full.exception.code, 400)
        full.exception.close()

    def test_delete_exact_equipped_copy_preserves_duplicates_and_clears_only_its_roll(self):
        original = self.seed_wallet()
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))
        user = original["User"]
        user.update(TrainingSlots={}, Characters=[{"Weapon1": 11, "Relic": 12}], ItemIdCounter=25)
        user["ItemWeapons"][0]["Locked"] = False
        user["ItemWeapons"].append(dict(user["ItemWeapons"][0], Id=24))
        user["ItemMiscs"].append(dict(user["ItemMiscs"][0], Id=25))
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(original),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
            db.execute("CREATE TABLE relic_option_proposals (item_id INTEGER PRIMARY KEY)")
            db.executemany("INSERT INTO relic_option_proposals VALUES(?)", [(12,), (25,)])
        for section, ident, spec, bucket, field in (
            ("equipment", 11, 3, "ItemWeapons", "Weapon1"),
            ("relics", 12, 4, "ItemMiscs", "Relic"),
        ):
            with self.subTest(section=section):
                api = "/api/game/" + section
                payload = dict(id=ident, spec=spec, version=self.call(api)["inventoryVersion"])
                with StateLock(self.root), self.assertRaises(HTTPError) as locked:
                    self.call(api + "/delete", payload)
                self.assertEqual(locked.exception.code, 423)
                locked.exception.close()
                user["Cas"] += 1
                self.assertEqual(
                    self.call(api + "/delete", payload), {"id": ident, "revision": user["Cas"]}
                )
                with self.assertRaises(HTTPError) as replay:
                    self.call(api + "/delete", payload)
                self.assertEqual(replay.exception.code, 409)
                replay.exception.close()
                user[bucket] = [row for row in user[bucket] if row["Id"] != ident]
                user["Characters"][0][field] = None
                self.assertEqual(
                    json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0]),
                    original,
                )
        self.assertEqual(
            db.execute("SELECT item_id FROM relic_option_proposals").fetchall(), [(25,)]
        )

    def test_lock_and_unlock_preserve_equipped_copies_option_locks_jewels_and_duplicate_items(self):
        profile = self.seed_wallet()
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))
        user = profile["User"]
        weapon = user["ItemWeapons"][0]
        relic = user["ItemMiscs"][0]
        weapon["Options"][0]["Locked"] = True
        relic.update(Locked=True, JewelSlots=[300])
        relic["RelicOptions"][0]["Locked"] = True
        user.update(Characters=[{"Weapon1": 11, "Relic": 12}], ItemIdCounter=27)
        user["ItemWeapons"].extend((dict(weapon, Id=24), dict(weapon, Id=26, Locked=False)))
        user["ItemMiscs"].extend((dict(relic, Id=25), dict(relic, Id=27, Locked=False)))
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        for section, row in (("equipment", weapon), ("relics", relic)):
            api = "/api/game/" + section
            for action, protected in (("unlock", False), ("lock", True)):
                with self.subTest(section=section, action=action):
                    path = api + "/" + action
                    payload = dict(
                        id=row["Id"], spec=row["ItemId"], version=self.call(api)["inventoryVersion"]
                    )
                    with StateLock(self.root), self.assertRaises(HTTPError) as busy:
                        self.call(path, payload)
                    self.assertEqual(busy.exception.code, 423)
                    busy.exception.close()
                    result = self.call(path, payload)
                    user["Cas"] += 1
                    row["Locked"] = protected
                    self.assertIs(result["locked"], protected)
                    self.assertEqual(result["revision"], user["Cas"])
                    self.assertEqual(result["inventoryVersion"], self.call(api)["inventoryVersion"])
                    with self.assertRaises(HTTPError) as stale:
                        self.call(path, payload)
                    self.assertEqual(stale.exception.code, 409)
                    stale.exception.close()
                    self.assertEqual(
                        self.call(path, dict(payload, version=result["inventoryVersion"])), result
                    )
                    self.assertEqual(
                        json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0]),
                        profile,
                    )

    def test_bulk_actions_validate_every_copy_and_commit_each_selection_once(self):
        profile = self.seed_wallet()
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))
        user = profile["User"]
        user.update(TrainingSlots={}, Characters=[{"Weapon1": 11, "Relic": 12}], ItemIdCounter=27)
        for bucket, duplicate, sibling in (("ItemWeapons", 24, 26), ("ItemMiscs", 25, 27)):
            first = user[bucket][0]
            first["Locked"] = False
            user[bucket].extend((dict(first, Id=duplicate, Locked=True), dict(first, Id=sibling)))
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")

        def saved():
            return json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])

        for tab, bucket, field, duplicate in (
            ("equipment", "ItemWeapons", "Weapon1", 24),
            ("relics", "ItemMiscs", "Relic", 25),
        ):
            with self.subTest(tab=tab):
                api = "/api/game/" + tab
                first = user[bucket][0]
                selected = [first, next(r for r in user[bucket] if r["Id"] == duplicate)]
                copies = [dict(id=r["Id"], spec=r["ItemId"]) for r in selected]
                payload = dict(copies=copies, version=self.call(api)["inventoryVersion"])

                def reject(action, body, status):
                    with self.assertRaises(HTTPError) as error:
                        self.call(api + "/" + action, body)
                    self.assertEqual(error.exception.code, status)
                    error.exception.close()
                    self.assertEqual(saved(), profile)

                reject("delete", payload, 400)  # Last selected copy is locked.
                reject("lock", dict(payload, copies=[copies[0], copies[0]]), 400)
                reject("lock", dict(payload, copies=[copies[0], dict(copies[1], spec=999)]), 400)
                with StateLock(self.root):
                    reject("unlock", payload, 423)
                for action, locked in (("lock", True), ("unlock", False)):
                    old_token = payload["version"]
                    result = self.call(api + "/" + action, payload)
                    user["Cas"] += 1
                    for row in selected:
                        row["Locked"] = locked
                    self.assertEqual(result["ids"], [r["Id"] for r in selected])
                    self.assertIs(result["locked"], locked)
                    self.assertEqual(result["revision"], user["Cas"])
                    self.assertEqual(saved(), profile)
                    payload["version"] = result["inventoryVersion"]
                    reject("delete", dict(payload, version=old_token), 409)

                result = self.call(api + "/delete", payload)
                user["Cas"] += 1
                user[bucket] = [r for r in user[bucket] if r not in selected]
                user["Characters"][0][field] = None
                self.assertEqual(result["revision"], user["Cas"])
                self.assertEqual(result["inventoryVersion"], self.call(api)["inventoryVersion"])
                self.assertEqual(saved(), profile)
                reject("delete", payload, 409)

    def test_force_delete_equipment_releases_only_matching_slots_in_live_presets(self):
        profile = self.seed_wallet()
        user = profile["User"]
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))
        user.update(
            Characters=[dict(Id=11, Weapon1=11, Relic=12, EquipCostumes={"1": 15, "2": 12})],
            TrainingSlots={"2": {"Id": 2, "ItemId": 15, "IsLevel": True}},
            ItemIdCounter=22,
        )
        unchanged = {"Cas": 8, "Presets": [{"Id": 15, "Characters": [{"Id": 11, "Relic": 12}]}]}
        hero = {"Id": 11, "Weapon1": 11, "Weapon2": 15, "Relic": 12}
        party = {"Cas": 3, "Presets": [{"Id": 15, "Characters": [hero]}]}
        multi = {"Cas": 4, "Presets": [{"Id": 11, "Parties": [{"Characters": [hero]}]}]}
        coop = {"0": {"Id": 15, "Dealer": hero}}
        captured = {
            "UserPartyPreset2": unchanged,
            "UserCharacterListPreset": unchanged,
            "UserMultiPartyPreset": multi,
            "CoopExpeditionSlots": coop,
        }
        raw = json.dumps({"/preset/get-presets": {"value": captured}})
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
            db.execute("INSERT INTO imported_account VALUES(1,?)", (raw,))
            db.execute("CREATE TABLE party_preset_state (id INTEGER PRIMARY KEY, value TEXT)")
            db.execute("INSERT INTO party_preset_state VALUES(1,?)", (json.dumps(party),))
        api = "/api/game/equipment"
        body = dict(
            copies=[dict(id=11, spec=3), dict(id=15, spec=5)],
            version=self.call(api)["inventoryVersion"],
        )
        with StateLock(self.root), self.assertRaises(HTTPError) as busy:
            self.call(api + "/force-delete", body)
        self.assertEqual(busy.exception.code, 423)
        busy.exception.close()
        # Fail after overlay writes and verify they roll back with the profile.
        user["TrainingSlots"] = []
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        with self.assertRaises(HTTPError) as invalid:
            self.call(api + "/force-delete", body)
        self.assertEqual(invalid.exception.code, 400)
        invalid.exception.close()
        self.assertEqual(
            preserved_read(db, "/preset/get-presets"), dict(captured, UserPartyPreset2=party)
        )
        self.assertEqual(
            json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0]), profile
        )
        user["TrainingSlots"] = {"2": {"Id": 2, "ItemId": 15, "IsLevel": True}}
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        result = self.call(api + "/force-delete", body)
        self.assertEqual(result["revision"], user["Cas"] + 1)
        self.assertEqual(result["ids"], [11, 15])
        user["Cas"] += 1
        user["ItemWeapons"] = []
        user["Characters"][0].update(Weapon1=None, EquipCostumes={"2": 12})
        user["TrainingSlots"]["2"]["ItemId"] = 0
        self.assertEqual(
            json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0]), profile
        )
        hero.update(Weapon1=None, Weapon2=None)
        party["Cas"] += 1
        multi["Cas"] += 1
        self.assertEqual(
            preserved_read(db, "/preset/get-presets"), dict(captured, UserPartyPreset2=party)
        )
        self.assertEqual(
            db.execute("SELECT startup_reads FROM imported_account").fetchone()[0], raw
        )
        with self.assertRaises(HTTPError) as stale:
            self.call(api + "/force-delete", body)
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()

    def test_force_delete_relics_recovers_all_jewels_once_and_rejects_invalid_sockets(self):
        profile = self.seed_wallet()
        user = profile["User"]
        source = user["ItemMiscs"][0]
        source.update(Locked=True, JewelSlots=[300, None])
        duplicate = dict(source, Id=24, JewelSlots=[9999])
        sibling = dict(source, Id=25)
        user["ItemMiscs"].extend([duplicate, sibling])
        user.update(TrainingSlots={}, Characters=[{"Relic": 12}], ItemIdCounter=25)
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
        api = "/api/game/relics"
        version = self.call(api)["inventoryVersion"]
        batch = dict(copies=[dict(id=12, spec=4), dict(id=24, spec=4)], version=version)
        for body in (batch, dict(batch, copies=[dict(id=12, spec=4), dict(id=11, spec=3)])):
            with self.assertRaises(HTTPError) as invalid:
                self.call(api + "/force-delete", body)
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
            self.assertEqual(
                json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0]), profile
            )
        duplicate["JewelSlots"] = [300, 0]
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        self.call(api + "/force-delete", batch)
        saved = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])["User"]
        self.assertEqual(saved["ItemMiscs"], [sibling])
        self.assertEqual(saved["ItemStackables"][:-1], user["ItemStackables"])
        recovered = saved["ItemStackables"][-1]
        self.assertEqual((recovered["Id"], recovered["ItemId"], recovered["Amount"]), (26, 300, 2))
        self.assertEqual(saved["Characters"], [{"Relic": None}])
        self.assertEqual(saved["Cas"], user["Cas"] + 1)
        self.call(
            api + "/force-delete", dict(id=25, spec=4, version=self.call(api)["inventoryVersion"])
        )
        saved = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])["User"]
        self.assertEqual((saved["ItemIdCounter"], saved["ItemStackables"][-1]["Amount"]), (26, 3))

    def test_batch_larger_than_a_page_fits_in_one_protection_request(self):
        profile = self.seed_wallet()
        user = profile["User"]
        rows = [dict(user["ItemWeapons"][0], Id=i, Locked=False) for i in range(100, 300)]
        user["ItemWeapons"].extend(rows)
        user["ItemIdCounter"] = 299
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        api = "/api/game/equipment"
        result = self.call(
            api + "/lock",
            dict(
                copies=[dict(id=row["Id"], spec=row["ItemId"]) for row in rows],
                version=self.call(api)["inventoryVersion"],
            ),
        )
        self.assertEqual(result["ids"], [row["Id"] for row in rows])
        self.assertEqual(result["revision"], user["Cas"] + 1)
        self.assertTrue(all(row["locked"] for row in self.call(api)["rows"] if row["id"] >= 100))

    def test_panel_unlock_checks_inventory_spec_and_unambiguous_owned_id(self):
        profile = self.seed_wallet()
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))
        version = self.call("/api/game/equipment")["inventoryVersion"]
        user = profile["User"]
        user["ItemMiscs"].append(dict(Id=21, ItemId=2, Amount=1, Locked=True))
        user["ItemIdCounter"] = 21
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))

        def reject(section, ident, spec):
            with self.assertRaises(HTTPError) as error:
                self.call(
                    "/api/game/" + section + "/unlock", dict(id=ident, spec=spec, version=version)
                )
            self.assertEqual(error.exception.code, 400)
            error.exception.close()
            self.assertEqual(
                json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0]), profile
            )

        reject("equipment", 12, 4)
        reject("equipment", 11, 5)
        reject("relics", 11, 3)
        reject("relics", 21, 2)
        user["ItemMiscs"][-1]["Id"] = 11
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        reject("equipment", 11, 3)

    def test_panel_delete_rejects_protected_wrong_section_stack_and_stale_selection(self):
        profile = self.seed_wallet()
        user = profile["User"]
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))
        user["TrainingSlots"] = {"2": {"ItemId": 15}}
        user["ItemWeapons"][1]["Locked"] = False
        user["ItemMiscs"][0]["JewelSlots"] = [300]
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY, startup_reads TEXT)")
        version = self.call("/api/game/equipment")["inventoryVersion"]

        def reject(section, ident, spec, status=400, token=version):
            with self.assertRaises(HTTPError) as error:
                self.call(
                    "/api/game/" + section + "/delete", dict(id=ident, spec=spec, version=token)
                )
            self.assertEqual(error.exception.code, status)
            error.exception.close()
            self.assertEqual(
                json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0]), profile
            )

        reject("equipment", 11, 3)  # Locked.
        reject("equipment", 15, 5)  # Training Room.
        reject("relics", 12, 4)  # Socketed jewel.
        reject("relics", 12, 4, 409, "99:10")  # Same revision, different owner.
        reject("equipment", 12, 4)
        reject("relics", 11, 3)
        reject("equipment", 13, 1)
        user["ItemMiscs"][0]["JewelSlots"] = [None]
        user["ItemMiscs"].append(dict(Id=23, ItemId=2, Amount=1, Locked=False))
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            presets = {"/preset/get-presets": {"value": {"Presets": [{"Relic": 12}]}}}
            db.execute("INSERT INTO imported_account VALUES(1,?)", (json.dumps(presets),))
        reject("relics", 12, 4)  # Saved preset.
        reject("relics", 23, 2)  # Other miscellaneous inventory.

    def test_catalog_adds_limited_collaboration_weapons_and_their_linked_myth_forms(self):
        self.seed_wallet()
        api = "/api/game/equipment"
        catalog = self.call(api + "/catalog")
        collabs = [item for item in catalog["items"] if item["collaborationId"]]
        self.assertEqual(
            {(i["spec"], i["stars"], i["collaborationId"]) for i in collabs},
            {(57, 5, 6), (58, 6, 6)},
        )
        version = catalog["version"]
        for item in collabs:
            self.assertEqual(item["ribbons"], ["exclusive-collab"])
            saved = self.call(api + "/add", dict(spec=item["spec"], version=version))
            inventory = self.call(api)
            row = next(row for row in inventory["rows"] if row["id"] == saved["id"])
            self.assertEqual(
                (row["spec"], row["stars"], row["level"]), (item["spec"], item["stars"], 1)
            )
            self.assertIn("exclusive-collab", row["ribbons"])
            version = inventory["inventoryVersion"]

    def test_catalog_grants_the_selected_native_star_variant(self):
        self.seed_wallet()
        catalog = self.call("/api/game/equipment/catalog")
        variants = {item["spec"]: item for item in catalog["items"]}
        self.assertEqual((variants[5]["stars"], variants[56]["stars"]), (5, 6))
        self.assertEqual(variants[56]["grade"], variants[5]["grade"])
        self.assertEqual(variants[56]["exclusiveHero"], 1)
        saved = self.call("/api/game/equipment/add", {"spec": 56, "version": catalog["version"]})
        copies = {item["id"]: item for item in self.call("/api/game/equipment")["rows"]}
        self.assertEqual((copies[saved["id"]]["spec"], copies[saved["id"]]["stars"]), (56, 6))
        self.assertEqual((copies[15]["spec"], copies[15]["stars"]), (5, 5))

    def test_either_dashboard_serves_both_sections_on_the_same_save(self):
        game_panel = WebPanel(
            ReferenceData(self.root), 0, database=self.root / "server.sqlite3", art_dir=self.root
        )
        game_panel.start()
        self.addCleanup(game_panel.stop)
        with StateLock(self.root):
            for panel, landing in ((self.server, "/equipment"), (game_panel, "/raid")):
                with self.subTest(landing=landing):
                    self.origin = f"http://127.0.0.1:{panel.server_port}"
                    self.assertEqual(self.call("/"), self.call(landing))
                    for page in ("/raid", "/tetis", "/equipment", "/mastery"):
                        html = self.call(page)
                        self.assertIn(b'aria-label="Dashboard sections"', html)
                        self.assertIn(b'id="service-controls"', html)
                    equipment = self.call("/api/game/equipment")
                    self.assertEqual({row["id"] for row in equipment["rows"]}, {11, 15})
                    self.assertFalse(equipment["writable"])
                    self.assertFalse(self.call("/api/game/status")["writable"])

    def test_closing_equipment_preview_discards_the_copy_and_keeps_dashboard_open(self):
        self.seed_wallet()
        preview = self.call("/api/inventory")
        ring = next(row for row in preview["rows"] if row["id"] == 11)
        self.call("/api/lock", dict(id=11, locked=False, revision=preview["revision"]))
        self.assertTrue(ring["locked"])
        self.assertFalse(
            next(row for row in self.call("/api/inventory")["rows"] if row["id"] == 11)["locked"]
        )
        self.assertEqual(self.call("/api/preview/close", {}), {"closed": True})
        self.assertEqual(self.call("/api/inventory")["rows"], preview["rows"])
        self.assertTrue(self.call("/raid"))

    def test_controller_icons_prefer_item_art_and_fall_back_to_the_exact_ui_frame(self):
        module = "guardian_tales.inventory_panel.catalog"
        with (
            patch(module + ".ICONS") as items,
            patch(module + ".UI") as ui,
            patch(module + ".inventory_icon", side_effect=lambda png: png),
        ):
            items.read.side_effect = [b"regular icon", FileNotFoundError(), FileNotFoundError()]
            ui.read.side_effect = [b"selectable icon", FileNotFoundError()]
            self.assertEqual(self.call("/icon/110007.png"), b"regular icon")
            items.read.assert_called_once_with(
                self.server.inventory.catalog.refs, frame="ic_drone_controller"
            )
            ui.read.assert_not_called()
            self.assertEqual(self.call("/icon/110015.png"), b"selectable icon")
            ui.read.assert_called_once_with(
                self.server.inventory.catalog.refs, frame="ic_drone_controller_2"
            )
            with self.assertRaises(HTTPError) as missing:
                self.call("/icon/110015.png")
            self.assertEqual(missing.exception.code, 404)

    def seed_wallet(self):
        (self.root / "stamina_purchase_catalog.json").write_text(
            json.dumps(
                dict(amount_per_charge=50, gem_prices=[100], max_storage=3000, daily_limit=1)
            )
        )
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            profile = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
            profile["User"].update(
                Name="Player",
                HashTag="00001",
                ItemIdCounter=20,
                Assets=[
                    dict(Id=70001, Amount=5, Spent=-10),
                    dict(Id=70003, Amount=8, Spent=9),
                    dict(Id=70006, Amount=90, Spent=12, MaxAdj=27, NextCharge="saved timer"),
                    dict(Id=70032, Amount=2990, Spent=8),
                ],
            )
            profile["GuildMember"] = dict(UserId=1, Name="Player", HashTag="00001", Cas=4)
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
            db.execute("CREATE TABLE prologue_selection (id INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO prologue_selection VALUES (1)")
        return profile

    def seed_appearance(self):
        profile = self.seed_wallet()
        editor = self.server.inventory.account_editor
        editor.appearance.specs = {
            220001: dict(Type="portraitframe", Name="frame_season_1"),
            220008: dict(
                Type="portraitframe",
                Name="frame_season_cn",
                SpriteName={"default": "frame_season_cn"},
                VersionFrom={"KakaoGlobal": "v9.99"},
            ),
            220099: dict(Type="portraitframe", Name="other", VersionFrom={"KakaoGlobal": "v9.99"}),
            230001: dict(Type="profilebadge", Name="badge_season_1"),
        }
        profile["User"].update(FrameId=220001, ItemIdCounter=21)
        profile["User"]["ItemMiscs"].append(dict(Id=21, ItemId=220001, Amount=1))
        with closing(sqlite3.connect(editor.database)) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        return editor, profile

    def test_account_portraits_use_owned_ids_and_the_actual_hero_form(self):
        editor, profile = self.seed_appearance()
        specs = editor.appearance.heroes
        specs[1]["SummonCategory"] = "Story"
        specs[4]["SummonCategory"] = "Unique"
        specs[5]["SummonCategory"] = "Normal"
        specs[295] = dict(
            Id=295,
            OriginId=295,
            Playable=True,
            SummonCategory="None",
            PortraitAssetName="dummy_beast",
        )
        user = profile["User"]
        user.update(
            RepresentativeCharacterId=41,
            Characters=[
                dict(Id=42, CharacterId=3, Weapon1=77),
                dict(Id=41, CharacterId=4),
                dict(Id=43, CharacterId=295),
                dict(Id=44, CharacterId=9999),
                dict(Id=45, CharacterId=5),
                dict(Id=45, CharacterId=4),
            ],
        )
        with closing(sqlite3.connect(editor.database)) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        path = "/api/game/account"
        initial = self.call(path)
        look = initial["appearance"]
        self.assertEqual(look["representative"], 41)
        self.assertEqual([(h["id"], h["spec"]) for h in look["portraits"]], [(41, 4), (42, 3)])
        with patch("guardian_tales.inventory_panel.account_appearance.PORTRAITS") as atlas:
            atlas.read.return_value = b"current form"
            self.assertEqual(self.call("/profile-face/3.png"), b"current form")
            self.assertEqual(atlas.read.call_args.kwargs["frame"], "swordsman")
        body = dict(version=initial["version"], name=initial["name"], tag=initial["tag"], add={})
        for invalid in (None, True, 0, "42", 3, 5, 43, 44, 45, 99):
            with self.subTest(invalid=invalid), self.assertRaises(HTTPError) as rejected:
                self.call(path, dict(body, appearance=dict(representative=invalid, frame=None)))
            self.assertEqual(rejected.exception.code, 400)
            rejected.exception.close()
        with editor.reader() as db:
            self.assertEqual(editor.profile(db), profile)
        same = self.call(path, dict(body, appearance=dict(representative=41)))
        self.assertEqual(same["version"], initial["version"])
        change = dict(body, appearance=dict(representative=42))
        saved = self.call(path, change)
        self.assertEqual(saved["appearance"]["representative"], 42)
        with self.assertRaises(HTTPError) as stale:
            self.call(path, change)
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        user.update(RepresentativeCharacterId=42, Cas=user["Cas"] + 1)
        with editor.reader() as db:
            self.assertEqual(editor.profile(db), profile)
        restored = self.call(
            path,
            dict(body, version=saved["version"], appearance=dict(representative=41, frame=None)),
        )
        self.assertEqual(restored["appearance"]["representative"], 41)
        self.assertIsNone(restored["appearance"]["frame"])

    def test_account_appearance_grants_designs_once_and_only_equips_frames(self):
        editor, original = self.seed_appearance()
        path = "/api/game/account"
        with patch.object(editor.appearance.catalog, "icon", return_value=b"frame"):
            initial = self.call(path)
            look = initial["appearance"]
            self.assertEqual(look["frame"], 220001)
            self.assertEqual([f["id"] for f in look["frames"]], [220001, 220008])
            self.assertTrue(look["frames"][1]["experimental"])
            body = dict(
                version=initial["version"], name=initial["name"], tag=initial["tag"], add={}
            )
            change = dict(body, appearance=dict(frame=220008, badges=[230001]))
            with StateLock(self.root), self.assertRaises(HTTPError) as locked:
                self.call(path, change)
            self.assertEqual(locked.exception.code, 423)
            locked.exception.close()
            saved = self.call(path, change)
            self.assertEqual(saved["appearance"]["frame"], 220008)
            self.assertTrue(saved["appearance"]["badges"][0]["owned"])
            with self.assertRaises(HTTPError) as stale:
                self.call(path, change)
            self.assertEqual(stale.exception.code, 409)
            stale.exception.close()
            with editor.reader() as db:
                user = editor.profile(db)["User"]
            self.assertEqual(user["Cas"], original["User"]["Cas"] + 1)
            self.assertNotIn("BadgeId", user)
            self.assertEqual(user["ItemIdCounter"], 23)
            self.assertCountEqual(
                [row["ItemId"] for row in user["ItemMiscs"][-2:]], [220008, 230001]
            )
            for frame in (None, 220001, 220008):
                saved = self.call(
                    path, dict(body, version=saved["version"], appearance=dict(frame=frame))
                )
                self.assertEqual(saved["appearance"]["frame"], frame)
            with editor.reader() as db:
                self.assertEqual(editor.profile(db)["User"]["ItemMiscs"], user["ItemMiscs"])

    def test_account_appearance_validates_type_and_art_before_saving_any_changes(self):
        editor, original = self.seed_appearance()
        path = "/api/game/account"
        with patch.object(editor.appearance.catalog, "icon", side_effect=FileNotFoundError):
            view = self.call(path)
            self.assertEqual([f["id"] for f in view["appearance"]["frames"]], [220001])
            for edits in (
                dict(frame=True),
                dict(frame=220008),
                dict(frame=220099),
                dict(frame=230001),
                dict(badges=[220001]),
                dict(badges=[230001, 230001]),
                dict(badges=[False]),
                dict(badge=230001),
                dict(frame=4, badges=[230001]),
            ):
                with self.subTest(edits=edits), self.assertRaises(HTTPError) as rejected:
                    self.call(
                        path,
                        dict(
                            version=view["version"],
                            name="Changed",
                            tag=view["tag"],
                            add={"gold": 1},
                            appearance=edits,
                        ),
                    )
                self.assertEqual(rejected.exception.code, 400)
                rejected.exception.close()
        with editor.reader() as db:
            self.assertEqual(editor.profile(db), original)

    def test_account_identity_and_separate_wallet_caps_apply_once(self):
        original = self.seed_wallet()
        path = "/api/game/account"
        view = self.call(path)
        self.assertTrue(view["ready"])
        body = dict(
            version=view["version"],
            name="Knight",
            tag="#0ab01",
            add=dict(gold=99_999_995, freeGems=99_999_992, paidGems=100_000_000, coffee=10),
        )
        with StateLock(self.root):
            self.assertFalse(self.call(path)["writable"])
            with self.assertRaises(HTTPError) as locked:
                self.call(path, body)
            self.assertEqual(locked.exception.code, 423)
        result = self.call(path, body)
        self.assertEqual(result["tag"], "0AB01")
        self.assertEqual(
            {w["key"]: w["balance"] for w in result["wallet"]},
            dict(gold=100_000_000, freeGems=100_000_000, paidGems=100_000_000, coffee=3000),
        )
        with self.assertRaises(HTTPError) as repeated:
            self.call(path, body)
        self.assertEqual(repeated.exception.code, 409)
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            saved = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
        user = original["User"]
        user.update(Name="Knight", HashTag="0AB01", Cas=user["Cas"] + 1)
        for index, amount in [(0, 100_000_000), (1, 100_000_000), (3, 3000)]:
            user["Assets"][index]["Amount"] = amount
        user["Assets"].append(
            dict(Id=70002, Amount=100_000_000, Spent=0, MaxAdj=0, NextCharge=None)
        )
        original["GuildMember"].update(Name="Knight", HashTag="0AB01", Cas=5)
        self.assertEqual(saved, original)
        no_op = self.call(
            path, dict(version=result["version"], name="Knight", tag="#0ab01", add={})
        )
        self.assertEqual(no_op, result)

    def test_account_sets_summoning_totals_across_stacks_and_allocates_missing_tickets(self):
        profile = self.seed_wallet()
        user = profile["User"]
        user["ItemIdCounter"] = 22
        user["ItemStackables"].extend(
            [
                dict(Id=22, ItemId=110007, Amount=8, Locked=True),
                dict(Id=21, ItemId=110007, Amount=5, Locked=False),
            ]
        )
        user["Assets"].append(dict(Id=70014, Amount=300, Spent=17))
        path = "/api/game/account"
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        view = self.call(path)
        self.assertEqual([r["balance"] for r in view["summoning"]], [300, 13, 0])
        self.assertEqual([r["limit"] for r in view["summoning"]], [100_000, 40, 100_000])
        body = dict(
            version=view["version"],
            name=view["name"],
            tag=view["tag"],
            add={},
            set=dict(mileage=0, summonControllers=6, selectableControllers=100_000),
        )
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(path, body)
        self.assertEqual(locked.exception.code, 423)
        result = self.call(path, body)
        self.assertEqual([r["balance"] for r in result["summoning"]], [0, 6, 100_000])
        with self.assertRaises(HTTPError) as stale:
            self.call(path, body)
        self.assertEqual(stale.exception.code, 409)
        body["version"] = result["version"]
        self.assertEqual(self.call(path, body), result)
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            saved = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])[
                "User"
            ]
        self.assertEqual(saved["Assets"][-1], dict(Id=70014, Amount=0, Spent=17))
        self.assertEqual(saved["ItemStackables"][:-2], user["ItemStackables"][:-2])
        self.assertEqual(
            saved["ItemStackables"][-2], dict(Id=22, ItemId=110007, Amount=6, Locked=True)
        )
        ticket = saved["ItemStackables"][-1]
        self.assertEqual((ticket["Id"], ticket["ItemId"], ticket["Amount"]), (23, 110015, 100_000))
        self.assertEqual(saved["ItemIdCounter"], 23)
        body["set"] = dict(mileage=100_000, summonControllers=40, selectableControllers=0)
        self.call(path, body)
        self.assertEqual([r["balance"] for r in self.call(path)["summoning"]], [100_000, 40, 0])
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            saved = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])[
                "User"
            ]
        self.assertEqual(
            saved["ItemStackables"],
            user["ItemStackables"][:-2] + [dict(Id=22, ItemId=110007, Amount=40, Locked=True)],
        )
        self.assertEqual(saved["ItemIdCounter"], 23)

    def test_account_rejects_invalid_edits_without_partial_writes(self):
        self.seed_wallet()
        path = "/api/game/account"
        view = self.call(path)
        body = dict(version=view["version"], name="Renamed", tag="00123", add={})
        for change in [
            dict(name="x"),
            dict(name="😀" * 6),
            dict(tag="1234"),
            dict(tag=" A001"),
            dict(tag="ßAAAA"),
            dict(add={"gold": 1, "coffee": 11}),
            dict(add={"freeGems": 99_999_993}),
            dict(add={"paidGems": 100_000_001}),
            dict(add={"gold": 99_999_996}),
            dict(add={"gold": -1}),
            dict(add={"coffee": True}),
            dict(add={"chargedCoffee": 1}),
            dict(set={"mileage": -1}),
            dict(set={"mileage": 100_001}),
            dict(set={"selectableControllers": 100_001}),
            dict(add={"gold": 1}, set={"summonControllers": 10, "selectableControllers": False}),
            dict(set={"summonControllers": 41}),
            dict(set={"selectableControllers": 4.5}),
            dict(set={"gold": 10}),
            dict(add={"mileage": 1}),
            dict(set=[]),
        ]:
            with self.subTest(change=change), self.assertRaises(HTTPError) as invalid:
                self.call(path, body | change)
            self.assertEqual(invalid.exception.code, 400)
        self.assertEqual(self.call(path), view)
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("DELETE FROM prologue_selection")
        with self.assertRaises(HTTPError) as early:
            self.call(path, body)
        self.assertEqual(early.exception.code, 400)
        self.assertFalse(self.call(path)["ready"])

    def test_account_material_edits_preserve_other_worlds_stones_progress_and_legacy_balances(self):
        profile = self.seed_wallet()
        user = profile["User"]
        user["Assets"].extend(
            [
                dict(Id=70004, Amount=1_500_000_000, Spent=25),
                dict(Id=71001, Amount=50, Spent=12),
            ]
        )
        user["ItemStackables"].extend(
            [
                dict(Id=21, ItemId=85001, Amount=30, Locked=True),
                dict(Id=22, ItemId=85001, Amount=80, Locked=False),
            ]
        )
        user["ItemIdCounter"] = 22
        profile["PurpleCoins"] = {"10001": "collected"}
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        path = "/api/game/account"
        view = self.call(path)
        materials = {i["id"]: i for i in view["materials"]}
        self.assertEqual(materials[71002]["choice"], "World 2")
        self.assertEqual(materials[85001]["choice"], "Archer")
        self.assertEqual(materials[70004]["balance"], 1_500_000_000)
        self.assertEqual(materials[85001]["balance"], 110)
        for ident in (70004, 70028):
            self.assertEqual(materials[ident]["limit"], 1_000_000_000)
        self.assertEqual(materials[70034]["limit"], 800)
        self.assertNotIn(70014, materials)
        body = dict(version=view["version"], name=view["name"], tag=view["tag"], add={})
        totals = {
            "material-71002": 100_000,
            "material-85001": 50,
            "material-85002": 33,
            "material-70034": 45,
            "material-76005": 24,
            "material-77004": 14,
        }
        for invalid in (
            {"material-70034": 801},
            {"material-70004": 1_000_000_001},
            {"material-70028": 1_000_000_001},
            {"material-85002": 100_001},
            {"material-70004": -1},
            {"material-70034": True},
            {"material-70014": 1},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(HTTPError) as rejected:
                self.call(path, body | {"set": totals | invalid})
            self.assertEqual(rejected.exception.code, 400)
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(path, body | {"set": totals})
        self.assertEqual(locked.exception.code, 423)
        self.assertEqual(self.call(path), view)
        result = self.call(path, body | {"set": totals})
        with self.assertRaises(HTTPError) as stale:
            self.call(path, body | {"set": totals})
        self.assertEqual(stale.exception.code, 409)
        balances = {i["key"]: i["balance"] for i in self.call(path)["materials"]}
        self.assertEqual({key: balances[key] for key in totals}, totals)
        self.assertEqual(balances["material-70004"], 1_500_000_000)
        self.assertEqual(balances["material-71001"], 50)
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            saved = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
        self.assertEqual(saved["PurpleCoins"], profile["PurpleCoins"])
        self.assertEqual(saved["User"]["Assets"][: len(user["Assets"])], user["Assets"])
        self.assertEqual(saved["User"]["ItemStackables"][-2]["Id"], 22)
        self.assertEqual(saved["User"]["ItemStackables"][-1]["Id"], 23)
        totals = {
            "material-85001": 0,
            "material-70004": 1_000_000_000,
            "material-70028": 1_000_000_000,
        }
        self.call(path, body | {"version": result["version"], "set": totals})
        balances = {i["key"]: i["balance"] for i in self.call(path)["materials"]}
        self.assertEqual({key: balances[key] for key in totals}, totals)

    def test_account_edits_personal_and_shared_evolution_stones_independently(self):
        profile = self.seed_wallet()
        legacy = dict(Id=22, ItemId=80002, Amount=17, Locked=False)
        profile["User"]["ItemStackables"].append(legacy)
        profile["User"]["ItemIdCounter"] = legacy["Id"]
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        path = "/api/game/account"
        view = self.call(path)
        stones = {
            row["id"]: row for row in view["materials"] if row["group"] == "Hero Evolution Stones"
        }
        self.assertEqual(set(stones), {80001, 81000})
        self.assertEqual(stones[80001]["choice"], "Archer")
        self.assertFalse(stones[80001]["catalogOnly"])
        self.assertEqual(stones[81000]["choice"], "Rare Evolution Stone")
        self.assertEqual(stones[81000]["limit"], 100_000)
        request = dict(name=view["name"], tag=view["tag"], version=view["version"], add={})
        totals = {"material-80001": 100_000, "material-81000": 35, "material-85001": 9}
        for edit in ({"material-80001": 100_001}, {"material-80002": 25}):
            with self.subTest(edit=edit), self.assertRaises(HTTPError) as invalid:
                self.call(path, request | {"set": totals | edit})
            self.assertEqual(invalid.exception.code, 400)
        saved = self.call(path, request | {"set": totals})
        self.call(path, request | {"version": saved["version"], "set": {"material-80001": 0}})
        balances = {row["key"]: row["balance"] for row in self.call(path)["materials"]}
        self.assertEqual({key: balances[key] for key in totals}, totals | {"material-80001": 0})
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            user = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])["User"]
        self.assertEqual(
            [row for row in user["ItemStackables"] if row["ItemId"] == 80002], [legacy]
        )

    def test_account_keeps_legacy_balances_and_checks_guild_owner(self):
        profile = self.seed_wallet()
        (self.root / "stamina_purchase_catalog.json").unlink()
        profile["User"]["Assets"][0]["Amount"] = 100_000_001
        profile["GuildMember"]["UserId"] = 2
        path = "/api/game/account"
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        state = self.call(path)
        body = dict(version=state["version"], name=state["name"], tag=state["tag"], add={})
        for change in (dict(tag="0A123", add={"freeGems": 1}), dict(add={"coffee": 1})):
            with self.assertRaises(HTTPError) as invalid:
                self.call(path, body | change)
            self.assertEqual(invalid.exception.code, 400)
            self.assertEqual(self.call(path), state)
        updated = self.call(path, body | {"add": {"freeGems": 1}})
        balances = {item["key"]: item for item in updated["wallet"]}
        self.assertEqual(balances["gold"]["balance"], 100_000_001)
        self.assertEqual(balances["freeGems"]["balance"], 9)
        self.assertIsNone(balances["coffee"]["limit"])

    def seed_mastery(self, balance=500):
        return seed_mastery(self.root, balance)

    def test_collection_bonuses_are_independent_reversible_and_offline(self):
        path = "/api/game/mastery/collections"
        self.seed_mastery()
        db = self.enterContext(closing(sqlite3.connect(self.root / "server.sqlite3")))

        def profile():
            return json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])

        before = profile()
        before["User"]["Options"].update(
            HeroCollection=[dict(OptionId=36, Level=720, OptionSource=0, Locked=False)],
            ItemCollection=[dict(OptionId=20, Level=99), dict(OptionId=36, Level=1047)],
        )
        with db:
            db.execute("UPDATE local_account SET profile=?", (json.dumps(before),))
        initial = self.call(path)
        mastery = self.call("/api/game/mastery")
        zero = dict(ATK=0, DEF=0, HP=0)
        body = dict(
            version=initial["version"],
            extras=dict(
                HeroCollection=dict(ATK=15, DEF=9, HP=24),
                ItemCollection=dict(ATK=133, DEF=98, HP=119),
            ),
        )
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(path, body)
        self.assertEqual(locked.exception.code, 423)
        for value in (True, 1.5, -1, 1001, "10", None):
            invalid = dict(body["extras"], ItemCollection=dict(zero, HP=value))
            with self.subTest(value=value), self.assertRaises(HTTPError) as error:
                self.call(path, dict(body, extras=invalid))
            self.assertEqual(error.exception.code, 400)
        self.assertEqual(profile(), before)
        first = self.call(path, body)
        self.assertEqual(first["groups"], self.call(path)["groups"])
        options = profile()["User"]["Options"]
        self.assertEqual(options["HeroCollection"][0]["Level"], 735)
        self.assertEqual(
            {r["OptionId"]: r["Level"] for r in options["ItemCollection"]},
            {20: 99, 36: 1180, 37: 98, 38: 119},
        )
        with self.assertRaises(HTTPError) as conflict:
            self.call(path, body)
        self.assertEqual(conflict.exception.code, 409)
        body.update(version=first["version"])
        body["extras"]["HeroCollection"] = zero
        second = self.call(path, body)
        self.assertEqual(profile()["User"]["Options"]["ItemCollection"], options["ItemCollection"])
        self.assertEqual(
            profile()["User"]["Options"]["HeroCollection"],
            before["User"]["Options"]["HeroCollection"],
        )
        body.update(version=second["version"])
        body["extras"]["ItemCollection"] = zero
        self.assertEqual(self.call(path, body)["groups"], initial["groups"])
        self.call(path, dict(body, version=initial["version"]))
        before["User"]["Cas"] += 3
        self.assertEqual(profile(), before)
        self.assertEqual(self.call("/api/game/mastery"), mastery)

    def test_mastery_card_uses_catalog_option_rank_and_next_level_cost(self):
        self.seed_mastery()
        state = self.call("/api/game/mastery")
        skill = next(skill for skill in state["skills"] if skill["id"] == "101")
        self.assertEqual((skill["className"], skill["name"]), ("Warrior", "ATK"))
        self.assertEqual(skill["bonuses"], {"0": 0, "1": 0.1, "11": 2.1})
        self.assertEqual(state["levelCosts"][11], 13)

    def test_mastery_full_reset_capped_refund_and_rebuild_from_zero(self):
        path = "/api/game/mastery"
        before, maximum = self.seed_mastery()
        state = self.call(path)
        self.assertEqual(
            (state["maxInvestment"], state["refundCeiling"], state["maxLevel"]), (720, 733, 12)
        )
        reset = dict(version=state["version"], levels=dict.fromkeys(maximum, 0))
        with StateLock(self.root):
            self.assertEqual(self.call(path + "/preview", reset)["excess"], 487)
            with self.assertRaises(HTTPError) as locked:
                self.call(path, reset)
            self.assertEqual(locked.exception.code, 423)
        self.assertEqual(self.call(path), state)
        result = self.call(path, reset)
        self.assertEqual((result["balance"], result["delta"], result["excess"]), (733, -720, 487))
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            saved = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
        expected = before["User"]
        expected["Cas"] += 1
        expected["GuardianMasteryLevel"] = 0
        expected["Options"]["GuardianMastery"]["GuardianMasterySkill"] = {}
        expected["Assets"][0].update(Amount=733, Spent=-1)
        self.assertEqual(saved, before)
        with self.assertRaises(HTTPError) as stale:
            self.call(path, reset)
        self.assertEqual(stale.exception.code, 409)
        self.assertEqual(
            self.call(path, dict(version=result["version"], levels=maximum))["balance"], 13
        )

    def test_mastery_validates_final_distribution_and_settles_only_net_cost(self):
        path = "/api/game/mastery"
        _, maximum = self.seed_mastery(balance=1000)
        initial = self.call(path)

        def body(levels):
            return dict(version=initial["version"], levels=levels)

        for target in (
            dict(maximum, extra=0),
            {},
            dict(maximum, **{"101": True}),
            dict(maximum, **{"101": 13}),
            dict(dict.fromkeys(maximum, 0), **{"101": 11}),
        ):
            with self.subTest(target=target), self.assertRaises(HTTPError) as invalid:
                self.call(path, body(target))
            self.assertEqual(invalid.exception.code, 400)
        self.assertEqual(self.call(path), initial)
        self.assertFalse(self.call(path, body(maximum))["changed"])
        lowered = dict(maximum, **{"101": 11})
        result = self.call(path, body(lowered))
        self.assertEqual((result["balance"], result["excess"]), (1000, 13))
        swap = dict(maximum, **{"102": 11})
        move = self.call(path, dict(version=result["version"], levels=swap))
        self.assertEqual((move["balance"], move["delta"], move["excess"]), (1000, 0, 0))
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            profile = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
            profile["User"]["Assets"][0]["Amount"] = 0
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        state = self.call(path)
        with self.assertRaises(HTTPError) as insufficient:
            self.call(path, dict(version=state["version"], levels=maximum))
        self.assertEqual(insufficient.exception.code, 400)
        self.assertEqual(self.call(path), state)

    def test_consumable_filter_limits_lock_and_stale_edits(self):
        path = "/api/game/consumables"
        (stack,) = self.call(path)["rows"]
        self.assertEqual(stack["id"], 13)
        edit = dict(id=stack["id"], version=stack["version"], amount=9)
        with StateLock(self.root):
            self.assertFalse(self.call("/api/game/status")["writable"])
            with self.assertRaises(HTTPError) as locked:
                self.call(path, edit)
            self.assertEqual(locked.exception.code, 423)
        for body, origin, status in (
            (edit, "http://example.invalid", 403),
            (dict(edit, amount=11), self.origin, 400),
        ):
            with self.assertRaises(HTTPError) as refused:
                self.call(path, body, Origin=origin)
            self.assertEqual(refused.exception.code, status)
        self.assertEqual(self.call(path)["rows"][0]["amount"], 5)
        self.assertEqual(self.call(path, edit)["amount"], 9)
        with self.assertRaises(HTTPError) as stale:
            self.call(path, dict(edit, amount=8))
        self.assertEqual(stale.exception.code, 409)
        self.assertEqual(self.call(path)["rows"][0]["amount"], 9)

    def test_enhance_edits_only_the_selected_owned_hammer_stack(self):
        path = "/api/game/equipment/hammers"
        equipment = self.call("/api/game/equipment")
        hammers = equipment["hammers"]
        self.assertEqual([h["id"] for h in hammers], [16, 17, 18, 20])
        self.assertEqual([h["rarityName"] for h in hammers], ["Rare", "Legend", "Epic", "Epic"])
        self.assertEqual((hammers[0]["name"], hammers[0]["level"]), ("Strengthening Hammer", 20))
        self.assertEqual(hammers[2]["name"], "Epic Limit Breaking Hammer")
        (ticket,) = self.call("/api/game/consumables")["rows"]
        edit = dict(id=18, version=hammers[2]["version"], amount=6)
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(path, edit)
        self.assertEqual(locked.exception.code, 423)
        for endpoint, request in (
            (path, dict(edit, amount=7)),
            (path, dict(edit, amount=0)),
            (path, dict(edit, amount=True)),
            (path, dict(id=ticket["id"], version=ticket["version"], amount=2)),
            ("/api/game/consumables", edit),
        ):
            with self.subTest(request=request), self.assertRaises(HTTPError) as invalid:
                self.call(endpoint, request)
            self.assertEqual(invalid.exception.code, 400)
        saved = self.call(path, edit)
        with self.assertRaises(HTTPError) as stale:
            self.call(path, dict(edit, amount=3))
        self.assertEqual(stale.exception.code, 409)
        after = self.call("/api/game/equipment")
        self.assertEqual(after["revision"], equipment["revision"] + 1)
        self.assertEqual(after["rows"], equipment["rows"])
        self.assertEqual(after["hammers"], [*hammers[:2], dict(hammers[2], **saved), hammers[3]])
        self.assertTrue(after["hammers"][2]["locked"])
        self.assertEqual(self.call("/api/game/consumables")["rows"], [ticket])

    def test_equipment_and_relic_respect_catalog_and_preserve_other_slots(self):
        path = "/api/game/equipment"
        state = self.call(path)
        item = state["rows"][0]
        body = dict(
            id=item["id"], version=item["version"], revision=state["revision"], options={"7": 4}
        )
        with self.assertRaises(HTTPError) as invalid:
            self.call(path, body)
        self.assertEqual(invalid.exception.code, 400)
        self.call(path, dict(body, options={"7": 3}, lockedValues={"7": 3}))
        (row,) = self.call(path)["rows"][0]["options"]
        self.assertEqual((row["Level"], row["Locked"]), (3, True))
        path = "/api/game/relics"
        state = self.call(path)
        (relic,) = state["copies"]
        change = dict(group="main", slot=0, option=7, level=3)
        body = dict(
            id=relic["id"], revision=state["revision"], version=relic["version"], changes=[change]
        )
        with self.assertRaises(HTTPError) as invalid:
            self.call(path, dict(body, changes=[dict(change, level=4)]))
        self.assertEqual(invalid.exception.code, 400)
        self.call(path, body)
        (relic,) = self.call(path)["copies"]
        self.assertEqual((relic["main"][0]["Level"], relic["bonus"][0]["Level"]), (3, 1))

    def weapon_edit(self, **changes):
        state = self.call("/api/game/equipment")
        item = state["rows"][1]
        return dict(id=item["id"], version=item["version"], revision=state["revision"], **changes)

    def test_accessory_limit_breaks_are_increase_only_without_engraving(self):
        path = "/api/game/equipment"
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            original = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
        for before, target in [(0, 1), (1, 3)]:
            state = self.call(path)
            ring = state["rows"][0]
            self.assertEqual(ring["breaks"], before)
            self.assertEqual(ring["progression"], dict(maxBreaks=3, engraving=None))
            body = dict(id=ring["id"], revision=state["revision"], version=ring["version"])
            for invalid in (
                dict(breaks=0),
                dict(breaks=4),
                dict(breaks=3, engraving=dict(count=1, level=9)),
            ):
                with self.assertRaises(HTTPError) as error:
                    self.call(path, dict(body, progression=invalid))
                self.assertEqual(error.exception.code, 400)
            self.call(path, dict(body, progression=dict(breaks=target)))
        state = self.call(path)
        ring = state["rows"][0]
        self.assertEqual(ring["breaks"], 3)
        self.assertIsNone(ring["progression"])
        with self.assertRaises(HTTPError) as capped:
            self.call(
                path,
                dict(
                    id=ring["id"],
                    revision=state["revision"],
                    version=ring["version"],
                    progression=dict(breaks=4),
                ),
            )
        self.assertEqual(capped.exception.code, 400)
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            saved = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
        original["User"]["ItemWeapons"][0]["LimitBreaks"] = 3
        original["User"]["Cas"] += 2
        self.assertEqual(saved, original)

    def test_free_max_level_matches_saved_cap_rarity_breaks_and_first_engraving(self):
        path = "/api/game/equipment"
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            original = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
            user = original["User"]
            user["Unlocked"] = {"MaxLevel": {"Weapon": 99}}
            ring, sword = user["ItemWeapons"]
            ring["LimitBreaks"] = 3
            myth = dict(sword, Id=99, ItemId=50)
            shield = dict(ring, Id=100, ItemId=10, LimitBreaks=1, Options=None)
            user["ItemWeapons"].extend([myth, shield])
            db.execute("UPDATE local_account SET profile=?", (json.dumps(original),))

        for item, upgrades, level in [
            (ring, {}, 109),
            (shield, {}, 103),
            (shield, dict(breaks=3), 109),
            (sword, dict(breaks=3, engraving=dict(count=1, level=9)), 124),
            (myth, dict(breaks=3), 129),
            (myth, dict(engraving=dict(count=1, level=9)), 144),
            (myth, dict(engraving=dict(count=2, level=15)), None),
        ]:
            state = self.call(path)
            row = next(r for r in state["rows"] if r["id"] == item["Id"])
            changes = dict(upgrades)
            if item is shield:
                self.assertIsNone(row["progression"]["engraving"])
            if level:
                targets = row["progression"]["levels"]
                offered = (
                    targets["engraved"]
                    if "engraving" in upgrades
                    else targets["byBreaks"][str(upgrades.get("breaks", row["breaks"]))]
                )
                self.assertEqual(offered, level)
                changes["maxLevel"] = level
                item["Experience"] = (level - 1) * 50
            if "breaks" in upgrades:
                item["LimitBreaks"] = upgrades["breaks"]
            if "engraving" in upgrades:
                item.update(
                    EngraveCeiling=upgrades["engraving"]["count"],
                    EngraveOptions=[dict(OptionId=8, Level=upgrades["engraving"]["level"])],
                )
            body = dict(
                id=row["id"],
                revision=state["revision"],
                version=row["version"],
                progression=changes,
            )
            self.call(path, body)
            user["Cas"] += 1
            saved = next(r for r in self.call(path)["rows"] if r["id"] == item["Id"])
            self.assertEqual(saved["level"], level or 144)
            if item is shield and level == 109:
                self.assertIsNone(saved["progression"])
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            self.assertEqual(
                json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0]), original
            )

    def test_max_level_rejects_stale_story_cap_and_overcap_edits_atomically(self):
        path = "/api/game/equipment"
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            profile = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
            profile["User"]["Unlocked"] = {"MaxLevel": {"Weapon": 49}}
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        edit = self.weapon_edit(progression=dict(maxLevel=53), options={"7": 2})
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(path, edit)
        self.assertEqual(locked.exception.code, 423)
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            profile["User"]["Unlocked"]["MaxLevel"]["Weapon"] = 50
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        for level in (True, 53, 150, 100000):
            with self.subTest(level=level), self.assertRaises(HTTPError) as invalid:
                self.call(path, dict(edit, progression=dict(maxLevel=level)))
            self.assertEqual(invalid.exception.code, 400)
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            self.assertEqual(
                json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0]), profile
            )
        self.call(path, dict(edit, progression=dict(maxLevel=54)))
        with self.assertRaises(HTTPError) as capped:
            self.call(path, self.weapon_edit(progression=dict(maxLevel=54)))
        self.assertEqual(capped.exception.code, 400)

    def test_upgrades_and_options_apply_together_with_native_tiers(self):
        path = "/api/game/equipment"
        state = self.call(path)
        stack = self.call("/api/game/consumables")["rows"][0]
        body = self.weapon_edit(
            progression=dict(breaks=3, engraving=dict(count=1, level=9)), options={"7": 2}
        )
        with StateLock(self.root), self.assertRaises(HTTPError) as locked:
            self.call(path, body)
        self.assertEqual(locked.exception.code, 423)
        self.assertEqual(self.call(path, body)["revision"], state["revision"] + 1)
        with self.assertRaises(HTTPError) as stale:
            self.call(path, body)
        self.assertEqual(stale.exception.code, 409)
        item = self.call(path)["rows"][1]
        engraving = item["progression"]["engraving"]
        self.assertEqual(
            (item["breaks"], item["options"][0]["Level"], engraving["count"], engraving["level"]),
            (3, 2, 1, 9),
        )
        self.assertEqual(engraving["tiers"], {"2": [9, 15], "3": [15]})
        self.call(path, self.weapon_edit(progression=dict(engraving=dict(count=3, level=15))))
        self.assertEqual(self.call(path)["rows"][1]["progression"]["engraving"]["tiers"], {})
        self.assertEqual(self.call("/api/game/consumables")["rows"][0], stack)

    def test_invalid_upgrades_roll_back_entire_edit(self):
        path = "/api/game/equipment"
        original = self.call(path)
        for upgrade in (
            dict(breaks=0),
            dict(breaks=4),
            dict(breaks=True),
            dict(engraving=dict(count=1, level=9)),
            dict(breaks=3, engraving=dict(count=1, level=10)),
            dict(breaks=3, engraving=dict(count=3, level=9)),
            dict(breaks=3, engraving=dict(count=4, level=15)),
        ):
            with self.subTest(upgrade=upgrade), self.assertRaises(HTTPError) as invalid:
                self.call(path, self.weapon_edit(progression=upgrade, options={"7": 2}))
            self.assertEqual(invalid.exception.code, 400)
        self.assertEqual(self.call(path), original)
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            profile = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
            profile["User"]["ItemWeapons"][1]["Experience"] = 99
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        with self.assertRaises(HTTPError) as invalid:
            self.call(
                path, self.weapon_edit(progression=dict(breaks=3, engraving=dict(count=1, level=9)))
            )
        self.assertEqual(invalid.exception.code, 400)
        self.call(path, self.weapon_edit(progression=dict(breaks=3)))
        self.assertFalse(self.call(path)["rows"][1]["progression"]["engraving"]["enoughExperience"])

    def test_imported_engraving_retains_native_fields_and_stops_at_best_roll(self):
        path = "/api/game/equipment"
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db, db:
            profile = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
            item = profile["User"]["ItemWeapons"][1]
            item.update(
                LimitBreaks=3,
                EngraveCeiling=1,
                EngraveOptions=[dict(OptionId=8, Level=3, OptionSource=0, Locked=False)],
            )
            db.execute("UPDATE local_account SET profile=?", (json.dumps(profile),))
        self.call(path, self.weapon_edit(progression=dict(engraving=dict(count=2, level=15))))
        self.assertEqual(self.call(path)["rows"][1]["ribbons"], ["engraved-max"])
        preview = self.call("/api/inventory")["rows"]
        self.assertEqual(
            next(row["ribbons"] for row in preview if row["id"] == 15), ["engraved-max"]
        )
        with closing(sqlite3.connect(self.root / "server.sqlite3")) as db:
            saved = json.loads(db.execute("SELECT profile FROM local_account").fetchone()[0])
        self.assertEqual(
            saved["User"]["ItemWeapons"][1]["EngraveOptions"],
            [dict(OptionId=8, Level=15, OptionSource=0, Locked=False)],
        )
        with self.assertRaises(HTTPError) as invalid:
            self.call(path, self.weapon_edit(progression=dict(engraving=dict(count=3, level=15))))
        self.assertEqual(invalid.exception.code, 400)


class EquipmentRibbonTests(unittest.TestCase):
    def test_book_requires_all_tracked_rarities_and_their_linked_sets(self):
        base = dict(Type="weapon", WeaponType="bow", OriginRarity=2)
        specs = {
            12: dict(base, Rarity=2, EvolveTo={"Default": 13}),
            13: dict(base, Rarity=3, SortingNumber=-1, EvolveTo={"Default": 14}),
            14: dict(base, Rarity=4),
        }
        definitions = {
            "ItemMastery": {"Bow": []},
            "Collection": [
                dict(Id=11, ItemId=[13]),
                dict(Id=12, ItemId=[14]),
                dict(Id=13, ItemId=[12], VersionFrom={"KakaoGlobal": "v9.99"}),
            ],
        }
        saved = {"ItemCollections": {"12": 0, "14": 2}, "CustomCollections": [11]}
        self.assertEqual(completed_weapon_books(specs, definitions, saved), set())
        saved["CustomCollections"].append(12)
        self.assertEqual(completed_weapon_books(specs, definitions, saved), {12, 13, 14})
        saved["ItemCollections"]["14"] = -1
        self.assertEqual(completed_weapon_books(specs, definitions, saved), set())

    def test_exclusive_marks_reflect_engraving_option_and_collaboration(self):
        spec = dict(
            Id=15,
            ExclusiveCharacterId=8,
            Rarity=4,
            EngraveRandomOptions=[dict(OptionId=2, Level=6), dict(OptionId=2, Level=3)],
        )
        saved = dict(EngraveCeiling=0, EngraveOptions=[])
        self.assertEqual(equipment_ribbons(saved, spec, {15}), ["book-complete", "exclusive"])
        self.assertEqual(equipment_ribbons(saved, dict(spec, ExclusiveCharacterId=0), set()), [])
        collab = dict(spec, CollaborationId=1, Rarity=5)
        self.assertEqual(equipment_ribbons(saved, collab, set()), ["exclusive-collab"])
        saved.update(EngraveCeiling=1, EngraveOptions=[dict(OptionId=2, Level=3)])
        self.assertEqual(equipment_ribbons(saved, spec, set()), ["engraved"])
        self.assertEqual(equipment_ribbons(saved, collab, set()), ["engraved-collab"])
        saved["EngraveOptions"][0]["Level"] = 6
        self.assertEqual(equipment_ribbons(saved, spec, set()), ["engraved-max"])
        self.assertEqual(equipment_ribbons(saved, collab, set()), ["engraved-max"])
        # Match the first template tier even on a nonstandard custom weapon.
        spec["EngraveRandomOptions"].append(dict(OptionId=2, Level=9))
        self.assertEqual(equipment_ribbons(saved, spec, set()), ["engraved-max"])
