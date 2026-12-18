# SPDX-License-Identifier: Apache-2.0
"""Isolated Colony encounters built from existing boss definitions."""

import json

from guardian_tales.content.native_rows import binary_rows
from guardian_tales.modes.guild.raid_custom import append_binary_monsters

from .orbital_armor import COLONY_ARMOR, TABLES

FIRST_COLONY_FLOOR = 1001
# Local Orbital ID -> display name, original monster ID and expected catalog name.
BOSSES = {
    195: ("Garam", 101851, "boss_nine_tailed_fox_guild_jp"),
    196: ("Sandmonster", 103472, "boss_sandmonster_guild_conquest_jp"),
    197: ("Ancient Demon", 101029, "rinshop_boss_demon"),
    198: ("Invader Commander (Colony)", 100088, "boss_invader"),
    199: ("Salamandra", 102625, "exp_salamandra_fire_fury"),
    200: ("Mad Panda Trio (Fury)", 103479, "boss_mech_guild_fury_conquest_jp"),
    201: ("Cyborg Erina", 103467, "erina_guild_conquest_jp"),
    202: ("Desert Bull Worm", 100675, "boss_nightmare_graboid"),
    203: ("Viper Clan Leader (Raid)", 101841, "boss_sapa_guild_jp"),
    204: ("Minotaur (Fury)", 103476, "boss_minotaurs_guild_fury_conquest_jp"),
    205: ("Evil Fairy", 100560, "bad_fairy_tower"),
    206: ("Admiral Marina", 103482, "boss_admiral_guild_conquest_jp"),
    207: ("Boss Portrait", 103480, "boss_portrait_guild_conquest_jp"),
    208: ("Harvester (Conquest)", 103473, "boss_harvester_guild_conquest_jp"),
    209: ("Red Hood", 103484, "conquest_boss_redhood_jp"),
    210: ("Dark Magician", 104089, "et_boss_darkmagician"),
    211: ("Empire Knight", 101399, "coop_boss_robot_knight.none"),
    212: ("Invader Director", 101991, "boss_invader_director_a_jp"),
    213: ("Valencia", 102350, "ds_boss_captain"),
    214: ("Hyunckel", 103691, "coop_boss_dai_hyunckel_jp"),
    215: ("Viper Clan Executive (F)", 100114, "sapa_executive_female_3"),
    216: ("Viper Clan Executive (M)", 100111, "sapa_executive_male_2"),
    217: ("Super Invader", 851307, "guild_war_defense_super_invader_tutorial"),
    218: ("Jerry Little Volt", 103012, "qs_boss_test"),
    219: ("Bunny Girl Android", 101063, "future2_android_bunny_battle"),
    220: ("Frost Queen", 103515, "boss_exp_frostqueen"),
    221: ("District Chief Herod", 104147, "boss_exp_inquisitor_weak"),
    222: ("Rampaging Goliath", 103295, "boss_exp_ungoliant"),
    223: ("Carmen", 110820, "boss_carmen_cafe"),
    224: ("Hellmaster Fibrizo", 101913, "boss_phibrizzo_2"),
    225: ("Superior Weapon", 103692, "coop_boss_dai_chouma_jp"),
    226: ("Fake Knight (2H)", 104483, "boss_fakeknight_twohand_m"),
    227: ("Banshee Flamel", 100084, "boss_banshee"),
    228: ("Madmaxx", 100082, "boss_madmaxx"),
    229: ("Cultist Priest", 100273, "boss_madmaxx_tank"),
    230: ("White Tiger", 104095, "et_whitetiger"),
    231: ("Kaden AI", 105019, "nightmare_qc_boss_boss_kaden_ai_rift_challenge"),
    232: ("Ice Lady", 100039, "beanpole_icelady"),
    233: ("Nari", 100737, "monster_eight_tail_liveevent"),
    234: ("Warlord Mercenary Orca", 900022, "rc_1_boss_mercenary"),
    235: ("Guardian Wolf", 100930, "guardian_wolf"),
    236: ("Fake Guardian (Bow)", 101586, "boss_fakeguardian_bow_m"),
}

# Native armor equivalents with 0.5% growth and the same base defense as each source.
ARMOR = {
    9090214: COLONY_ARMOR,
    9090294: 9094614,
}


def armor_stats(item):
    return {
        k: v
        for k, v in item.items()
        if k not in ("Id", "Name", "NameWithoutRarity", "StatGrowthRate")
    }


def available(tables, models=None):
    if not set(TABLES) <= tables.keys():
        return {}
    if models is None:
        models = {row["Id"]: row for row in json.loads(tables["monsters"][1])}
    taken = {row["MonsterId"] for row in json.loads(tables["infinitytowermonsters"][1])}
    equipment = {row["Id"]: row for row in json.loads(tables["items"][1])}
    compatible = {
        old
        for old, new in ARMOR.items()
        if old in equipment
        and new in equipment
        and equipment[old].get("LevelScale")
        and equipment[old].get("StatGrowthRate") == 1.02
        and equipment[new].get("StatGrowthRate") == 1.005
        and armor_stats(equipment[old]) == armor_stats(equipment[new])
    }
    candidates = {
        enemy: (name, source)
        for enemy, (name, source, expected) in BOSSES.items()
        if enemy not in taken
        and 799000 + enemy not in models
        and models.get(source, {}).get("Name") == expected
        and models[source].get("DefaultWeapon2") in compatible
    }
    if not candidates:
        return {}
    binary = {
        i: raw
        for i, _, raw in binary_rows(tables["monsters-bin"][1], require_id=False, max_count=100000)
    }
    return {
        enemy: {
            "id": enemy,
            "name": name,
            "source": source,
            "element": models[source].get("ElementalType"),
            "experimental": True,
            "boss": True,
            "elites": [],
        }
        for enemy, (name, source) in candidates.items()
        if source in binary
        and json.loads(binary[source]) == models[source]
        and 799000 + enemy not in binary
    }


def add_variants(tables, updates, selected):
    """Compose with the optional legacy armor overlay and leave all source rows intact."""
    if not selected:
        return
    monsters = json.loads(updates.get("monsters", tables["monsters"][1]))
    roster = json.loads(updates.get("infinitytowermonsters", tables["infinitytowermonsters"][1]))
    models = {row["Id"]: row for row in monsters}
    variants = []
    for enemy in sorted(selected):
        model = models[BOSSES[enemy][1]]
        ident = 799000 + enemy
        variants.append(
            dict(
                model,
                Id=ident,
                Name=model["Name"] + "_orbital",
                VisualName=model.get("VisualName") or model["Name"],
                DefaultWeapon2=ARMOR[model["DefaultWeapon2"]],
            )
        )
        roster.append(
            dict(
                MonsterId=enemy,
                SpecId=ident,
                Class="boss",
                CoopClass="melee",
                AvailableEliteOption=[],
            )
        )
    for key, rows in (("monsters", monsters + variants), ("infinitytowermonsters", roster)):
        updates[key] = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    updates["monsters-bin"] = append_binary_monsters(
        updates.get("monsters-bin", tables["monsters-bin"][1]), variants
    )
