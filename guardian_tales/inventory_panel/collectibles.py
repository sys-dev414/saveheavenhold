# SPDX-License-Identifier: Apache-2.0
"""Unique collectibles in the miscellaneous inventory, grouped by native item type."""

from datetime import datetime, timezone

from guardian_tales.administration.admin_test_items import save_profile
from guardian_tales.content.release import available_in_client
from guardian_tales.core.limits import MAX_REVISION
from guardian_tales.core.validation import integer
from guardian_tales.inventory.item_sell import remove_owned_items
from guardian_tales.rewards.challenges import allocate_reward_item

from .game_save import GameSaveEditor
from .owned_copies import detach_presets, detach_selected


class CollectibleInventory(GameSaveEditor):
    def __init__(self, database, catalog, kinds, key, *, hidden_names=None):
        super().__init__(database)
        self.catalog = catalog
        self.key = key
        self.version = tuple(map(int, catalog.refs.client["version"].split(".")))
        self.specs = {
            i: spec
            for i, spec in catalog.specs.items()
            if spec.get("Type") in kinds
            and (
                spec.get("SortingNumber") != -1
                or (hidden_names and i in hidden_names and spec.get("Name") == hidden_names[i])
            )
        }

    def available(self):
        now = datetime.now(timezone.utc)
        return {
            i
            for i, spec in self.specs.items()
            if spec.get("SortingNumber") != -1 and available_in_client(spec, self.version, now)
        }

    def check_artwork(self, ident, sprite):
        if (self.specs[ident].get("SpriteName") or {}).get("default") != sprite:
            return False
        self.catalog.icon(ident)
        return True

    def hidden_items(self, available, owned=()):
        result = set()
        for ident, sprite in self.reviewed_hidden(available).items():
            # Keep removal available even if a previously installed asset is now missing.
            try:
                if ident in owned or self.check_artwork(ident, sprite):
                    result.add(ident)
            except (OSError, KeyError, ValueError):
                continue
        return result

    def hero_name(self, ident):
        return self.catalog.equipment.hero_names.get(ident, f"Hero {ident}")

    def info(self):
        with self.reader() as db:
            user = self.profile(db)["User"]
        holders = {
            copy: hero["CharacterId"]
            for hero in user["Characters"]
            for copy in self.slots(hero)
            if copy
        }
        # Equipped slots reference individual inventory copies, not catalog IDs.
        owned = {}
        for item in user["ItemMiscs"]:
            ident = item["ItemId"]
            if ident in self.specs:
                owned.setdefault(ident, None)
                if item["Id"] in holders:
                    owned[ident] = holders[item["Id"]]
        entries = []
        available = self.available()
        hidden = self.hidden_items(available, owned)
        for ident in sorted(available | hidden):
            spec = self.specs[ident]
            fallback = spec["Name"].removeprefix("orb_").replace("_", " ").title()
            hero = owned.get(ident)
            entries.append(
                dict(
                    spec=ident,
                    name=self.catalog.names.get(ident) or fallback,
                    owned=ident in owned,
                    hero=hero,
                    heroName=self.hero_name(hero) if hero else None,
                    **({"hidden": True} if ident in hidden else {}),
                    **self.details(spec),
                )
            )
        return {self.key: entries, "version": self.inventory_version(user), **self.status()}

    def apply_locked(self, db, body):
        if not isinstance(body, dict) or body.keys() not in (
            {"version", "specs"},
            {"version", "specs", "hidden"},
        ):
            raise ValueError("Select the missing items to add.")
        ids = body["specs"]
        if not isinstance(ids, list) or not ids or not all(integer(i, minimum=1) for i in ids):
            raise ValueError("Choose a missing item.")
        selected = set(ids)
        available = self.available()
        if "hidden" in body:
            if body["hidden"] is not True or len(ids) != 1:
                raise ValueError("Add one hidden item at a time.")
            available = self.hidden_items(available)
        if len(selected) != len(ids) or not selected <= available:
            raise ValueError("Choose distinct items from the current catalog.")
        profile = self.profile(db)
        user = profile["User"]
        if body["version"] != self.inventory_version(user):
            return 409, {"error": "The inventory changed. Review your selection and try again."}
        kind = self.specs[ids[0]]["Type"]
        missing = {i for i in available if self.specs[i]["Type"] == kind}
        missing.difference_update(item["ItemId"] for item in user["ItemMiscs"])
        if not selected <= missing or (len(ids) > 1 and selected != missing):
            raise ValueError("Choose one missing item or all missing items of one type.")
        if user["Cas"] == MAX_REVISION:
            raise ValueError("The save revision has reached its limit.")
        for ident in ids:
            user["ItemMiscs"].append(allocate_reward_item(user, ident))
        save_profile(db, profile)
        return 200, {"added": len(ids), "version": self.inventory_version(user)}


class HiddenCollectibleRemoval(GameSaveEditor):
    def __init__(self, collection):
        super().__init__(collection.database)
        self.collection = collection

    def apply_locked(self, db, body):
        if (
            not isinstance(body, dict)
            or body.keys() != {"version", "spec"}
            or not integer(body["spec"], minimum=1)
            or body["spec"] not in self.collection.reviewed_hidden(self.collection.available())
        ):
            raise ValueError("Select one hidden item.")
        profile = self.profile(db)
        user = profile["User"]
        if body["version"] != self.inventory_version(user):
            return 409, {"error": "The inventory changed. Review your selection and try again."}
        copies = [row for row in user["ItemMiscs"] if row["ItemId"] == body["spec"]]
        if len(copies) != 1 or not integer(copies[0]["Amount"], 1, 1):
            raise ValueError("Expected exactly one owned copy of this hidden item.")
        ident = copies[0]["Id"]
        detach_presets(db, {ident})
        detach_selected(user["Characters"], {ident})
        remove_owned_items(db, profile, {ident: 1})
        return 200, {"version": self.inventory_version(user)}
