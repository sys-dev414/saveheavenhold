# SPDX-License-Identifier: Apache-2.0
"""Separate regular and experimental equipment grants from the installed client catalog."""

import json
from datetime import datetime, timezone

from guardian_tales.content.regions import regional_value, service_for
from guardian_tales.content.release import available_in_client, client_version
from guardian_tales.core.validation import integer

from .catalog_grants import CatalogGrants
from .equipment_options import roll_new_options
from .equipment_ribbons import equipment_ribbons
from .stack_quantities import HAMMERS
from .weapon_progression import LIMIT_BREAK_TYPES


def grantable_edition(spec):
    if spec.get("Limited") is True:
        return integer(spec.get("CollaborationId"), minimum=1)
    return spec.get("Limited") is False


def standard_variants(native, catalog):
    version = client_version(catalog.refs)
    service = service_for(catalog.refs)
    now = datetime.now(timezone.utc)
    for origin in native.values():
        grade = origin.get("OriginRarity")
        if (
            origin.get("Type") != "weapon"
            or origin.get("WeaponType") not in LIMIT_BREAK_TYPES
            or not integer(grade, 4)
            or origin.get("Rarity") != grade
            or not (origin.get("Summonable") is True or integer(origin.get("SortingNumber")))
        ):
            continue
        # Only follow explicit regional evolutions of an eligible player item.
        spec = origin
        for rarity in range(grade, 6):
            if (
                not spec
                or spec.get("Type") != "weapon"
                or spec.get("WeaponType") != origin["WeaponType"]
                or spec.get("OriginRarity") != grade
                or spec.get("NameWithoutRarity") != origin.get("NameWithoutRarity")
                or spec.get("Rarity") != rarity
                or not grantable_edition(spec)
                or spec.get("SortingNumber") == -1
                or not available_in_client(spec, version, now, service)
                or spec != catalog.specs.get(spec["Id"])
            ):
                break
            yield spec
            link = spec.get("EvolveTo") or {}
            spec = native.get(regional_value(link, service))


def equipment_space_available(user, base_capacity, hammers):
    adjustment = user.get("InvenLimitAdj", 0)
    if not integer(base_capacity, minimum=1) or not integer(adjustment):
        return False
    hammer_slots = sum(
        row["ItemId"] in hammers and row["Amount"] > 0 for row in user["ItemStackables"]
    )
    return len(user["ItemWeapons"]) + hammer_slots < base_capacity + adjustment


class EquipmentGrants(CatalogGrants):
    inventory = "ItemWeapons"
    variants = staticmethod(standard_variants)

    def __init__(self, database, catalog, native_specs, tables, rules):
        super().__init__(database)
        self.rules = rules
        self.items = {}
        self.hammers = {i for i, s in catalog.specs.items() if s.get("Type") in HAMMERS}
        constants = json.loads(tables["constants"][1]) if "constants" in tables else {}
        self.base_capacity = constants.get("DefaultInventoryLimit")
        for spec in self.variants(native_specs, catalog):
            ident = spec["Id"]
            if rules.get(ident) is None and not (
                spec.get("MinOptions") == spec.get("MaxOptions") == 0 and not spec.get("Options")
            ):
                continue
            self.items[ident] = {
                "spec": ident,
                "kind": spec["WeaponType"],
                "collaborationId": spec.get("CollaborationId"),
                "ribbons": equipment_ribbons({}, spec, ()),
                **catalog.equipment.catalog_facts(spec),
                "name": catalog.names.get(ident)
                or (spec.get("NameWithoutRarity") or spec["Name"]).replace("_", " ").title(),
            }

    def space_available(self, user):
        return equipment_space_available(user, self.base_capacity, self.hammers)

    def initialize_copy(self, item):
        rules = self.rules.get(item["ItemId"])
        if rules:
            item["Options"] = roll_new_options(rules)


# Only the reviewed Global 3.58 variants. Unlisted tutorial, NPC and future gear stays out.
HIDDEN_EQUIPMENT = {
    9010110: "master_sword_normal",
    9010120: "legend_sword_normal",
    9010130: "basic_sword_normal",
    9010273: "magma_sword_legend",
    9010274: "magma_sword_epic",
    9019024: "xmas_pickaxe_bronze_epic",
    9019034: "xmas_pickaxe_silver_epic",
    9019044: "xmas_pickaxe_gold_epic",
    9020060: "wing_sword_normal",
    9020223: "lava_twohand_sword_legend",
    9020224: "lava_twohand_sword_epic",
    9020403: "cwp_viking_legend",
    9020404: "cwp_viking_epic",
    9030090: "laser_cannon_normal",
    9060051: "frost_crystal_staff_rare",
    9060052: "frost_crystal_staff_unique",
    9060053: "frost_crystal_staff_legend",
    9060062: "icy_crown_staff_unique",
    9060063: "icy_crown_staff_legend",
    9060064: "icy_crown_staff_epic",
    9060103: "blizzard_wing_staff_legend",
    9060104: "blizzard_wing_staff_epic",
    9060110: "druid_staff_normal",
    9060111: "druid_staff_rare",
    9060112: "druid_staff_unique",
    9060213: "flame_blessing_staff_legend",
    9060214: "flame_blessing_staff_epic",
    9060270: "foxfire_staff_normal",
    9060271: "foxfire_staff_rare",
    9060272: "foxfire_staff_unique",
    9070183: "dark_dragon_claw_gauntlet_legend",
    9070184: "dark_dragon_claw_gauntlet_epic",
    9080110: "basic_shield_normal",
    9080183: "boss_invader_shield_legend",
    9080184: "boss_invader_shield_epic",
    9089044: "beer_2_epic",
    9100233: "harvester_claw_legend",
    9100234: "harvester_claw_epic",
    9110213: "gladiator_necklace_accessory_legend",
    9110214: "gladiator_necklace_accessory_epic",
}


class HiddenEquipmentGrants(EquipmentGrants):
    unique = True

    @staticmethod
    def variants(native, catalog):
        for ident, name in HIDDEN_EQUIPMENT.items():
            spec = native.get(ident)
            if (
                spec
                and spec.get("Name") == name
                and spec.get("Type") == "weapon"
                and spec.get("WeaponType") in LIMIT_BREAK_TYPES
                and spec.get("SortingNumber") == -1
                and spec.get("Summonable") is False
                and spec.get("Limited") is False
                and spec == catalog.specs.get(ident)
            ):
                yield spec

    def __init__(self, database, catalog, native_specs, tables, rules):
        super().__init__(database, catalog, native_specs, tables, rules)
        self.catalog = catalog
        self.artwork = set()
        for ident, entry in self.items.items():
            spec = native_specs[ident]
            entry["stats"] = {
                key: round(value, 2)
                for key, value in spec.items()
                if (key.endswith("Damage") or key == "Defense")
                and isinstance(value, (int, float))
                and value > 0
            }
            entry["skill"] = spec.get("SuperBattleAction")

    def has_artwork(self, ident):
        if ident not in self.artwork:
            try:
                self.catalog.icon(ident)
            except (OSError, KeyError, ValueError):
                return False
            self.artwork.add(ident)
        return True

    def listing(self, owned):
        # A missing icon must never prevent removal of a previously granted copy.
        return [
            entry
            for ident, entry in self.items.items()
            if ident in owned or self.has_artwork(ident)
        ]

    def initialize_copy(self, item):
        if not self.has_artwork(item["ItemId"]):
            raise ValueError("This item is missing its installed artwork.")
        super().initialize_copy(item)
