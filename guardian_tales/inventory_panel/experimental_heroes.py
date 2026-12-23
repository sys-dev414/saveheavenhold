# SPDX-License-Identifier: Apache-2.0
"""Opt-in roster edits for the special characters tried on a local save."""

import json
from collections import Counter

from guardian_tales.accounts.snapshots import preserved_read
from guardian_tales.administration.admin_test_items import save_profile
from guardian_tales.core.limits import MAX_REVISION
from guardian_tales.core.validation import integer
from guardian_tales.heroes import experimental_static
from guardian_tales.heroes.characters import new_character
from guardian_tales.heroes.hero_equipment import (
    COSTUME_WEAPON_TYPES,
    set_equipment_slots,
    validate_item,
)
from guardian_tales.inventory.item_sell import gear_slots

from .equipment_grants import HIDDEN_EQUIPMENT
from .experimental_presets import linked_presets
from .hero_grants import HeroGrants

# The client uses placeholder display names. Match the actual form before offering it.
KNIGHT_ZACO = 284
SPECIAL_FORMS = {
    **{i: (name, 0, label) for i, (_, name, label) in experimental_static.FAMILIES.items()},
    KNIGHT_ZACO: ("knight_zaco_5", 4, "Knight Zaco"),
    287: ("slime_knight", 1, "Slime Knight"),
    288: ("succubus_researcher_escort", 4, "Succubus Researcher"),
    295: ("super_gnome", 1, "Super Gnome"),
    experimental_static.PORTRAIT: ("npc_portrait", 0, "Boss Portrait"),
    experimental_static.FINAL: ("mystery_cyborg_5", 4, "Mystery Cyborg"),
}


def experimental_name(spec):
    form = SPECIAL_FORMS.get(spec.get("Id"))
    if form and spec.get("removal_only"):
        return form[2]
    if spec.get("Id") == experimental_static.PORTRAIT:
        return form[2] if experimental_static.matches_portrait(spec) else None
    if spec.get("Id") == experimental_static.FINAL:
        return form[2] if experimental_static.matches_cyborg(spec) else None
    if (
        form
        and (spec.get("Name"), spec.get("Rank")) == form[:2]
        and spec.get("OriginId") == spec["Id"]
        and spec.get("Playable") is True
        and spec.get("SummonCategory") == "None"
        and spec.get("SortingNumber") == -1
        and spec.get("EvolveTo") == 0
    ):
        return form[2]
    return None


def assignments(db, profile):
    user = profile["User"]
    reasons = {user.get("RepresentativeCharacterId"): "Choose another representative hero first."}
    for slot in user.get("TrainingSlots", {}).values():
        reasons[slot.get("CharacterId")] = "Remove this hero from the Training Room first."

    def check_party(party, source):
        for member in (party or {}).get("Characters") or []:
            ident = member.get("Id") if isinstance(member, dict) else member
            reasons.setdefault(ident, f"Remove this hero from {source} first.")

    check_party(user.get("Party"), "the active party")
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    def current(table, fallback):
        if table in tables:
            row = db.execute(f"SELECT value FROM {table} WHERE id=1").fetchone()
            if row:
                return json.loads(row[0])
        return fallback or {}

    defense = current("colosseum_defense", profile.get("UserColosseum", {}).get("DefensePartyInfo"))
    check_party(defense.get("Preset"), "Colosseum defense")
    village = preserved_read(db, "/lobby-village/enter") or {}
    state = current("village_state", village.get("UserLobbyVillage"))
    for building in state.get("Buildings", []):
        for ident in building.get("DeployHeroes") or []:
            reasons.setdefault(ident, "Unassign this hero from their Heavenhold building first.")
    for party in state.get("BaseCampParties", []):
        check_party(party, "Base Camp")
    legacy = preserved_read(db, "/heavenhold/enter") or {}
    for party in current("legacy_heavenhold_state", legacy.get("UserHeavenHold")).get(
        "Parties", []
    ):
        check_party(party, "Legacy Base Camp")
    return reasons


def main_types(spec, hero):
    spec = experimental_static.playable_portrait(spec)
    compatible = (spec.get("CompatibleWeapons") or {}).get("default") or []
    # Never clear a second slot to make room for a different weapon.
    return [
        kind
        for kind in compatible
        if kind in COSTUME_WEAPON_TYPES.values()
        and kind != "shield"
        and (not hero.get("Weapon2") or kind == "onehandsword")
    ]


def shield_slot(spec, hero, copies):
    """Allow shield removal even if a saved loadout no longer has a valid sword."""
    if spec["Id"] != KNIGHT_ZACO:
        return None
    compatible = (spec.get("CompatibleWeapons") or {}).get("default") or []
    supported = "shield" in compatible and "onehandsword" in compatible
    if not supported and not hero.get("Weapon2"):
        return None
    sword = any(
        w["id"] == hero.get("Weapon1") and w["owner"] == hero["Id"] and w["kind"] == "onehandsword"
        for w in copies
    )
    return {"current": hero.get("Weapon2"), "enabled": supported and sword}


def combat_stat(spec):
    if spec["WeaponType"] == "shield":
        defense = spec.get("Defense")
        return type(defense) in (int, float) and defense > 0
    return any(k.endswith("Damage") and type(v) in (int, float) and v > 0 for k, v in spec.items())


def weapons(editor, db, user):
    """Only offer copies held in their correct slot, with an unambiguous owner."""
    catalog = editor.catalog
    pending = editor.pending_items(db, "weapon_option_proposals")
    training = {slot.get("ItemId") for slot in user.get("TrainingSlots", {}).values()}
    owners = {
        (slot, h[slot]): h
        for h in user["Characters"]
        for slot in ("Weapon1", "Weapon2")
        if h.get(slot)
    }
    refs = Counter(row[field] for row, field in gear_slots(user["Characters"]))
    ids = Counter(
        row["Id"]
        for key in ("ItemWeapons", "ItemMiscs", "ItemStackables")
        for row in user.get(key, [])
    )
    for item in user.get("ItemWeapons", []):
        ident, key = item["Id"], item["ItemId"]
        spec = catalog.specs.get(key, {})
        shield = spec.get("WeaponType") == "shield"
        owner = owners.get(("Weapon2" if shield else "Weapon1", ident))
        if (
            not integer(ident, minimum=1)
            or ids[ident] != 1
            or not integer(item.get("Amount"), 1, 1)
            or spec.get("Type") != "weapon"
            or spec.get("WeaponType") not in COSTUME_WEAPON_TYPES.values()
            or refs[ident] != int(owner is not None)
        ):
            continue
        hidden = spec.get("SortingNumber") == -1
        usable = (
            ident not in pending
            and (
                not hidden
                or (key in HIDDEN_EQUIPMENT and HIDDEN_EQUIPMENT[key] == spec.get("Name"))
            )
            and combat_stat(spec)
        )
        if not usable and not owner:
            continue
        facts = catalog.equipment.facts(item, spec, training)
        yield dict(
            id=ident,
            spec=key,
            kind=spec["WeaponType"],
            name=catalog.names.get(key)
            or spec.get("NameWithoutRarity", f"Item {key}").replace("_", " ").title(),
            level=facts["level"],
            stars=facts["stars"],
            hidden=hidden,
            owner=owner["Id"] if owner else None,
            wearer=editor.summary(owner)["name"] if owner else None,
            selectable=usable and (shield or not owner or not owner.get("Weapon2")),
        )


def change_weapon(editor, db, profile, hero, body):
    user = profile["User"]
    action = body["action"]
    shield = body.get("slot") == "shield"
    field = "Weapon2" if shield else "Weapon1"
    spec = editor.specs[hero["CharacterId"]]
    copies = list(weapons(editor, db, user)) if action == "equip" else []
    if shield:
        slot = shield_slot(spec, hero, copies)
        if not slot or (action == "equip" and not slot["enabled"]):
            raise ValueError("Knight Zaco needs a one-handed sword to equip a shield.")
        allowed = ["shield"]
    else:
        if action == "unequip" and hero.get("Weapon2"):
            raise ValueError("Unequip the shield first.")
        allowed = main_types(spec, hero)
    if body.get("current") != hero.get(field) or (
        body.get("current") is not None and not integer(body["current"])
    ):
        return 409, {"error": "The equipped weapon changed. Reload the roster."}
    weapon = None
    if action == "equip":
        weapon, source = body["weapon"], body["fromHero"]
        if (
            not integer(weapon, minimum=1)
            or not integer(body["item"], minimum=1)
            or (source is not None and not integer(source, minimum=1))
            or weapon == hero.get(field)
        ):
            raise ValueError("Select another owned weapon.")
        selected = next((w for w in copies if w["id"] == weapon), None)
        if (
            not selected
            or not selected["selectable"]
            or selected["spec"] != body["item"]
            or selected["kind"] not in allowed
        ):
            raise ValueError("Choose an available, compatible weapon.")
        if selected["owner"] != source:
            return 409, {"error": "The weapon owner changed. Review the transfer."}
        item = next(row for row in user["ItemWeapons"] if row["Id"] == weapon)
        validate_item(field, item, "ItemWeapons", editor.catalog.specs[item["ItemId"]], spec)
    elif not hero.get(field):
        raise ValueError("This hero has no weapon equipped.")
    if user["Cas"] == MAX_REVISION:
        raise ValueError("The save has reached its revision limit.")
    set_equipment_slots(user["Characters"], hero, {field: weapon})
    save_profile(db, profile)
    return 200, {"id": hero["Id"], "weapon": weapon}


class ExperimentalHeroes(HeroGrants):
    def info(self):
        with self.reader() as db:
            profile = self.profile(db)
            user = profile["User"]
            origins = self.owned_origins(user)
            owned = {hero["CharacterId"]: hero for hero in user["Characters"]}
            targets = {
                h["Id"] for i, h in owned.items() if experimental_name(self.editor.specs.get(i, {}))
            }
            blocked = assignments(db, profile) if targets else {}
            links = linked_presets(db, profile, targets) if targets else []
            copies = list(weapons(self.editor, db, user))
            heroes = []
            for spec in SPECIAL_FORMS:
                unavailable = self.editor.specs.get(spec, {}).get("removal_only", False)
                if unavailable and spec not in owned:
                    continue
                if (
                    spec == experimental_static.PORTRAIT
                    and spec not in owned
                    and not self.editor.portrait_supported
                ):
                    continue
                if (
                    spec == experimental_static.FINAL
                    and spec not in owned
                    and (not self.editor.cyborg_supported or experimental_static.ORIGIN in origins)
                ):
                    continue
                if experimental_name(self.editor.specs.get(spec, {})):
                    hero = owned.get(spec) or new_character(spec, spec)
                    reason = blocked.get(hero["Id"]) if spec in owned else None
                    heroes.append(
                        dict(
                            self.editor.summary(hero),
                            owned=spec in owned,
                            removalOnly=unavailable,
                            blocked=reason,
                            presets=[
                                link
                                for link in links
                                if spec in owned and hero["Id"] in link["members"]
                            ],
                            weapon=hero.get("Weapon1"),
                            shield=shield_slot(self.editor.specs[spec], hero, copies),
                            types=main_types(self.editor.specs[spec], hero),
                        )
                    )
            return {
                "heroes": heroes,
                "weapons": copies,
                "version": self.inventory_version(user),
                **self.status(),
            }

    def remove(self, db, profile, body, heroes):
        user = profile["User"]
        ids = {h["Id"] for h in heroes}
        if not ids or len(ids) >= len(user["Characters"]):
            raise ValueError("Select an experimental hero and keep at least one other hero.")
        if user["Cas"] == MAX_REVISION:
            raise ValueError("The save has reached its revision limit.")
        blocked = assignments(db, profile)
        for hero in heroes:
            if hero["Id"] in blocked:
                raise ValueError(blocked[hero["Id"]])

        links = linked_presets(db, profile, ids)
        if links and "presets" not in body:
            raise ValueError(f"Confirm deletion of {links[0]['label']} first.")
        if body.get("presets", []) != sorted(link["token"] for link in links):
            return 409, {"error": "Linked presets changed. Review the removal again."}
        if links:
            linked_presets(db, profile, ids, delete=True)
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='free_awakening_nodes'"
        ).fetchone():
            db.executemany("DELETE FROM free_awakening_nodes WHERE hero=?", [(i,) for i in ids])
        # Gear stays in the inventory and copy IDs are never recycled.
        user["Characters"] = [h for h in user["Characters"] if h["Id"] not in ids]
        save_profile(db, profile)
        if body["action"] == "remove":
            return 200, {"removed": body["id"], "spec": body["spec"]}
        return 200, {"removed": sorted(ids), "deletedPresets": len(links)}

    def apply_locked(self, db, body):
        if not isinstance(body, dict):
            raise ValueError("Select an experimental hero.")
        action = body.get("action")
        if action in ("remove_all", "remove_bosses"):
            if (
                body.keys() != {"action", "version", "ids", "presets"}
                or not isinstance(body["ids"], list)
                or not all(integer(i, minimum=1) for i in body["ids"])
            ):
                raise ValueError("Confirm the complete experimental roster.")
        else:
            if (
                action not in ("add", "remove", "equip", "unequip")
                or not integer(body.get("spec"), minimum=1)
                or not experimental_name(self.editor.specs.get(body["spec"], {}))
            ):
                raise ValueError("Select an experimental hero.")
            keys = {"action", "version", "spec"}
            if action != "add":
                keys.add("id")
            if action == "remove" and "presets" in body:
                keys.add("presets")
            if action in ("equip", "unequip"):
                keys.add("current")
                if body.get("slot") == "shield":
                    keys.add("slot")
            if action == "equip":
                keys.update(("weapon", "item", "fromHero"))
            if body.keys() != keys or (action != "add" and not integer(body["id"], minimum=1)):
                raise ValueError("Invalid experimental hero selection.")
        profile = self.profile(db)
        user = profile["User"]
        if body["version"] != self.inventory_version(user):
            return 409, {"error": "The roster has changed."}
        origins = self.owned_origins(user)
        if action in ("remove_all", "remove_bosses"):
            heroes = [
                h
                for h in user["Characters"]
                if experimental_name(self.editor.specs.get(h["CharacterId"], {}))
                and (action == "remove_all" or h["CharacterId"] in experimental_static.BOSSES)
            ]
            if body["ids"] != sorted(h["Id"] for h in heroes):
                return 409, {"error": "The experimental roster changed."}
            return self.remove(db, profile, body, heroes)
        spec = body["spec"]
        if action != "remove" and self.editor.specs[spec].get("removal_only"):
            raise ValueError("This catalog only supports removing this boss.")
        if action == "add":
            if spec == experimental_static.PORTRAIT and not self.editor.portrait_supported:
                raise ValueError("This catalog does not support Boss Portrait.")
            if spec == experimental_static.FINAL and not self.editor.cyborg_supported:
                raise ValueError("This catalog does not support Mystery Cyborg.")
            if self.editor.specs[spec]["OriginId"] in origins:
                raise ValueError("This hero is already in the roster.")
            return self.recruit(db, profile, spec)

        roster = user["Characters"]
        hero = next((h for h in roster if h["Id"] == body["id"]), None)
        if not hero or hero["CharacterId"] != spec:
            raise ValueError("Select an owned experimental hero.")
        if action in ("equip", "unequip"):
            return change_weapon(self.editor, db, profile, hero, body)
        return self.remove(db, profile, body, [hero])
