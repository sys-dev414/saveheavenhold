# SPDX-License-Identifier: Apache-2.0
"""Stable local roster IDs for one representative per additional Raid family."""

import json

from guardian_tales.content.native_rows import binary_rows

# Local hero ID -> (installed monster ID, required name, display label).
# Boss Portrait already has a hero form (98) and represents Founder Elphaba.
FAMILIES = {
    9501: (790091, "erina_guild_v2_light", "Cyborg Erina"),
    9502: (790051, "boss_harvester_guild_fury_v2_light", "Returned Harvester"),
    9503: (790153, "boss_lava_slime_king_v2_fire", "Lava Slime King"),
    9504: (790000, "boss_mech_guild_fury_v2_none", "Altered Mad Panda MK-3"),
    9505: (790010, "boss_demon_guild_v2_none", "Ancient Demon"),
    9506: (790220, "boss_arachne_guild_v2_none", "Arachne"),
    9507: (700343, "single_boss_3rd_balock", "Balock"),
    9508: (790211, "boss_carmen_guild_v2_light", "Carmen"),
    9509: (700143, "single_boss_1st_darkmagician", "Dark Magician"),
    9510: (700243, "single_boss_2nd_redhood", "Desert Elvirabium"),
    9511: (790130, "boss_robot_knight_v2_none", "Empire Knight"),
    9512: (790141, "boss_fairy_v2_light", "Fairy"),
    9513: (790084, "boss_graboid_guild_fury_v2_earth", "Furious Desert Bull Worm"),
    9514: (790073, "boss_minotaurs_guild_fury_v2_fire", "Furious Minotaur"),
    9515: (790023, "boss_wolf_guild_v2_fire", "Goblin Chief"),
    9516: (790060, "boss_admiral_guild_v2_none", "Grand Admiral Marina"),
    9517: (790170, "boss_invader_v2_none", "Invader Commander"),
    9518: (790160, "boss_invader_director_v2_none", "Invader Director"),
    9519: (790181, "boss_invader_terrorist_fury_v2_light", "Invader Terrorist"),
    9520: (790201, "boss_magwi_enhanced_guild_v2_light", "Jerry Little Volt"),
    9521: (790190, "boss_minister_v2_none", "Minister Duncan"),
    9522: (790031, "boss_nine_tailed_fox_guild_v2_light", "Nine-tailed Fox Garam"),
    9523: (700543, "single_boss_5th_ungoliant", "Rampaging Goliath"),
    9524: (720081, "single_boss_event_clevatess_boss_hard", "Ruler of the River"),
    9525: (700643, "single_boss_6th_salamandra", "Salamandra"),
    9526: (100627, "boss_sandmonster_guild", "Sandmonster"),
    9527: (790040, "shadow_beast_guild_v2_none", "Shadow Beast"),
    9528: (790114, "boss_snowman_general_v2_earth", "Snowman General Gast"),
    9529: (790101, "boss_sapa_guild_v2_light", "Viper Clan Leader"),
}

PRIMARY_CLASSES = {
    "staff": "staff",
    "onehandsword": "onehand",
    "twohandsword": "twohand",
    "assaultrifle": "assaultrifle",
    "bow": "bow",
    "basket": "basket",
    "gauntlet": "gauntlet",
    "claw": "claw",
}


def companions(template, tables, hero_rows):
    """Reuse the installed name index and require matching AI and native definitions."""
    styles = json.loads(tables["battlestyles"][1])["BattleStyles"]
    ais = {a["Name"] for a in json.loads(tables["battleais"][1])}
    classes = {s["Class"] for s in styles if s.get("BattleActions") and s.get("Ai") in ais}
    wanted = {mid for mid, _, _ in FAMILIES.values()}
    monsters = {m["Id"]: m for m in json.loads(tables["monsters"][1]) if m["Id"] in wanted}
    native = {
        i: (key, json.loads(raw))
        for i, key, raw in binary_rows(tables["monsters-bin"][1], require_id=False, max_count=50000)
        if i in wanted
    }
    ids = {i for i, _, _ in hero_rows}
    hashes = {key for _, key, _ in hero_rows}
    result = {}
    for ident, (mid, name, _) in FAMILIES.items():
        key, record = native.get(mid, (None, None))
        monster = monsters.get(mid)
        if (
            ident in ids
            or not key
            or key in hashes
            or not monster
            or monster != record
            or monster.get("Name") != name
            or monster.get("Class") not in classes
            or not (monster.get("SpineAssetName") or {}).get("default")
            or not monster.get("ElementalType")
        ):
            continue
        spec = dict(
            template,
            Id=ident,
            OriginId=ident,
            Name=name,
            Class=monster["Class"],
            SpineAssetName=monster["SpineAssetName"],
            ElementalType=monster["ElementalType"],
            PortraitAssetName={9501: "old_hero", 9503: "dummy_girl"}.get(ident, "dummy_beast"),
        )
        result[ident] = (spec, key)
        hashes.add(key)
    return result
