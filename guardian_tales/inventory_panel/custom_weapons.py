# SPDX-License-Identifier: Apache-2.0
"""Clone an owned exclusive with an installed weapon sprite, offline."""

from functools import cached_property

from guardian_tales.administration.admin_test_items import save_profile
from guardian_tales.administration.test_item_static import MAX_GRANTS
from guardian_tales.core.limits import MAX_REVISION
from guardian_tales.core.validation import integer
from guardian_tales.inventory.custom_weapons import (
    TABLE,
    WEAPON_FRAME,
    bindings,
    item_frames,
    sprite,
    variant,
)
from guardian_tales.rewards.challenges import allocate_reward_item

from .catalog import ICONS, inventory_icon
from .equipment_grants import standard_variants
from .game_save import GameSaveEditor
from .weapon_progression import LIMIT_BREAK_TYPES


def extra_looks(native, existing, frames):
    """Reserve costume and existing artwork first, including aliases in the atlas."""
    used = {frames.get(row["frame"]) for row in existing}
    used.update(frames.get(sprite(s)) for s in native.values() if s.get("Type") == "equipcostume")
    weapons = [s for s in native.values() if s.get("Type") == "weapon"]
    # Prefer typed weapons over NPC versions of the same sprite.
    for spec in sorted(reversed(weapons), key=lambda s: s.get("WeaponType") == "custom"):
        kind = spec.get("WeaponType")
        frame = sprite(spec)
        if frame not in frames or frames[frame] in used:
            continue
        if kind == "custom":
            source = "npc"
        elif (
            kind in LIMIT_BREAK_TYPES - {"accessory"}
            and spec.get("SortingNumber") == -1
            and spec.get("Summonable") is False
            and spec.get("Limited") is False
        ):
            source = "hidden"
        else:
            continue
        used.add(frames[frame])
        yield spec["Id"], frame, kind, source

    used.update(frames.get(sprite(s)) for s in native.values())
    for frame, rect in frames.items():
        if rect not in used and WEAPON_FRAME.search(frame):
            used.add(rect)
            # A frame name is a local appearance key only. Never mint an item for it.
            yield frame, frame, "custom", "sprite"


class CustomWeapons(GameSaveEditor):
    def __init__(self, database, catalog, native, grants, hidden):
        super().__init__(database)
        self.grants = grants
        self.catalog = catalog
        self.native = native
        self.hidden = hidden
        self.bases = {}
        self.standard_looks = {}
        regular = {s["Id"]: s for s in standard_variants(native, catalog)}
        seen = set()
        for ident in [*hidden.items, *sorted(regular, reverse=True)]:
            spec = native[ident]
            kind = spec.get("WeaponType")
            frame = sprite(spec)
            if not frame or kind not in LIMIT_BREAK_TYPES - {"accessory"}:
                continue
            if ident in regular and integer(spec.get("ExclusiveCharacterId"), minimum=1):
                self.bases[ident] = frame
            if (kind, frame) in seen:
                continue
            seen.add((kind, frame))
            self.standard_looks[ident] = dict(
                spec=ident,
                kind=kind,
                frame=frame,
                hidden=ident in hidden.items,
                source="hidden" if ident in hidden.items else "regular",
                name=catalog.names.get(ident)
                or spec.get("NameWithoutRarity", spec["Name"]).replace("_", " ").title(),
                **catalog.equipment.catalog_facts(spec),
            )

    @cached_property
    def looks(self):
        looks = self.standard_looks.copy()
        for ident, frame, kind, source in extra_looks(
            self.native, self.standard_looks.values(), item_frames(self.catalog.refs)
        ):
            looks[ident] = dict(
                spec=ident,
                kind=kind,
                source=source,
                frame=frame,
                hidden=True,
                name=self.catalog.appearance_name(ident),
            )
        return looks

    def sprite_icon(self, frame):
        if not isinstance(frame, str) or frame not in self.looks:
            raise FileNotFoundError
        return inventory_icon(ICONS.read(self.catalog.refs, frame=frame))

    def info(self):
        return {"bases": self.bases, "looks": list(self.looks.values())}

    def apply_locked(self, db, body):
        if (
            not isinstance(body, dict)
            or body.keys() != {"id", "look", "mixed", "version"}
            or not integer(body["id"], minimum=1)
            or type(body["look"]) not in (int, str)
            or type(body["mixed"]) is not bool
            or body["look"] not in self.looks
        ):
            raise ValueError("Choose a weapon copy and an available appearance.")
        profile = self.profile(db)
        user = profile["User"]
        if body["version"] != self.inventory_version(user):
            return 409, {"error": "Inventory changed. Choose your weapon again."}
        source = next((w for w in user["ItemWeapons"] if w["Id"] == body["id"]), None)
        if not source or source["ItemId"] not in self.bases or source.get("Amount") != 1:
            raise ValueError("Select an owned, original exclusive weapon.")
        if source["Id"] in self.pending_items(db, "weapon_option_proposals"):
            raise ValueError("Finish the pending option change first.")
        if source.get("JewelSlots") or not self.grants.space_available(user):
            raise ValueError("Use a weapon without jewels and free an equipment slot.")
        base = self.catalog.specs[source["ItemId"]]
        key = body["look"]
        row = self.looks[key]
        frame = row["frame"]
        if isinstance(key, str):
            try:
                self.sprite_icon(key)
            except (OSError, KeyError, ValueError) as error:
                raise ValueError("The installed catalog lacks this artwork.") from error
            kind = "custom"
        else:
            look = self.native[key]
            if (
                look.get("Type") != "weapon"
                or sprite(look) != frame
                or not self.hidden.has_artwork(key)
            ):
                raise ValueError("The installed catalog lacks this artwork.")
            kind = look["WeaponType"]
        if base["WeaponType"] != kind and not body["mixed"]:
            raise ValueError("Enable mixed types to use this appearance.")
        pairs = bindings(db, user)
        if len(pairs) >= MAX_GRANTS or user["Cas"] >= MAX_REVISION:
            raise ValueError("The custom equipment or save limit has been reached.")
        occupied = set(self.catalog.specs) | {
            row["ItemId"]
            for key in ("ItemWeapons", "ItemMiscs", "ItemStackables")
            for row in user[key]
        }
        # Keep the native weapon class prefix and rarity digit, reserving a free family.
        prefix = base["Id"] // 10000 * 10000
        family = next(
            (i for i in range(prefix + 9990, prefix, -10) if occupied.isdisjoint(range(i, i + 10))),
            None,
        )
        if not family:
            raise ValueError("No unused weapon family remains for this type.")
        ident = family + base["Rarity"]
        spec = variant(base, frame, ident)
        if any(s["Name"] == spec["Name"] for s in self.catalog.specs.values()):
            raise ValueError("This custom weapon conflicts with an installed item.")
        item = allocate_reward_item(user, ident)
        user["ItemWeapons"].append(dict(source, Id=item["Id"], ItemId=ident, Locked=True))
        db.execute(
            f"CREATE TABLE IF NOT EXISTS {TABLE} (owner INTEGER, copy INTEGER, "
            "spec INTEGER, base INTEGER, look, PRIMARY KEY(owner, spec))"
        )
        db.execute(
            f"INSERT OR REPLACE INTO {TABLE} VALUES (?,?,?,?,?)",
            (user["Id"], item["Id"], ident, base["Id"], key),
        )
        save_profile(db, profile)
        return 200, {"id": item["Id"], "spec": ident}
