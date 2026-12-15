# SPDX-License-Identifier: Apache-2.0
"""Normal Tower floor 40 uses one dedicated bad_fairy monster slot."""

import hashlib
import json
from functools import lru_cache

from guardian_tales.content.native_rows import binary_rows, pack_rows
from guardian_tales.modes import tower_catalog
from guardian_tales.modes.guild.raid_static import digest, record_bytes, source_tables
from guardian_tales.modes.solo_dungeons import region

STAGE = 202010040
SLOT = 100142
# Only use known combat variants. A phase is a separate monster record.
OPTIONS = {
    104966: ("boss_calypso", "monster_boss_calypso", "Calypso", "water", None, "Story"),
    104503: (
        "boss_plaguedoctor_phaseone",
        "monster_boss_plague_doctor_phase1",
        "Plague Doctor",
        "dark",
        1,
        "Story",
    ),
    104504: (
        "boss_plaguedoctor_phasetwo",
        "monster_boss_plague_doctor_phase2",
        "Plague Doctor",
        "dark",
        2,
        "Story",
    ),
    104505: (
        "boss_plaguedoctor_phasethree",
        "monster_boss_plague_doctor_phase3",
        "Plague Doctor",
        "dark",
        3,
        "Story",
    ),
    103711: (
        "boss_fallen_queen",
        "monster_boss_fallen_queen",
        "Fallen Queen",
        "dark",
        None,
        "Story",
    ),
    103712: (
        "boss_fallen_queen_en",
        "monster_boss_fallen_queen_enhanced",
        "Hero Camilla",
        "dark",
        2,
        "Story",
    ),
    102366: (
        "boss_vampirelord",
        "monster_boss_vampirelord",
        "Count Claude",
        "basic",
        None,
        "Story",
    ),
    102494: ("boss_priscilla", "monster_boss_priscilla_p1", "Priscilla", "dark", None, "Story"),
    102495: (
        "boss_priscilla_en",
        "monster_boss_priscilla_p2",
        "Demon God Bellial",
        "dark",
        None,
        "Story",
    ),
    104317: ("boss_cw_blackflower", "monster_boss_blackflower", "Morrian", "earth", None, "Story"),
    104718: ("boss_dreamer_phaseone", "monster_boss_dreamer_phase1", "Baku", "basic", 1, "Story"),
    104719: ("boss_dreamer_phasetwo", "monster_boss_dreamer_phase2", "Baku", "basic", 2, "Story"),
    104640: ("boss_oberon_phaseone", "monster_boss_oberon_phase1", "Oberon", "light", 1, "Story"),
    104641: ("boss_oberon_phasetwo", "monster_boss_oberon_phase2", "Oberon", "light", 2, "Story"),
    104968: ("boss_wrestler", "monster_boss_wrestler", "Wrestler", "dark", None, "Story"),
    100855: (
        "boss_darkmagician_monster",
        "monster_boss_darkmagician",
        "Dark Magician",
        "dark",
        None,
        "Story",
    ),
    105664: (
        "boss_first_bishop",
        "monster_boss_first_bishop",
        "First Bishop",
        "fire",
        None,
        "Story",
    ),
    104608: (
        "boss_anubis_werebeast",
        "monster_boss_anubis_werebeast",
        "Anubis",
        "dark",
        None,
        "Story",
    ),
    101078: (
        "boss_invader_knight",
        "monster_boss_invader_knight",
        "Dark Magician Beth",
        "dark",
        1,
        "Story",
    ),
    101096: (
        "boss_invader_dragon_head",
        "monster_boss_invader_dragon",
        "Dragon Beth",
        "dark",
        2,
        "Story",
    ),
    101123: (
        "boss_invader_dragon_main",
        "monster_boss_invader_dragon_main",
        "Dragon Beth",
        "dark",
        3,
        "Story",
    ),
    101384: ("boss_android_mafia", "monster_boss_android_mafia", "Mk.2", "dark", None, "Story"),
    102905: (
        "boss_magwi_enhanced",
        "monster_boss_magwi_enhanced",
        "Jerry Little Volt",
        "light",
        None,
        "Story",
    ),
    104695: (
        "nightmare_qs_boss_ammi",
        "monster_boss_nightmare_ammi",
        "AMMI - 15PA",
        "dark",
        None,
        "Story",
    ),
    104319: (
        "boss_cw_symptom_enhanced",
        "monster_boss_symptom_enhanced",
        "Bad Omen",
        "dark",
        None,
        "Story",
    ),
    103749: ("qc_semi_boss_craig", "monster_boss_tanker", "Beguiled Craig", "earth", None, "Story"),
    100978: (
        "boss_graboid_tower",
        "monster_boss_graboid",
        "Desert Bull Worm",
        "earth",
        None,
        "Tower",
    ),
    100841: (
        "boss_robot_knight_tower",
        "monster_boss_robot_tower",
        "Empire Knight",
        "dark",
        None,
        "Tower",
    ),
    100140: ("tower_boss_wolf", "monster_boss_wolf", "Goblin Chief", "earth", None, "Tower"),
    101324: (
        "boss_admiral_tower.none",
        "monster_boss_admiral_tower",
        "Grand Admiral Marina",
        "water",
        None,
        "Tower",
    ),
    100842: (
        "boss_harvester_tower",
        "monster_boss_harvester_guild",
        "Harvester",
        "dark",
        None,
        "Tower",
    ),
    100177: (
        "tower_boss_lava_slime_king",
        "monster_boss_lava_slime_king",
        "Lava Slime King",
        "fire",
        None,
        "Tower",
    ),
    100154: ("tower_boss_mech", "monster_boss_mech", "Mad Panda Trio", "basic", None, "Tower"),
    100818: (
        "boss_minister_tower",
        "monster_boss_minister",
        "Minister Duncan",
        "dark",
        None,
        "Tower",
    ),
    100943: (
        "boss_minotaurs_guild_tower",
        "monster_boss_minotaurs_guild",
        "Minotaur",
        "fire",
        None,
        "Tower",
    ),
    100789: (
        "boss_nine_tailed_fox_tower",
        "monster_boss_nine_tailed_fox",
        "Nine-tailed Fox Garam",
        "light",
        None,
        "Tower",
    ),
    101326: (
        "boss_shadow_beast_tower.none",
        "monster_boss_shadow_beast_guild",
        "Shadow Beast",
        "dark",
        None,
        "Tower",
    ),
    100945: (
        "boss_super_invader_tower",
        "monster_boss_superinvader",
        "Super Invader",
        "dark",
        None,
        "Tower",
    ),
    100942: ("boss_demon_tower_b", "monster_boss_demon", "Ancient Demon", "fire", None, "Tower"),
    100081: ("boss_sapa", "monster_boss_sapa_Leader", "Viper Clan Leader", "dark", None, "Tower"),
    102038: (
        "tower_boss_invader",
        "monster_boss_invader",
        "Invader Commander",
        "dark",
        None,
        "Tower",
    ),
    101948: (
        "tower_boss_snowman_general",
        "monster_boss_snowman_monster",
        "Snowman General Gast",
        "water",
        None,
        "Tower",
    ),
    100846: (
        "invader_director_tower",
        "monster_boss_invader_director",
        "Invader Director",
        "dark",
        None,
        "Tower",
    ),
    101099: (
        "boss_invader_terrorist_tower",
        "monster_boss_invader_terrorist_tower",
        "Invader Terrorist",
        "water",
        None,
        "Tower",
    ),
    110843: ("boss_carmen_tower", "monster_boss_carmen", "Carmen", "water", None, "Tower"),
    104125: (
        "et_boss_portrait_guild_fire",
        "monster_boss_portrait_guild_new",
        "Founder Elphaba",
        "fire",
        None,
        "Tower",
    ),
    100844: (
        "sapa_executive_male_tower",
        "monster_boss_sapa_executive_male",
        "Viper Clan Executive Fighter",
        "dark",
        None,
        "Tower",
    ),
    100845: (
        "sapa_executive_female_tower",
        "monster_boss_sapa_executive_female",
        "Viper Clan Executive Assassin",
        "dark",
        None,
        "Tower",
    ),
    105446: (
        "tower_hero_dokkaebi_boss",
        "tower_hero_dokkaebi_boss",
        "Rift Myth Eunha",
        "basic",
        None,
        "Hero Towers",
    ),
    105471: (
        "tower_hero_wrestler_elite",
        "tower_hero_wrestler_boss",
        "Rift Myth Callie",
        "dark",
        None,
        "Hero Towers",
    ),
    105514: (
        "tower_hero_summer_android",
        "tower_hero_summer_android_boss",
        "Rift Myth AA72",
        "water",
        None,
        "Hero Towers",
    ),
    105544: (
        "tower_hero_villain_redhood_boss_third",
        "tower_hero_villain_redhood_boss",
        "Myth Rift Arabelle",
        "dark",
        None,
        "Hero Towers",
    ),
    103296: ("boss_exp_arachne", "monster_boss_arachne", "Arachne", "dark", None, "Expedition"),
    102776: ("boss_exp_balock", "monster_boss_balock", "Balock", "fire", None, "Expedition"),
    104148: ("boss_exp_clara_phaseone", "monster_boss_clara", "Clara", "basic", 1, "Expedition"),
    104149: ("boss_exp_clara_phasetwo", "monster_boss_clara2", "Clara", "light", 2, "Expedition"),
    104146: (
        "boss_exp_inquisitor",
        "monster_boss_inquisitor",
        "District Chief Herod",
        "basic",
        None,
        "Expedition",
    ),
    103642: (
        "boss_exp_icedragon",
        "monster_boss_icedragon",
        "Frost Elder Dragon",
        "water",
        None,
        "Expedition",
    ),
    103515: (
        "boss_exp_frostqueen",
        "monster_boss_frostqueen",
        "Frost Queen",
        "water",
        None,
        "Expedition",
    ),
    103295: (
        "boss_exp_ungoliant",
        "monster_boss_ungoliant",
        "Rampaging Goliath",
        "dark",
        None,
        "Expedition",
    ),
    102801: (
        "boss_exp_salamandra",
        "monster_boss_salamandra",
        "Salamandra",
        "fire",
        None,
        "Expedition",
    ),
    104150: ("boss_exp_veronica", "monster_boss_veronica", "Veronica", "water", None, "Expedition"),
    105019: (
        "nightmare_qc_boss_boss_kaden_ai_rift_challenge",
        "qc_boss_kaden_ai_event_rift_challenge",
        "Kaden AI",
        "basic",
        None,
        "Special",
    ),
    101806: (
        "boss_erina_nightmare",
        "cyborg_erina_guild",
        "Nightmare Erina",
        "dark",
        None,
        "Special",
    ),
    104481: (
        "boss_jungpa_master_1",
        "monster_boss_jungpa_master",
        "Jungpa Master",
        "dark",
        1,
        "Special",
    ),
    104491: (
        "boss_jungpa_master_2",
        "monster_boss_jungpa_master_phase2",
        "Jungpa Master",
        "dark",
        2,
        "Special",
    ),
    104482: (
        "boss_fakeknight_onehand_m",
        "monster_boss_fakeknight_onehand",
        "Fake Knight · 1H",
        "dark",
        None,
        "Special",
    ),
    104483: (
        "boss_fakeknight_twohand_m",
        "monster_boss_fakeknight_twohand",
        "Fake Knight · 2H",
        "dark",
        None,
        "Special",
    ),
    104484: (
        "boss_fakeknight_bow_m",
        "monster_boss_fakeknight_bow",
        "Fake Knight · Bow",
        "dark",
        None,
        "Special",
    ),
    104591: ("boss_clayman", "monster_boss_clayman", "Clayman", "dark", None, "Collabs"),
    101881: ("boss_gaav", "monster_boss_gaav", "Gaav", "dark", None, "Collabs"),
    101882: (
        "boss_phibrizzo",
        "monster_boss_phibrizzo",
        "Hellmaster Fibrizo",
        "dark",
        None,
        "Collabs",
    ),
    103381: ("boss_dq_hyunckel", "monster_boss_dq_hyunckel", "Hyunckel", "dark", None, "Collabs"),
    101878: ("boss_seigram", "monster_boss_seigram", "Seigram", "dark", None, "Collabs"),
    103382: (
        "boss_dq_Chouma",
        "monster_boss_dq_Chouma",
        "Superior Weapon",
        "fire",
        None,
        "Collabs",
    ),
}


@lru_cache(maxsize=2)
def catalog(source):
    tables = source_tables(source)
    if not {"monsters", "monsters-bin", "stages"} <= tables.keys():
        return {}
    stage = next((s for s in json.loads(tables["stages"][1]) if s["Id"] == STAGE), None)
    if not stage or region(stage.get("Tilemap")) != "tower_boss_6":
        return {}
    monsters = {m["Id"]: m for m in json.loads(tables["monsters"][1])}
    if monsters.get(SLOT, {}).get("Name") != "bad_fairy":
        return {}
    known = {
        ident: (key, style, tower_catalog.sprite(monsters[ident]), element, category)
        for ident, (key, style, _, element, _, category) in OPTIONS.items()
        if monsters.get(ident, {}).get("Name") == key and monsters[ident].get("Class") == style
    }
    known.update(tower_catalog.discover(tables, monsters, OPTIONS.keys() | {SLOT}))
    return known


def choices(source, refs=None):
    rows = catalog(source)
    keys = tuple(row[0] for i, row in rows.items() if i not in OPTIONS)
    labels = (
        tower_catalog.localized(refs.directory, hashlib.sha256(source).hexdigest(), keys)
        if refs and keys
        else {}
    )
    result = []
    families = {}
    for ident, (key, style, asset, element, category) in rows.items():
        if ident in OPTIONS:
            _, _, name, _, phase, _ = OPTIONS[ident]
        else:
            name = tower_catalog.display_name(key, labels.get(key))
            phase = tower_catalog.phase(key)
        group = (category, asset or key, phase)
        family = families.setdefault(group, ident)
        if ident in OPTIONS:
            family = ident
        result.append(
            dict(
                id=ident,
                name=name,
                element=element,
                phase=phase,
                category=category,
                key=key,
                family=family,
            )
        )
    return tuple(result)


def replace(lines, tables, boss, revision, *, expected=None):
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
            or (target["Name"], target["Class"]) != (expected or OPTIONS.get(boss, ()))[:2]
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
