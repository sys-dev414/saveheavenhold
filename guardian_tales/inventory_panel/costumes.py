# SPDX-License-Identifier: Apache-2.0
"""Hero, equipment and illustration costumes stored as owned inventory copies."""

from guardian_tales.inventory.item_sell import remove_owned_items
from guardian_tales.settlement.village import integer

from .collectibles import CollectibleInventory
from .game_save import GameSaveEditor
from .owned_copies import detach_presets, detach_selected

# Only reviewed native entries may be offered outside the Global release window.
# Match the asset and target too, since an ID alone is not enough across packs.
HIDDEN_HERO_COSTUMES = {
    10510: ("cyborg_monk_swan", 530),
    10559: ("panda_girl_moneygod", 647),
    10621: ("magical_girl_photographer", 674),
    10625: ("garam_freuf_de_saison", 365),
    10626: ("fox_shikigami_busyouka", 671),
    10654: ("carp_girl_myojok", 692),
    10655: ("carp_girl_festival", 692),
    10666: ("panda_girl_modern_waiter", 647),
    10670: ("labor_neko_worker", 704),
    10671: ("bakeneko_labor", 560),
    19025: ("priestess_shepherd_girl", 392),
}
HIDDEN_EQUIPMENT_COSTUMES = {130292: ("gauntlet_tea_cup", "gauntlet")}

WEAPON_NAMES = {
    "onehandsword": "One-Handed Sword",
    "twohandsword": "Two-Handed Sword",
    "assaultrifle": "Rifle",
}


class CostumeInventory(CollectibleInventory):
    def __init__(self, database, catalog):
        super().__init__(database, catalog, {"costume", "equipcostume", "supercostume"}, "costumes")

    def reviewed_hidden(self, available):
        # Recheck on write. A release moves the same copy to its ordinary category.
        candidates = {}
        for ident, (sprite, target) in (HIDDEN_HERO_COSTUMES | HIDDEN_EQUIPMENT_COSTUMES).items():
            spec = self.specs.get(ident)
            if not spec or ident in available:
                continue
            if ident in HIDDEN_HERO_COSTUMES:
                if spec["Type"] != "costume" or spec.get("TargetCharacterIds") != [target]:
                    continue
            elif spec["Type"] != "equipcostume" or spec.get("TargetWeaponType") != target:
                continue
            candidates[ident] = sprite
        return candidates

    def hidden_items(self, available, owned=()):
        assets = (
            self.catalog.refs.directory.parent / "resources/files/AssetBundles/Android/characters"
        )
        result = set()
        for ident, sprite in self.reviewed_hidden(available).items():
            # Keep recovery available if a previously installed asset is now missing.
            if ident in owned:
                result.add(ident)
                continue
            spec = self.specs[ident]
            if (spec.get("SpriteName") or {}).get("default") != sprite:
                continue
            try:
                if ident in HIDDEN_HERO_COSTUMES:
                    asset = (spec.get("AssetName") or {}).get("default") or ""
                    if asset.split("#", 1)[0] != sprite:
                        continue
                    with (assets / sprite).open("rb") as bundle:
                        if bundle.read(8) != b"UnityFS\0":
                            continue
                self.catalog.icon(ident)
            except (OSError, KeyError, ValueError):
                continue
            result.add(ident)
        return result

    @staticmethod
    def slots(hero):
        return hero.get("Costume"), *(hero.get("EquipCostumes") or {}).values()

    def details(self, spec):
        if spec["Type"] == "equipcostume":
            weapon = spec.get("TargetWeaponType", "")
            targets = [WEAPON_NAMES.get(weapon, weapon.title())] if weapon else []
        else:
            targets = [self.hero_name(i) for i in spec.get("TargetCharacterIds") or []]
        details = {"kind": spec["Type"], "targets": targets}
        if spec["Type"] == "supercostume":
            details["special"] = spec.get("IsSpecial") is True
        return details


class HiddenCostumeRemoval(GameSaveEditor):
    def __init__(self, costumes):
        super().__init__(costumes.database)
        self.costumes = costumes

    def apply_locked(self, db, body):
        if (
            not isinstance(body, dict)
            or body.keys() != {"version", "spec"}
            or not integer(body["spec"], minimum=1)
            or body["spec"] not in self.costumes.reviewed_hidden(self.costumes.available())
        ):
            raise ValueError("Select one hidden costume.")
        profile = self.profile(db)
        user = profile["User"]
        if body["version"] != self.inventory_version(user):
            return 409, {"error": "The inventory changed. Review your selection and try again."}
        copies = [row for row in user["ItemMiscs"] if row["ItemId"] == body["spec"]]
        if len(copies) != 1 or not integer(copies[0]["Amount"], 1, 1):
            raise ValueError("Expected exactly one owned copy of this hidden costume.")
        ident = copies[0]["Id"]
        detach_presets(db, {ident})
        detach_selected(user["Characters"], {ident})
        remove_owned_items(db, profile, {ident: 1})
        return 200, {"version": self.inventory_version(user)}
