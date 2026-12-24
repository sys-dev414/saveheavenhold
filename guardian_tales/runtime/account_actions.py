# SPDX-License-Identifier: Apache-2.0
"""Account actions in dispatch order after session and imported-save checks."""

from guardian_tales.accounts.account_name import ROUTE as ACCOUNT_NAME_ROUTE
from guardian_tales.accounts.portrait_frame import ROUTE as PORTRAIT_FRAME_ROUTE
from guardian_tales.accounts.representative_character import ROUTE as REPRESENTATIVE_CHARACTER_ROUTE
from guardian_tales.campaigns.story_quests import ROUTES as STORY_QUEST_ROUTES
from guardian_tales.campaigns.story_quests import handle as handle_story_quest
from guardian_tales.heroes import (
    hero_awakening,
    hero_blessing,
    hero_evolution,
    hero_limit_break,
    hero_myth,
    hero_reset,
    training_room,
)
from guardian_tales.heroes.hero_equipment import ALL_ROUTES as HERO_EQUIPMENT_ROUTES
from guardian_tales.inventory import (
    inventory_expansion,
    jewel_socket,
    merch_enhance,
    mystery_evolution,
    selection_box,
    weapon_evolution,
)
from guardian_tales.inventory.item_extract import ROUTE as ITEM_EXTRACT_ROUTE
from guardian_tales.inventory.item_lock import ROUTES as ITEM_LOCK_ROUTES
from guardian_tales.inventory.item_sell import ROUTE as ITEM_SELL_ROUTE
from guardian_tales.inventory.jewel_upgrade import ROUTES as JEWEL_UPGRADE_ROUTES
from guardian_tales.modes import classic_coop, colosseum
from guardian_tales.modes.expedition import coop_coins
from guardian_tales.modes.tetis import tetis_presets
from guardian_tales.rewards import attendance
from guardian_tales.settlement import village_dispatch
from guardian_tales.summons.summon_payment import CHARACTER_ROUTE, WEAPON_ROUTE
from guardian_tales.summons.weapon_summon import ROUTE as WEAPON_SUMMON_ROUTE
from guardian_tales.teams.party_members import ROUTE as PARTY_MEMBER_ROUTE
from guardian_tales.teams.preset_order import ROUTE as PRESET_REORDER_ROUTE

HERO_MUTATION_HANDLERS = {
    hero_awakening.ROUTE: hero_awakening.awaken,
    hero_awakening.RECALL: hero_awakening.recall,
    hero_evolution.ROUTE: hero_evolution.evolve,
    hero_limit_break.ROUTE: hero_limit_break.limit_break,
    hero_myth.ROUTE: hero_myth.promote,
    hero_reset.ROUTE: hero_reset.reset,
    training_room.JOIN: training_room.join,
    training_room.LEAVE: training_room.leave,
    training_room.REACTIVATE: training_room.reactivate_legacy,
    training_room.REACTIVATE_V2: training_room.reactivate,
}

# An action may legitimately return None. Only this marker permits a read fallback.
UNHANDLED = object()


def dispatch(account, route, body, operation_id):
    """Run an authenticated account action. Resolve retry identity only on demand."""
    if route == coop_coins.ROUTE:
        return coop_coins.exchange(account, body)
    if route == "/festival-pass/redeem-point-rewards":
        return account.redeem_festival_points(body, operation_id())
    if route == "/collection/claim-hero-knowledge-all":
        return account.claim_hero_knowledge(body, operation_id())
    if route == "/user/charge-stamina":
        return account.charge_stamina(body)

    if route == inventory_expansion.ROUTE:
        return inventory_expansion.expand(account, body, operation_id())
    if route in hero_blessing.ROUTES:
        return hero_blessing.bless(account, route, body, operation_id())
    if route in HERO_MUTATION_HANDLERS:
        return HERO_MUTATION_HANDLERS[route](account, body, operation_id())
    if route in HERO_EQUIPMENT_ROUTES:
        return account.change_hero_equipment(body, operation_id(), route)
    if route == PARTY_MEMBER_ROUTE:
        return account.save_party_members(body, operation_id())
    if route == REPRESENTATIVE_CHARACTER_ROUTE:
        return account.select_representative_character(body, operation_id())
    if route == ACCOUNT_NAME_ROUTE:
        return account.change_name(body, operation_id())
    if route == PORTRAIT_FRAME_ROUTE:
        return account.select_portrait_frame(body, operation_id())

    if route == ITEM_EXTRACT_ROUTE:
        return account.extract_items(body, operation_id())
    if route == ITEM_SELL_ROUTE:
        return account.sell_items(body, operation_id())
    if route in ITEM_LOCK_ROUTES:
        return account.change_item_locks(body, operation_id(), route)
    if route in weapon_evolution.ROUTES:
        return weapon_evolution.evolve(account, body, operation_id(), route)
    if route in mystery_evolution.ROUTES:
        return mystery_evolution.compose(account, route, body, operation_id())
    if route == selection_box.ROUTE:
        return selection_box.redeem(account, body, operation_id())
    if route == merch_enhance.ROUTE:
        return merch_enhance.enhance(account, body, operation_id())
    if route == "/item/enhance-weapon":
        return account.enhance_weapon(body, operation_id())
    if route in JEWEL_UPGRADE_ROUTES:
        return account.upgrade_jewel(body, operation_id(), route)
    if route in jewel_socket.ROUTES:
        return jewel_socket.handle(account, body, operation_id(), route)
    if route == "/item/decompose-jewel":
        return account.decompose_jewels(body, operation_id())
    if route in ("/item/change-relic-options/v2", "/item/apply-relic-options"):
        return account.change_or_apply_relic_options(body, operation_id(), route)
    if route == "/item/change-lock-options":
        return account.change_weapon_option_locks(body, operation_id())
    if route == "/item/engrave-weapon":
        return account.engrave_weapon(body, operation_id())
    if route in ("/item/change-options", "/item/apply-options"):
        return account.change_or_apply_weapon_options(body, operation_id(), route)
    if route == "/item/limitbreak-weapon/v2":
        return account.limit_break_weapon(body, operation_id())

    if route == "/user/charge-stamina-by-gem":
        return account.purchase_stamina(body, operation_id())
    if route == village_dispatch.PREPARE:
        return village_dispatch.prepare(account, body, operation_id())
    if route == "/lobby-village/harvest-basecamp":
        return account.harvest_basecamp(body, operation_id())
    if route == "/lobby-village/receive-gift":
        return account.receive_village_gift(body, operation_id())
    if route == "/lobby-village/remove-obstacle":
        return account.remove_village_obstacle(body, operation_id())
    if route == "/user/guardian-mastery-level-up":
        return account.upgrade_guardian_mastery(body, operation_id())
    if route == "/user/reset-guardian-mastery-level":
        return account.reset_guardian_mastery(body, operation_id())
    if route == "/lobby-village/harvest-all":
        return account.harvest_village(body, operation_id())

    if route in ("/preset/delete-preset", tetis_presets.DELETE):
        return account.delete_party_preset(body, operation_id(), route == tetis_presets.DELETE)
    if route == PRESET_REORDER_ROUTE:
        return account.reorder_party_presets(body, operation_id())
    if route in ("/preset/set-presets", tetis_presets.SAVE):
        return account.save_party_preset(body, operation_id(), route == tetis_presets.SAVE)
    if route in colosseum.MUTATIONS:
        return colosseum.save(account, route, body, operation_id())
    if route == "/preset/set-selected-preset":
        return account.select_party_preset(body, operation_id())

    if route in ("/summon/select-character", WEAPON_SUMMON_ROUTE, CHARACTER_ROUTE, WEAPON_ROUTE):
        draw = (
            account.draw_summon_weapons
            if route in (WEAPON_SUMMON_ROUTE, WEAPON_ROUTE)
            else account.draw_summon_characters
        )
        return draw(body, operation_id(), regular=route in (CHARACTER_ROUTE, WEAPON_ROUTE))
    if route in (attendance.ROUTE, attendance.GUILD_ROUTE):
        return (
            account.claim_guild_attendance(body, operation_id())
            if route == attendance.GUILD_ROUTE
            else account.claim_attendance(request=body, operation_id=operation_id())
        )

    return UNHANDLED


def progression(account, route, body, operation_id):
    """Handle ordinary stage and mission actions after story-specific requests."""
    if route == "/stage/start-stage":
        return account.start_stage(body)
    if route == "/stage/start-quest":
        return account.start_quest(body)
    if route == "/stage/progress-quest":
        return account.progress_quest(body)
    if route in STORY_QUEST_ROUTES:
        return handle_story_quest(account, route, body)
    if route == "/stage/pick-stage-coins":
        return account.pick_stage_coins(body)
    if route == "/stage/beat-monsters":
        return account.beat_monsters(body)
    if route == "/stage/pick-stage-item":
        return account.pick_stage_item(body)
    if route == "/stage/open-treasure":
        return account.open_treasure(body)
    if route == "/stage/interact-substage-item":
        return account.interact_substage_item(body)
    if route == classic_coop.LEAVE:
        return account.end_stage(body)
    if route == "/user/mark-tutorial":
        return account.mark_tutorial(body)
    if route == "/user/add-character-experience":
        return account.add_character_experience(body, operation_id())

    if route == "/mission/claim-beginner-all":
        return account.claim_beginner_missions(body)
    if route in ("/mission/claim-challenge-all", "/mission/claim-challenge-all-step"):
        return account.claim_challenge_missions(
            body, operation_id(), route == "/mission/claim-challenge-all-step"
        )
    return UNHANDLED
