# SPDX-License-Identifier: Apache-2.0
"""Prepare opt-in hero forms for the current roster without changing installed catalogs."""

import json
from functools import lru_cache

from guardian_tales.content.native_rows import binary_rows, pack_rows
from guardian_tales.modes.guild.raid_static import (
    compress,
    decode,
    digest,
    record_bytes,
    records,
    selected_static_seed,
)

PORTRAIT = 98
ORIGIN = 264
FINAL = 268
FORMS = range(ORIGIN, FINAL + 1)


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
        CompatibleWeapons={"default": ["staff"]},
        BattleClass={"default": ["staff"]},
    )


def verified_rows(heroes, encoded, selected):
    expected = {}
    if FINAL in selected:
        expected.update(dict.fromkeys(FORMS, matches_cyborg))
    if PORTRAIT in selected:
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
        forms = tuple(i for i in (FINAL, PORTRAIT) if i in owned)
        return forms, int(bool(forms))

    return selected_static_seed(references, filename, request, parent, selected, prepare)
