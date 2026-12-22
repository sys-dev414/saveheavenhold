# SPDX-License-Identifier: Apache-2.0
"""Store practice lineups separately from the player's presets and equipment."""

import json
import sqlite3
from bisect import bisect_right
from contextlib import closing
from types import SimpleNamespace
from uuid import uuid4

from guardian_tales.inventory.weapon_enhance import unlocked_weapon_level
from guardian_tales.inventory_panel import relics
from guardian_tales.inventory_panel.equipment_options import legal_levels
from guardian_tales.inventory_panel.hero_grants import STORY_ALTERNATIVES
from guardian_tales.modes import colosseum as game
from guardian_tales.teams.presets import GEAR_FIELDS, current_group


class Changed(ValueError):
    pass


def weapon_family(specs, ident):
    """Evolutions and alternate story choices share their signature weapons."""
    if not ident:
        return None
    origin = specs.get(ident, {}).get("OriginId") or ident
    return next((min(pair) for pair in STORY_ALTERNATIVES if origin in pair), origin)


def hero_info(app, hero):
    info = app.heroes.summary(hero)
    spec = app.heroes.specs.get(hero["CharacterId"], {})
    allowed = spec.get("CompatibleWeapons", {}).get("default", [])
    weapons = [kind for kind in allowed if kind not in ("shield", "accessory")]
    shields = []
    if "shield" in allowed:
        shields = weapons if len(weapons) == 1 else ["onehandsword"]
    return dict(
        info,
        weapons=weapons,
        shields=shields,
        role=spec.get("CoopClass"),
        weaponFamily=weapon_family(app.heroes.specs, hero["CharacterId"]),
    )


def slot_type(spec):
    kind = spec.get("Type")
    if kind == "weapon":
        return spec.get("WeaponType")
    if kind in ("merch", "relic", "orb"):
        return kind
    return None


def effect_value(row, effect):
    return round(effect["base"] + effect["step"] * row["Level"], 6)


def effect_text(rows, effects):
    parts = []
    for row in rows or []:
        effect = effects.get(row["OptionId"])
        if effect:
            value = effect_value(row, effect)
            parts.append(f"{effect['name']} +{value:g}{effect['unit']}")
    return parts


def item_info(app, item):
    ident = item["ItemId"]
    spec = app.catalog.specs.get(ident, {})
    kind = slot_type(spec)
    if not kind:
        return None
    facts = []
    extra = {}
    if kind == "orb":
        bonuses = app.cards.bonuses.get(ident, [])
        facts = [f"{b['name']} {b['value']}" for b in bonuses]
        extra["bonuses"] = [b["name"] for b in bonuses]
    elif kind == "relic":
        options = item.get("RelicOptions") or []
        facts = effect_text(options, app.relics.effects)
        extra["family"] = app.relics.specs[ident]["family"]
        extra["pvpDamage"] = max(
            (
                effect_value(row, effect)
                for row in options
                if row.get("OptionSource") == relics.OPTION_SOURCES["bonus"]
                and (effect := app.relics.effects.get(row["OptionId"]))
                and effect["name"] == relics.EFFECTS["relic_pvp_damage_boost"][0]
            ),
            default=0,
        )
    elif kind == "merch":
        if app.merch.thresholds:
            level = bisect_right(
                app.merch.thresholds[spec["OriginRarity"]], item.get("Experience", 0)
            )
            facts.append(f"Lv. {level}")
    else:
        level = app.catalog.equipment.facts(item, spec, ())["level"]
        if level:
            extra["level"] = level
            facts.append(f"Lv. {level}")
        facts.extend(effect_text(item.get("Options"), app.equipment.effects))
    return dict(
        id=item["Id"],
        spec=ident,
        kind=kind,
        grade=spec.get("OriginRarity"),
        exclusiveFor=weapon_family(app.heroes.specs, spec.get("ExclusiveCharacterId")),
        name=app.catalog.names.get(ident) or spec.get("Name", str(ident)),
        stars=spec.get("Rarity", spec.get("OriginRarity", 0)) + 1,
        detail=" · ".join(facts),
        **extra,
    )


def public_library(library, profile):
    teams = [
        {
            **{k: v for k, v in team.items() if k not in ("upgrades", "items")},
            "available": game.available_team(team, profile),
        }
        for team in library["teams"]
    ]
    return dict(
        teams=teams,
        slots=library["slots"],
        version=f"{profile['User']['Id']}:{library['revision']}",
    )


def state(app):
    with app.heroes.reader() as db:
        profile = app.heroes.profile(db)
        user = profile["User"]
        library = game.practice_library(db, user["Id"])
        account = SimpleNamespace(db=db, references=app.catalog.refs)
        formations = game.attack_formations(account, profile)
        presets = []
        for preset in current_group(db, allow_fresh=True)["Presets"]:
            ident = preset.get("Id", 0)
            if not 600 <= ident < 600 + game.COLOSSEUM_PRESET_COUNT or not preset.get("Characters"):
                continue
            positions = formations.get(str(ident), {}).get("Positions")
            members = [member for member in preset["Characters"] if member]
            if not game.valid_positions(positions, len(members)):
                positions = list(game.DEFAULT_POSITIONS)
            presets.append(
                dict(
                    id=ident,
                    name=preset.get("Name"),
                    order=preset.get("Order", 0),
                    members=members,
                    positions=positions[: len(members)],
                )
            )
        defense, enabled = game.defense_state(account, profile)
        if enabled and defense:
            members = defense["Preset"]["Characters"]
            presets.append(
                dict(
                    id=0,
                    name="My defense",
                    order=-1,
                    members=members,
                    positions=defense["Formation"]["Positions"][: len(members)],
                )
            )
    return dict(
        **public_library(library, profile),
        presets=sorted(presets, key=lambda p: p["order"]),
        selected=user.get("SelectedPresetId", {}).get("ColosseumAttack"),
        heroes=[hero_info(app, h) for h in user["Characters"]],
        items=[
            info
            for k in ("ItemWeapons", "ItemMiscs")
            for item in user[k]
            if (info := item_info(app, item))
        ],
    )


def max_stats(app, user, item, spec):
    """Preserve the variant, engraving and option types. Only upgrade the virtual copy."""
    progression = app.equipment.progression
    choices = progression.choices(item, spec, unlocked_weapon_level(user))
    changes = {}
    if choices:
        breaks = choices["maxBreaks"]
        cap = choices.get("levels", {}).get("byBreaks", {}).get(breaks)
        if cap:
            changes.update(
                LimitBreaks=breaks,
                Experience=max(item["Experience"], progression.thresholds[cap - 2]),
            )
    rules = app.equipment.specs.get(item["ItemId"])
    options = item.get("Options") or []
    if options and rules and legal_levels(rules, {r["OptionId"]: r["Level"] for r in options}):
        changes["Options"] = [
            dict(r, Level=rules["options"][r["OptionId"]]["high"]) for r in options
        ]
    return changes


def build_team(app, profile, draft, key):
    if not isinstance(draft, dict) or set(draft) != {
        "name",
        "members",
        "positions",
        "maxWeapons",
        "maxAccessories",
    }:
        raise ValueError("Invalid defense.")
    name = draft["name"]
    if not isinstance(name, str) or not name.strip() or len(name) > 32 or not name.isprintable():
        raise ValueError("Name your defense using up to 32 characters.")
    if any(type(draft[k]) is not bool for k in ("maxWeapons", "maxAccessories")):
        raise ValueError("Invalid upgrade selection.")
    members = draft["members"]
    if not isinstance(members, list) or not all(
        isinstance(m, dict) and set(m) <= {"Id", *GEAR_FIELDS} for m in members
    ):
        raise ValueError("Choose your defenders.")
    game.validate_members(profile, members)
    if not game.valid_positions(draft["positions"], len(members)) or len(draft["positions"]) != len(
        members
    ):
        raise ValueError("Place each defender on a different cell.")
    user = profile["User"]
    heroes = {h["Id"]: h for h in user["Characters"]}
    inventory = {item["Id"]: item for k in ("ItemWeapons", "ItemMiscs") for item in user[k]}
    upgrades = {}
    items = {}
    for member in members:
        hero = hero_info(app, heroes[member["Id"]])
        allowed = {
            "Weapon1": hero["weapons"],
            "Weapon2": [],
            "Orb1": ["orb"],
            "Orb2": ["orb"],
            "Accessory": ["accessory"],
            "Relic": ["relic"],
            "Merch": ["merch"],
        }
        for field in GEAR_FIELDS:
            ident = member.get(field)
            if not ident:
                continue
            item = inventory[ident]
            spec = app.catalog.specs.get(item["ItemId"], {})
            kind = slot_type(spec)
            if kind not in allowed[field]:
                raise ValueError(f"Check {hero['name']}'s {field} slot.")
            if field == "Weapon1" and kind in hero["shields"]:
                allowed["Weapon2"] = ["shield"]
            if str(ident) in items:
                raise ValueError("Each item copy can only be used once per defense.")
            items[str(ident)] = item["ItemId"]
            if (draft["maxWeapons"] and field in ("Weapon1", "Weapon2")) or (
                draft["maxAccessories"] and field == "Accessory"
            ):
                upgrades[str(ident)] = max_stats(app, user, item, spec)
    return dict(draft, id=key, name=name.strip(), items=items, upgrades=upgrades)


def change(app, db, body):
    profile = app.heroes.profile(db)
    owner = profile["User"]["Id"]
    library = game.practice_library(db, owner)
    if not isinstance(body, dict) or body.get("version") != f"{owner}:{library['revision']}":
        raise Changed("Defenses changed. Reload before editing.")
    teams = library["teams"]
    slots = library["slots"]
    key = body.get("id")
    target = next((t for t in teams if t["id"] == key), None)
    if key is not None and not target:
        raise ValueError("Choose a saved defense.")
    action = body.get("action")
    if action == "save":
        key = key or uuid4().hex
        team = build_team(app, profile, body.get("draft"), key)
        if target:
            teams[teams.index(target)] = team
        else:
            teams.append(team)
    elif action == "delete" and target:
        teams.remove(target)
        library["slots"] = [None if s == key else s for s in slots]
    elif action == "assign" and type(body.get("slot")) is int and 0 <= body["slot"] < len(slots):
        if target and not game.available_team(target, profile):
            raise ValueError("Replace missing heroes or gear before using this defense.")
        slots[body["slot"]] = key
    elif action == "reset":
        library["slots"] = [None] * game.OPPONENT_SLOTS
    else:
        raise ValueError("Invalid practice action.")
    library["revision"] += 1
    db.execute(
        "CREATE TABLE IF NOT EXISTS colosseum_practice (owner INTEGER PRIMARY KEY, value TEXT NOT NULL)"
    )
    db.execute(
        "INSERT OR REPLACE INTO colosseum_practice VALUES (?,?)", (owner, json.dumps(library))
    )
    return dict(**public_library(library, profile), id=key)


def apply(app, body):
    # This transaction never writes game-owned tables, even when the game is connected.
    with closing(sqlite3.connect(app.database.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return 200, change(app, db, body)
