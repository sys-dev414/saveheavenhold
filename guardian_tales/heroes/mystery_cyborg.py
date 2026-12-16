# SPDX-License-Identifier: Apache-2.0
"""Enable Mystery Cyborg only in the static response for an opted-in roster."""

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

ORIGIN = 264
FINAL = 268
FORMS = range(ORIGIN, FINAL + 1)


def matches(hero):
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


def verified_rows(heroes, encoded):
    family = [h for h in heroes if h["Id"] in FORMS]
    if len(family) != len(FORMS) or not all(map(matches, family)):
        return None
    rows = binary_rows(encoded)
    indexed = {i: json.loads(raw) for i, _, raw in rows if i in FORMS}
    if set(indexed) != set(FORMS) or any(indexed[h["Id"]] != h for h in family):
        return None
    return rows


def supported(specs, tables):
    if FINAL not in specs or not {"heroes-bin", "__checksum__"} <= tables.keys():
        return False
    try:
        return verified_rows(specs.values(), tables["heroes-bin"][1]) is not None
    except (ValueError, KeyError, TypeError):
        return False


@lru_cache(maxsize=1)
def prepare(body, origin, revision):
    lines, tables = records(decode(body))
    heroes = json.loads(tables["heroes"][1])
    rows = verified_rows(heroes, tables["heroes-bin"][1])
    if not rows or origin != ORIGIN:
        raise ValueError("Mystery Cyborg needs matching native hero tables.")
    changed = {}
    for hero in heroes:
        if hero["Id"] in FORMS:
            hero["Playable"] = True
            changed[hero["Id"]] = json.dumps(hero, separators=(",", ":")).encode()
    updates = {
        "heroes": json.dumps(heroes, ensure_ascii=False, separators=(",", ":")),
        "heroes-bin": pack_rows([(i, key, changed.get(i, raw)) for i, key, raw in rows]),
    }
    checksum = digest(
        b"local-mystery-cyborg-v1\n"
        + tables["__checksum__"][1].encode()
        + updates["heroes"].encode()
        + updates["heroes-bin"].encode()
    )
    updates["__checksum__"] = checksum
    revision = max(revision, max(tables[name][2] for name in updates) + 1)
    if revision > 0x7FFFFFFF:
        raise ValueError("Mystery Cyborg static revision overflow")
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
        owned = any(h.get("CharacterId") == FINAL for h in roster)
        return ORIGIN, int(owned)

    return selected_static_seed(references, filename, request, parent, selected, prepare)
