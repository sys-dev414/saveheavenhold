# SPDX-License-Identifier: Apache-2.0
"""SQLite initialization for the local account."""

import hashlib
import json

from guardian_tales.campaigns import story_interactions, story_loot
from guardian_tales.heroes import (
    hero_awakening,
    hero_blessing,
    hero_evolution,
    hero_limit_break,
    hero_myth,
    hero_reset,
    training_room,
)
from guardian_tales.heroes.hero_equipment import create_tables as create_hero_equipment_tables
from guardian_tales.heroes.imported_training import create_tables as create_imported_training_tables
from guardian_tales.inventory import (
    inventory_expansion,
    merch_enhance,
    mystery_evolution,
    selection_box,
    weapon_evolution,
)
from guardian_tales.inventory.item_lock import create_tables as create_item_lock_tables
from guardian_tales.inventory.item_sell import create_tables as create_item_sell_tables
from guardian_tales.inventory.jewel_decompose import create_tables as create_jewel_decompose_tables
from guardian_tales.inventory.jewel_socket import create_tables as create_jewel_socket_tables
from guardian_tales.inventory.jewel_upgrade import create_tables as create_jewel_upgrade_tables
from guardian_tales.inventory.relic_options import create_tables as create_relic_option_tables
from guardian_tales.inventory.weapon_engrave import create_tables as create_weapon_engrave_tables
from guardian_tales.inventory.weapon_enhance import create_tables as create_weapon_enhance_tables
from guardian_tales.inventory.weapon_limit_break import (
    create_tables as create_weapon_limit_break_tables,
)
from guardian_tales.inventory.weapon_option_lock import (
    create_tables as create_weapon_option_lock_tables,
)
from guardian_tales.inventory.weapon_options import create_tables as create_weapon_option_tables
from guardian_tales.modes import colosseum, mini_games, solo_dungeons
from guardian_tales.modes.guild import guild_arcade, guild_meteor
from guardian_tales.modes.guild.punchking import create_tables as create_punchking_tables
from guardian_tales.modes.guild.scarecrow import create_tables as create_scarecrow_tables
from guardian_tales.modes.orbital.orbital import create_tables as create_orbital_tables
from guardian_tales.rewards import attendance, equipment_book
from guardian_tales.rewards.challenges import create_tables as create_challenge_tables
from guardian_tales.rewards.imported_hero_knowledge import (
    create_tables as create_imported_knowledge_tables,
)
from guardian_tales.settlement import farm_state
from guardian_tales.settlement.basecamp import create_tables as create_basecamp_tables
from guardian_tales.settlement.mastery import create_tables as create_mastery_tables
from guardian_tales.settlement.mastery_reset import create_tables as create_mastery_reset_tables
from guardian_tales.settlement.village import create_tables as create_village_tables
from guardian_tales.settlement.village_dispatch import (
    create_tables as create_village_dispatch_tables,
)
from guardian_tales.settlement.village_gift import create_tables as create_village_gift_tables
from guardian_tales.settlement.village_obstacle import (
    create_tables as create_village_obstacle_tables,
)
from guardian_tales.summons.weapon_summon import create_tables as create_weapon_summon_tables
from guardian_tales.teams import multi_presets
from guardian_tales.teams.party_members import create_tables as create_party_member_tables
from guardian_tales.teams.presets import create_tables as create_preset_tables

from .account_name import create_tables as create_account_name_tables
from .portrait_frame import create_tables as create_portrait_frame_tables
from .representative_character import create_tables as create_representative_character_tables
from .snapshots import create_tables as create_snapshot_tables


def create_tables(db):
    """Keep the original creation order, including per-feature receipt tables."""
    create_snapshot_tables(db)
    equipment_book.create_tables(db)
    farm_state.create_tables(db)
    mini_games.create_tables(db)
    solo_dungeons.create_tables(db)
    guild_meteor.create_tables(db)
    guild_arcade.create_tables(db)
    create_preset_tables(db)
    multi_presets.create_tables(db)
    colosseum.create_tables(db)
    create_party_member_tables(db)
    create_hero_equipment_tables(db)
    hero_reset.create_tables(db)
    training_room.create_tables(db)
    hero_blessing.create_tables(db)
    hero_awakening.create_tables(db)
    hero_evolution.create_tables(db)
    hero_limit_break.create_tables(db)
    hero_myth.create_tables(db)
    create_representative_character_tables(db)
    create_account_name_tables(db)
    create_weapon_summon_tables(db)
    create_portrait_frame_tables(db)
    create_village_tables(db)
    create_village_dispatch_tables(db)
    create_basecamp_tables(db)
    create_mastery_tables(db)
    create_mastery_reset_tables(db)
    attendance.create_tables(db)
    create_village_gift_tables(db)
    create_village_obstacle_tables(db)
    create_weapon_enhance_tables(db)
    merch_enhance.create_tables(db)
    mystery_evolution.create_tables(db)
    selection_box.create_tables(db)
    weapon_evolution.create_tables(db)
    create_weapon_limit_break_tables(db)
    create_weapon_option_tables(db)
    create_weapon_engrave_tables(db)
    create_weapon_option_lock_tables(db)
    create_item_lock_tables(db)
    inventory_expansion.create_tables(db)
    create_item_sell_tables(db)
    create_relic_option_tables(db)
    create_orbital_tables(db)
    db.execute(
        "CREATE TABLE IF NOT EXISTS local_account (id INTEGER PRIMARY KEY CHECK(id=1), schema_version INTEGER NOT NULL, profile TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS prologue_selection (id INTEGER PRIMARY KEY CHECK(id=1), name TEXT NOT NULL, info TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS attendance_claims (day TEXT PRIMARY KEY, attendance_count INTEGER NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS campaign_session (id INTEGER PRIMARY KEY CHECK(id=1), stage_id INTEGER NOT NULL)"
    )
    story_interactions.create_tables(db)
    story_loot.create_tables(db)
    db.execute(
        "CREATE TABLE IF NOT EXISTS campaign_progress (stage_id INTEGER NOT NULL, category INTEGER NOT NULL, key INTEGER NOT NULL, value TEXT NOT NULL, PRIMARY KEY(stage_id,category,key))"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS campaign_item_receipts (stage_id INTEGER NOT NULL, item_key TEXT NOT NULL, inventory_id INTEGER NOT NULL, PRIMARY KEY(stage_id,item_key))"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS campaign_completions (stage_id INTEGER PRIMARY KEY, exit_name TEXT NOT NULL, hit_count INTEGER, no_damage INTEGER)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS campaign_grade_claims (stage_id INTEGER PRIMARY KEY, gems INTEGER NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS first_knight_training (character_id INTEGER PRIMARY KEY, experience INTEGER NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS character_training_requests (operation_id TEXT PRIMARY KEY, request TEXT NOT NULL, targets TEXT NOT NULL)"
    )
    create_imported_training_tables(db)
    create_jewel_decompose_tables(db)
    create_jewel_socket_tables(db)
    create_jewel_upgrade_tables(db)
    create_imported_knowledge_tables(db)
    create_challenge_tables(db)
    create_punchking_tables(db)
    create_scarecrow_tables(db)
    db.execute(
        "CREATE TABLE IF NOT EXISTS character_summon_requests (operation_id TEXT PRIMARY KEY, request TEXT NOT NULL, results TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS stamina_gem_purchase_requests (operation_id TEXT PRIMARY KEY, request TEXT NOT NULL, purchase TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS beginner_mission_claims (mission_id INTEGER PRIMARY KEY, rewards TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS challenge_mission_claims (group_id INTEGER NOT NULL, step INTEGER NOT NULL, rewards TEXT NOT NULL, PRIMARY KEY(group_id,step))"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS challenge_mission_requests (operation_id TEXT PRIMARY KEY, request TEXT NOT NULL, rewards TEXT NOT NULL, targets TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS hero_knowledge_claims (character_id INTEGER PRIMARY KEY, knowledge_id INTEGER NOT NULL UNIQUE, rewards TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS hero_knowledge_requests (operation_id TEXT PRIMARY KEY, request TEXT NOT NULL, rewards TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS guardian_pass_claims (season_id INTEGER NOT NULL, level INTEGER NOT NULL, rewards TEXT NOT NULL, PRIMARY KEY(season_id,level))"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS festival_pass_claims (season_id INTEGER NOT NULL, level INTEGER NOT NULL, points INTEGER NOT NULL, PRIMARY KEY(season_id,level))"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS festival_shop_requests (operation_id TEXT PRIMARY KEY, request TEXT NOT NULL, rewards TEXT NOT NULL, purchase TEXT NOT NULL)"
    )


def prepare_profile(db, references):
    """Seed or migrate a recognized profile. The caller owns the commit."""
    existing = db.execute("SELECT schema_version,profile FROM local_account WHERE id=1").fetchone()
    if existing and existing[0] == 1:
        # Upgrade only the exact earlier zero-progress laboratory template.
        # Refuse to overwrite any manually edited or progressed profile.
        canonical = json.dumps(
            json.loads(existing[1]), sort_keys=True, separators=(",", ":")
        ).encode()
        if (
            hashlib.sha256(canonical).hexdigest()
            != "bd9f1667b12e736da70f455a2e8953bca4deaba38ec8e122ea584262f5b5ec94"
        ):
            raise ValueError(
                "Legacy account differs from the known empty template; automatic migration refused"
            )
    if not existing or existing[0] == 1:
        profile = references.json("new_guest_profile.json")
        db.execute(
            "INSERT INTO local_account VALUES(1,3,?) ON CONFLICT(id) DO UPDATE SET schema_version=3,profile=excluded.profile",
            (json.dumps(profile, separators=(",", ":")),),
        )
    elif existing[0] == 2:
        profile = json.loads(existing[1])
        # Repair only public counter catalog identifiers. Preserve the
        # player's name, chosen knight, equipment and completion record.
        for spec in references.json("counter_types.json"):
            value = profile
            for key in spec["path"]:
                value = value[key]
            if value["Type"] == 0:
                value["Type"] = spec["type"]
        db.execute(
            "UPDATE local_account SET schema_version=3,profile=? WHERE id=1",
            (json.dumps(profile, separators=(",", ":")),),
        )
    elif existing[0] != 3:
        raise ValueError("Unsupported account schema version")
