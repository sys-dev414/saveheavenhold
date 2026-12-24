# SPDX-License-Identifier: Apache-2.0
"""Equipment definitions, display names and inventory sprites."""

import json
from functools import lru_cache
from io import BytesIO

from guardian_tales.administration.head_hunter_static import SOURCE, VARIANT, active_spec
from guardian_tales.administration.test_item_static import PIN_ID, active_specs
from guardian_tales.inventory.custom_weapons import sprite
from guardian_tales.panel_common.artwork import UI, Atlas

from .equipment import EquipmentDisplay
from .equipment_ribbons import read_completed_books

NAMES = {
    9110264: "Earth Necklace",
    SOURCE: "Head Hunter",
    VARIANT: "Head Hunter Myth",
    PIN_ID: "Rustic but Precious Pin",
}
APPEARANCE_NAMES = {
    "plaguedoctor_sword": "Plague Doctor Sword",
    "mk2_grenade_launcher": "MK.2 Grenade Launcher",
    "fakeguardian_twohandsword": "Fake Guardian Greatsword",
    "staff_bellial_core": "Bellial Core Staff",
    "evil_energy_sword": "Red Energy Saber",
    "evil_energy_sword_blue": "Blue Energy Saber",
}
ICONS = Atlas("spritesheets/items", "items")
CHARACTERS = Atlas("spritesheets/heroes", "characters")
FRAMES = Atlas("spritesheets/portraitframe", "PortraitFrame")
BADGES = Atlas("spritesheets/badge", "Badge")


@lru_cache(maxsize=512)
def inventory_icon(png):
    """Fit inventory artwork to its visible pixels, preserving the original sprite."""
    from PIL import Image

    with Image.open(BytesIO(png)) as sprite:
        bounds = sprite.getchannel("A").getbbox()
        if bounds is None:
            raise FileNotFoundError("Empty inventory sprite")
        if bounds == (0, 0, *sprite.size):
            return png
        output = BytesIO()
        sprite.crop(bounds).save(output, format="PNG")
        return output.getvalue()


class InventoryCatalog:
    def __init__(self, db, references, catalog, thresholds, hero_name_keys, tables, native_specs):
        self.refs = references
        self.specs = native_specs.copy()
        self.equipment = EquipmentDisplay(
            references,
            self.specs,
            catalog,
            thresholds,
            hero_name_keys,
            read_completed_books(db, self.specs, tables, references),
        )
        self.names = self.equipment.names | NAMES
        for encoded in active_specs(db):
            spec = json.loads(encoded)
            self.specs[spec["Id"]] = spec
            self.names[spec["Id"]] = "Rustic but Precious Pin · trial"
        head = active_spec(db, references, body=catalog, items=native_specs.values())
        if head:
            self.specs[VARIANT] = json.loads(head)
        self.has_icons = ICONS.available(references) or UI.available(references)

    def appearance_name(self, key):
        frame = sprite(self.specs.get(key, {})) or str(key)
        return self.names.get(key) or APPEARANCE_NAMES.get(frame) or frame.replace("_", " ").title()

    def icon(self, ident):
        spec = self.specs.get(ident, {})
        sprite = spec.get("SpriteName")
        frame = sprite.get("default") if isinstance(sprite, dict) else None
        if not frame:
            raise FileNotFoundError
        if spec.get("Type") == "portraitframe":
            return FRAMES.read(self.refs, frame=frame)
        if spec.get("Type") == "profilebadge":
            return BADGES.read(self.refs, frame=frame + ".png")
        if spec.get("Type") in ("costume", "supercostume"):
            return inventory_icon(CHARACTERS.read(self.refs, frame=frame))
        try:
            png = ICONS.read(self.refs, frame=frame)
        except FileNotFoundError:
            png = UI.read(self.refs, frame=frame)
        return inventory_icon(png)
