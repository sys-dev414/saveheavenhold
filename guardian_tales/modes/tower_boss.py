# SPDX-License-Identifier: Apache-2.0
"""Normal Tower floor 40 uses one dedicated bad_fairy monster slot."""

import json
from functools import lru_cache

from guardian_tales.content.native_rows import binary_rows, pack_rows
from guardian_tales.modes.guild.raid_static import digest, record_bytes, source_tables
from guardian_tales.modes.solo_dungeons import region

STAGE = 202010040
SLOT = 100142
# Only use known combat variants. A phase is a separate monster record.
OPTIONS = {
    104966: ("boss_calypso", "monster_boss_calypso", "Calypso", "water", None),
    104503: (
        "boss_plaguedoctor_phaseone",
        "monster_boss_plague_doctor_phase1",
        "Plague Doctor",
        "dark",
        1,
    ),
    104504: (
        "boss_plaguedoctor_phasetwo",
        "monster_boss_plague_doctor_phase2",
        "Plague Doctor",
        "dark",
        2,
    ),
    104505: (
        "boss_plaguedoctor_phasethree",
        "monster_boss_plague_doctor_phase3",
        "Plague Doctor",
        "dark",
        3,
    ),
    105019: (
        "nightmare_qc_boss_boss_kaden_ai_rift_challenge",
        "qc_boss_kaden_ai_event_rift_challenge",
        "Kaden AI",
        "basic",
        None,
    ),
    103711: ("boss_fallen_queen", "monster_boss_fallen_queen", "Fallen Queen", "dark", None),
    104968: ("boss_wrestler", "monster_boss_wrestler", "Wrestler", "dark", None),
    102494: ("boss_priscilla", "monster_boss_priscilla_p1", "Priscilla", "dark", None),
    100855: (
        "boss_darkmagician_monster",
        "monster_boss_darkmagician",
        "Dark Magician",
        "dark",
        None,
    ),
    104640: ("boss_oberon_phaseone", "monster_boss_oberon_phase1", "Oberon", "light", 1),
    104641: ("boss_oberon_phasetwo", "monster_boss_oberon_phase2", "Oberon", "light", 2),
    101806: ("boss_erina_nightmare", "cyborg_erina_guild", "Nightmare Erina", "dark", None),
    105664: ("boss_first_bishop", "monster_boss_first_bishop", "First Bishop", "fire", None),
    103296: ("boss_exp_arachne", "monster_boss_arachne", "Arachne", "dark", None),
    103515: ("boss_exp_frostqueen", "monster_boss_frostqueen", "Frost Queen", "water", None),
    104150: ("boss_exp_veronica", "monster_boss_veronica", "Veronica", "water", None),
    104608: ("boss_anubis_werebeast", "monster_boss_anubis_werebeast", "Anubis", "dark", None),
}


@lru_cache(maxsize=2)
def choices(source):
    tables = source_tables(source)
    if not {"monsters", "monsters-bin", "stages"} <= tables.keys():
        return ()
    stage = next((s for s in json.loads(tables["stages"][1]) if s["Id"] == STAGE), None)
    if not stage or region(stage.get("Tilemap")) != "tower_boss_6":
        return ()
    monsters = {m["Id"]: m for m in json.loads(tables["monsters"][1])}
    if monsters.get(SLOT, {}).get("Name") != "bad_fairy":
        return ()
    return tuple(
        dict(id=ident, name=name, element=element, phase=phase)
        for ident, (key, style, name, element, phase) in OPTIONS.items()
        if monsters.get(ident, {}).get("Name") == key and monsters[ident].get("Class") == style
    )


def replace(lines, tables, boss, revision):
    # Keep the map lookup key and its native name hash. The source boss is untouched.
    text = tables["monsters"][1]
    binary = tables["monsters-bin"][1]
    if boss:
        monsters = json.loads(text)
        rows = binary_rows(binary, max_count=100000)
        original = next((m for m in monsters if m["Id"] == SLOT), None)
        target = next((m for m in monsters if m["Id"] == boss), None)
        if (
            not original
            or original["Name"] != "bad_fairy"
            or not target
            or (target["Name"], target["Class"]) != OPTIONS[boss][:2]
            or not any(i == SLOT and json.loads(raw)["Name"] == "bad_fairy" for i, _, raw in rows)
        ):
            raise ValueError("Floor 40 boss unavailable in this catalog")
        replacement = dict(target, Id=SLOT, Name="bad_fairy")
        monsters[monsters.index(original)] = replacement
        text = json.dumps(monsters, ensure_ascii=False, separators=(",", ":"))
        new = json.dumps(replacement, ensure_ascii=False, separators=(",", ":")).encode()
        binary = pack_rows([(i, h, new if i == SLOT else raw) for i, h, raw in rows])
    # Restoring also publishes newer revisions for both stock tables.
    for name, value in (("monsters", text), ("monsters-bin", binary)):
        at, _, old = tables[name]
        version = old + revision
        if version > 0x7FFFFFFF:
            raise ValueError("Tower boss revision exceeds the native integer range")
        lines[at : at + 4] = [
            line + "\n" for line in (name, value, str(version), digest(record_bytes(name, value)))
        ]
