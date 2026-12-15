# SPDX-License-Identifier: Apache-2.0
"""Discover additional floor 40 encounters from the installed combat tables."""

import json
import re
from functools import lru_cache

from guardian_tales.content.native_rows import binary_rows
from guardian_tales.content.reference import ReferenceData
from guardian_tales.panel_common.labels import english_labels

ELEMENTS = {
    "None": "basic",
    "Darkness": "dark",
    "Fire": "fire",
    "Ice": "water",
    "Earth": "earth",
    "Light": "light",
    "Nebula": "space",
}

# These named encounters do not consistently use a boss class or death effect.
ENCOUNTERS = frozenset("""
beanpole_icelady maiden blue_rose_captain golem_livingarmor_master_blade china_master
ms_extremist_leader steampunk_giant monster_whitetiger tower_battleball_leader tower_kendo_leader
future2_android_bunny_battle future2_beta_weapon future2_beta_weapon_weak
nightmare_future2_beta_weapon_weak future2_beta_weapon_weak_nerf future2_beta_weapon_nerf
coop_archaic_golem qc_innuit_battle qc_fallen_queen_battle qc_teatan_hero_battle
qc_desert_slave_battle qc_succubus_queen et_whitetiger sr_sapa_archer
nightmare_demonshire_goat_werebeast dv_sub_cyborg nightmare_qc_sub_windman tower_hero_kamael
tower_hero_kamael_easy shortstory_mm_surfer_sohee_event shortstory_mm_swindler_event
""".split())

# These records are spawned by another monster, or are pieces of a larger actor.
PART = re.compile(
    r"dragon_arm_|volcano_mana_(hand|core)|worm_(body|tail)|tentacle|_funnel_|"
    r"_frostcrystal|_giantpowderball|spawnmonster|_boss_spawn\d|_poisonegg|arachneegg|_drone|_minimech|_only_laser|"
    r"oni_p2_(sword|lightning)|_wallarea|_panel_|_summon_|_rocket_|_gimmick"
)
ASSET = re.compile(r"/?(?:[\w-]+/)*[\w-]+(?:[:#][\w.-]+){0,2}", re.ASCII)


def sprite(row):
    value = row.get("SpineAssetName")
    return (value.get("default") or "") if isinstance(value, dict) else ""


def category(key, style, asset):
    key, style = key.lower(), style.lower()
    if key.startswith("tower_hero_"):
        return "Hero Towers"
    if key.startswith(("shortstory_", "short_story_", "sr_", "dai_rift_", "slime_rift_")):
        return "Short Stories"
    if key.startswith(("fr_", "dq_", "boss_kanzel", "boss_mazenda", "coop_boss_dai")):
        return "Collabs"
    if "/short_story" in asset:
        return "Short Stories"
    if "highschool" in key or "highschool" in asset:
        return "Side Stories"
    if "mirror" in key or style.startswith("mirror_"):
        return "Mirror"
    if key.startswith(("coop_", "boss_coop_")) or "coop" in style:
        return "Co-op"
    if key.startswith(("tower_", "et_", "it_")) or "_tower" in key:
        return "Tower"
    if key.startswith("guild_war_"):
        return "Guild Wars"
    if key.startswith("punchking_"):
        return "DKA"
    if key.startswith(("rc_", "boss_orca_robot", "boss_adela_robot")):
        return "Tetis"
    if "conquest" in key:
        return "Conquest"
    if "single" in key or "guild" in key or "raid" in key or "guild" in style:
        return "Raid"
    if key.startswith(("exp_", "boss_exp_")) or "expedition" in asset:
        return "Expedition"
    if any(tag in key for tag in ("event", "rift", "memorial", "test", "challenge")):
        return "Special"
    if any(tag in key + asset for tag in ("afterworld", "movie", "xmas", "cafe")):
        return "Side Stories"
    return "Story"


def candidate(row, items):
    key, style = row.get("Name"), row.get("Class")
    if (
        not isinstance(key, str)
        or not key
        or not isinstance(style, str)
        or not style
        or not 100000 <= row["Id"] <= 999999
    ):
        return False
    identity = (key + " " + style).lower()
    return (
        (
            "boss" in identity
            or row.get("DeathType") == "boss"
            or style.startswith(("mirror_", "monster_fr_conqueror_party_"))
            or key in ENCOUNTERS
        )
        and not PART.search(identity)
        and all(isinstance(row.get(k), (int, float)) and row[k] > 0 for k in ("Hp", "Atk"))
        and row.get("DefaultWeapon1") in items
        and (row.get("DefaultWeapon2") in (None, -1, 0) or row["DefaultWeapon2"] in items)
        and row.get("ElementalType") in ELEMENTS
        and isinstance(sprite(row), str)
        and ASSET.fullmatch(sprite(row)) is not None
    )


def discover(tables, monsters, reserved):
    if "items" not in tables:
        return {}
    items = {item["Id"] for item in json.loads(tables["items"][1])}
    result = {}
    for ident, _, raw in binary_rows(tables["monsters-bin"][1], max_count=100000):
        row = monsters.get(ident)
        if ident in reserved or not row or not candidate(row, items) or json.loads(raw) != row:
            continue
        key, style, asset = row["Name"], row["Class"], sprite(row)
        element = ELEMENTS[row["ElementalType"]]
        result[ident] = (key, style, asset, element, category(key, style, asset))
    return result


def display_name(key, title):
    if not title or "{" in title or "$" in title or title.strip() in ("?", "???"):
        key = re.sub(r"_(guild_)?(fury_)?conquest_static$|_static$|_mirror_(tower|rift)$", "", key)
        key = re.sub(r"_p[123]_(?:normal|hard|superhard)$", "", key)
        key = key.removeprefix("it_")
        title = (
            re.sub(r"^(boss_|monster_|tower_|coop_expedition_)+", "", key).replace("_", " ").title()
        )
    return re.sub(r"[’']s Mirror Image$", "", title.strip())


@lru_cache(maxsize=2)
def localized(directory, digest, keys):
    return english_labels(ReferenceData(directory), digest, keys, installed_fallback=True)


def phase(key):
    for number, word in enumerate(("one", "two", "three"), 1):
        if key.endswith("_phase_" + word):
            return number
    match = re.search(r"_(?:phase_?|p)([123])(?:_|$)", key)
    return int(match[1]) if match else None
