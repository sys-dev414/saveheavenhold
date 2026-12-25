# SPDX-License-Identifier: Apache-2.0
"""Guild Raid catalog and selection adapter."""

import hashlib
import json
from functools import lru_cache

from guardian_tales.content import static_tables
from guardian_tales.modes.guild import guild_raid, raid_custom

from ..artwork import BOSSES, UI

BOSS_NAMES = {stage: name for name, stage in raid_custom.BOSS_STAGES.items()}
ELEMENT_NAMES = {values[0]: name for name, values in raid_custom.ELEMENTS.items()}


@lru_cache(maxsize=2)
def encounter_catalog(body, *, custom=False):
    # A custom lineup has its own verified tables; keep the shared stock catalog available.
    tables = (
        static_tables.records(static_tables.decode(body))[1]
        if custom
        else static_tables.source_tables(body)
    )
    raid = json.loads(tables["guildraid2"][1])
    monsters = json.loads(tables["monsters"][1]) if "monsters" in tables else []
    by_id = {row["Id"]: row for row in monsters}
    encounters = {}
    portraits = {}
    sources = {}
    for detail in raid["BossDetails"]:
        monster = by_id.get(detail.get("MonsterId"), {})
        # Some JP variants share the standard boss's ATK and portrait.
        encounters[detail["Id"]] = {
            "element": ELEMENT_NAMES.get(monster.get("ElementalType")),
            "attack": monster.get("StaticAtk"),
            "jp": "_jp_" in (monster.get("Name") or ""),
        }
        boss = BOSS_NAMES.get(detail.get("StageId"))
        encounter = encounters[detail["Id"]]
        if not custom and boss and encounter["attack"] and encounter["element"]:
            # Collect both origins before the selector collapses identical ATK values.
            attacks = sources.setdefault(boss, {}).setdefault(encounter["element"], {})
            atk = encounter["attack"]
            origin = "jp" if encounter["jp"] else "standard"
            if attacks.setdefault(atk, origin) != origin:
                attacks[atk] = "shared"
        frame = (monster.get("SpriteName") or {}).get("default")
        if boss and frame:
            portraits[boss] = frame
    variants = {}
    if not custom:
        for (stage, element), choices in raid_custom.attack_variants(raid, by_id).items():
            if stage in BOSS_NAMES and element in ELEMENT_NAMES:
                variants.setdefault(BOSS_NAMES[stage], {})[ELEMENT_NAMES[element]] = sorted(choices)
    return encounters, portraits, variants, sources


def season_view(season, encounters):
    return {
        "id": season["season_id"],
        "hpPerBar": season["first_round"]["boss_hp_bar"],
        "bosses": [
            {
                "stage": row["stage_id"],
                "boss": BOSS_NAMES.get(row["stage_id"]),
                **encounters.get(row["id"], {}),
            }
            for row in sorted(season["bosses"], key=lambda row: row["slot"])
        ],
    }


def map_image(references):
    return references.directory.parent / "resources/files/media/guildraid/raid_bg_02.png"


def state(references):
    catalog = guild_raid.load_catalog(references)
    saved = guild_raid.load_selection(references) or {}
    ident = saved.get("season_id", catalog["default_season_id"])
    active = guild_raid.find_season(catalog, ident, saved or None)
    stock = guild_raid.find_season(catalog, ident)
    encounters, portraits, variants, sources = encounter_catalog(
        references.read_bytes("static_data_get.bin")
    )
    active_encounters = encounters
    custom = "custom_season" in saved
    if custom:
        # Resolve the exact published snapshot, including selections from older CLIs.
        digest = saved["static_data_sha256"]
        body = references.read_bytes(f"guild_raid_static_{digest}.bin")
        if hashlib.sha256(body).hexdigest() != digest:
            raise ValueError("The prepared Raid tables do not match the active selection")
        active_encounters, _, _, _ = encounter_catalog(body, custom=True)
    return {
        "active": season_view(active, active_encounters),
        "attackVariants": variants,
        "attackSources": sources,
        "customAttacks": saved.get("custom_attacks", [None] * 4),
        "custom": custom,
        "customHp": custom and active["round_set"] != stock["round_set"],
        "prepared": "static_data_revision" in saved,
        "revision": saved.get("static_data_revision", 0),
        "seasons": [
            season_view(s, encounters)
            for s in sorted(catalog["seasons"], key=lambda s: s["season_id"])
        ],
        "bossNames": list(raid_custom.BOSS_STAGES),
        "elementNames": list(raid_custom.ELEMENTS),
        "bossPortraits": portraits if BOSSES.available(references) else {},
        "hasElementIcons": UI.available(references),
        "hasMap": map_image(references).is_file(),
    }


def apply(references, body):
    if not isinstance(body, dict) or not guild_raid.integer(body.get("revision"), 0):
        raise ValueError("A current Raid revision is required")
    revision = body["revision"]
    if body.get("mode") == "stock" and body.keys() == {"mode", "revision", "season"}:
        guild_raid.select_season(references, body["season"], expected_revision=revision)
    elif body.get("mode") == "custom" and body.keys() - {"attacks"} == {
        "mode",
        "revision",
        "lineup",
        "hpPerBar",
    }:
        lineup = raid_custom.validate_lineup(body["lineup"])
        if "attacks" in body:
            guild_raid.validate_attacks(body["attacks"])
        guild_raid.select_season(
            references,
            lineup=lineup,
            hp_per_bar=body["hpPerBar"],
            expected_revision=revision,
            attacks=body.get("attacks"),
        )
    else:
        raise ValueError("Choose an original season or a four-boss custom lineup")
