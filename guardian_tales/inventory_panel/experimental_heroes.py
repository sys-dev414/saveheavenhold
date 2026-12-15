# SPDX-License-Identifier: Apache-2.0
"""Opt-in roster edits for the four special characters tried on a local save."""

import json

from guardian_tales.accounts.snapshots import PRESET_OVERLAYS, preserved_read
from guardian_tales.administration.admin_test_items import save_profile
from guardian_tales.heroes.characters import new_character
from guardian_tales.modes.expedition.coop_presets import ROLES
from guardian_tales.settlement.village import MAX_REVISION, integer

from .hero_grants import HeroGrants

# The client uses placeholder display names. Match the actual form before offering it.
SPECIAL_FORMS = {
    284: ("knight_zaco_5", 4, "Knight Zaco"),
    287: ("slime_knight", 1, "Slime Knight"),
    288: ("succubus_researcher_escort", 4, "Succubus Researcher"),
    295: ("super_gnome", 1, "Super Gnome"),
}


def experimental_name(spec):
    form = SPECIAL_FORMS.get(spec.get("Id"))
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

    # Fresh saves can have local preset tables without a captured startup response.
    presets = preserved_read(db, "/preset/get-presets") or {}
    for table, key in PRESET_OVERLAYS:
        group = current(table, presets.get(key))
        if key == "CoopExpeditionSlots":
            for slot in group.values():
                check_party({"Characters": [slot.get(role) for role in ROLES]}, "Co-op Expedition")
            continue
        for preset in group.get("Presets", []):
            for party in preset.get("Parties", [preset]):
                name = preset.get("Name") or "preset"
                check_party(party, f"{name} (#{preset.get('Id')})")
    for party in profile.get("UserPartyPreset", {}).get("Presets", []):
        check_party(party, "the saved party presets")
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


class ExperimentalHeroes(HeroGrants):
    def info(self):
        with self.reader() as db:
            profile = self.profile(db)
            user = profile["User"]
            self.owned_origins(user)
            owned = {hero["CharacterId"]: hero for hero in user["Characters"]}
            blocked = assignments(db, profile) if owned.keys() & SPECIAL_FORMS.keys() else {}
            heroes = []
            for spec in SPECIAL_FORMS:
                if experimental_name(self.editor.specs.get(spec, {})):
                    hero = owned.get(spec) or new_character(spec, spec)
                    reason = blocked.get(hero["Id"]) if spec in owned else None
                    heroes.append(
                        dict(self.editor.summary(hero), owned=spec in owned, blocked=reason)
                    )
            return {"heroes": heroes, "version": self.inventory_version(user), **self.status()}

    def apply_locked(self, db, body):
        if (
            not isinstance(body, dict)
            or body.get("action") not in ("add", "remove")
            or not integer(body.get("spec"), minimum=1)
            or not experimental_name(self.editor.specs.get(body["spec"], {}))
        ):
            raise ValueError("Select an experimental hero.")
        remove = body["action"] == "remove"
        keys = {"action", "version", "spec"}
        if remove:
            keys.add("id")
        if body.keys() != keys or (remove and not integer(body["id"], minimum=1)):
            raise ValueError("Invalid experimental hero selection.")
        profile = self.profile(db)
        user = profile["User"]
        if body["version"] != self.inventory_version(user):
            return 409, {"error": "The roster has changed."}
        origins = self.owned_origins(user)
        spec = body["spec"]
        if not remove:
            if spec in origins:
                raise ValueError("This hero is already in the roster.")
            return self.recruit(db, profile, spec)

        roster = user["Characters"]
        hero = next((h for h in roster if h["Id"] == body["id"]), None)
        if not hero or hero["CharacterId"] != spec or len(roster) == 1:
            raise ValueError("Select an owned experimental hero and keep at least one other hero.")
        if user["Cas"] == MAX_REVISION:
            raise ValueError("The save has reached its revision limit.")
        reason = assignments(db, profile).get(hero["Id"])
        if reason:
            raise ValueError(reason)
        # Gear belongs to the inventory. Drop only the hero, never recycle its copy ID.
        roster.remove(hero)
        save_profile(db, profile)
        return 200, {"removed": hero["Id"], "spec": spec}
