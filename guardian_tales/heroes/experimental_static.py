# SPDX-License-Identifier: Apache-2.0
"""Prepare opt-in hero forms for the current roster without changing installed catalogs."""

import json
from functools import lru_cache

from guardian_tales.content.native_rows import binary_rows, pack_rows
from guardian_tales.content.static_cache import selected_static_seed
from guardian_tales.content.static_tables import compress, decode, digest, record_bytes, records

from .raid_companions import FAMILIES, PRIMARY_CLASSES, companions

PORTRAIT = 98
ORIGIN = 264
FINAL = 268
FORMS = range(ORIGIN, FINAL + 1)
BOSSES = frozenset((*FAMILIES, PORTRAIT))


def matches_cyborg(hero):
    ident = hero.get("Id")
    return (
        ident in FORMS
        and hero.get("OriginId") == ORIGIN
        and hero.get("Name") == f"mystery_cyborg_{ident - ORIGIN + 1}"
        and hero.get("Rank") == ident - ORIGIN
        and hero.get("EvolveTo") == (ident + 1 if ident < FINAL else 0)
        and hero.get("Playable") is False
        and hero.get("SummonCategory") == "None"
        and hero.get("SortingNumber") == -1
        and hero.get("Class") == "rifle_weak"
        and "assaultrifle" in ((hero.get("CompatibleWeapons") or {}).get("default") or [])
    )


def matches_portrait(hero):
    return (
        hero.get("Id") == PORTRAIT
        and hero.get("OriginId") == PORTRAIT
        and hero.get("Name") == "npc_portrait"
        and hero.get("SpineAssetName") == {"default": "boss_portrait"}
        and hero.get("Rank") == 0
        and hero.get("EvolveTo") == 0
        and hero.get("Playable") is False
        and hero.get("SummonCategory") == "None"
        and hero.get("SortingNumber") == -1
        and hero.get("Class") is None
        and hero.get("CompatibleWeapons") == {"default": None}
    )


def playable_portrait(hero):
    if not matches_portrait(hero):
        return hero
    return dict(
        hero,
        Playable=True,
        Class="monster_boss_portrait",
        PortraitAssetName="dummy_beast",
        CompatibleWeapons={"default": list(PRIMARY_CLASSES)},
        BattleClass={"default": list(PRIMARY_CLASSES.values())},
    )


def verified_rows(heroes, encoded, selected):
    expected = {}
    if FINAL in selected:
        expected.update(dict.fromkeys(FORMS, matches_cyborg))
    if not BOSSES.isdisjoint(selected):
        expected[PORTRAIT] = matches_portrait
    family = [h for h in heroes if h["Id"] in expected]
    if len(family) != len(expected) or not all(expected[h["Id"]](h) for h in family):
        return None
    rows = binary_rows(encoded)
    indexed = {i: json.loads(raw) for i, _, raw in rows if i in expected}
    if set(indexed) != expected.keys() or any(indexed[h["Id"]] != h for h in family):
        return None
    return rows


def supported(specs, tables, ident):
    if (
        ident not in (FINAL, PORTRAIT)
        or ident not in specs
        or not {"heroes-bin", "__checksum__"} <= tables.keys()
    ):
        return False
    try:
        if ident == PORTRAIT:
            styles = json.loads(tables["battlestyles"][1])["BattleStyles"]
            if not any(
                style.get("Class") == "monster_boss_portrait"
                and style.get("Ai") == "BossPortrait"
                and style.get("BattleActions")
                for style in styles
            ):
                return False
        return verified_rows(specs.values(), tables["heroes-bin"][1], (ident,)) is not None
    except (ValueError, KeyError, TypeError):
        return False


@lru_cache(maxsize=1)
def raid_forms(body):
    tables = records(decode(body))[1]
    specs = {h["Id"]: h for h in json.loads(tables["heroes"][1])}
    if not supported(specs, tables, PORTRAIT):
        return {}
    try:
        rows = binary_rows(tables["heroes-bin"][1])
        return companions(playable_portrait(specs[PORTRAIT]), tables, rows)
    except (ValueError, KeyError, TypeError):
        return {}


def boss_art(ident):
    if ident == PORTRAIT:
        return 100091
    if ident == 9505:
        return 100942  # Ancient Demon's standard sprite is available in Towers.
    if ident in FAMILIES:
        return FAMILIES[ident][0]
    return None


def add_raid_specs(specs, body):
    for ident, (spec, _) in raid_forms(body).items():
        specs[ident] = spec


@lru_cache(maxsize=1)
def prepare(body, selected, revision):
    lines, tables = records(decode(body))
    heroes = json.loads(tables["heroes"][1])
    rows = verified_rows(heroes, tables["heroes-bin"][1], selected)
    if not rows:
        raise ValueError("Experimental heroes need matching native hero tables.")
    changed = {}
    for index, hero in enumerate(heroes):
        if hero["Id"] == PORTRAIT and PORTRAIT in selected:
            heroes[index] = playable_portrait(hero)
        elif hero["Id"] in FORMS and FINAL in selected:
            hero["Playable"] = True
        else:
            continue
        changed[hero["Id"]] = json.dumps(heroes[index], separators=(",", ":")).encode()
    for ident in selected:
        if ident not in FAMILIES:
            continue
        entry = raid_forms(body).get(ident)
        if entry is None:
            raise ValueError("This catalog cannot load the selected Raid boss.")
        spec, key = entry
        heroes.append(spec)
        rows.append((ident, key, json.dumps(spec, separators=(",", ":")).encode()))
    updates = {
        "heroes": json.dumps(heroes, ensure_ascii=False, separators=(",", ":")),
        "heroes-bin": pack_rows([(i, key, changed.get(i, raw)) for i, key, raw in rows]),
    }
    checksum = digest(
        b"local-experimental-heroes-v1\n"
        + tables["__checksum__"][1].encode()
        + updates["heroes"].encode()
        + updates["heroes-bin"].encode()
    )
    updates["__checksum__"] = checksum
    revision = max(revision, max(tables[name][2] for name in updates) + 1)
    if revision > 0x7FFFFFFF:
        raise ValueError("Experimental hero static revision overflow")
    for name, value in updates.items():
        at = tables[name][0]
        lines[at : at + 4] = [
            name + "\n",
            value + "\n",
            str(revision) + "\n",
            digest(record_bytes(name, value)) + "\n",
        ]
    return compress("".join(lines).encode()), checksum


def bootstrap_seed(account, references, filename, request, parent):
    def selected(_refs):
        roster = account.profile()["User"]["Characters"]
        owned = {h.get("CharacterId") for h in roster}
        forms = tuple(i for i in (FINAL, PORTRAIT, *FAMILIES) if i in owned)
        return forms, int(bool(forms))

    return selected_static_seed(references, filename, request, parent, selected, prepare)
