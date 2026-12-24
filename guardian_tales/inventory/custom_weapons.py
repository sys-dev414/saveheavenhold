# SPDX-License-Identifier: Apache-2.0
"""Rebuild cosmetic weapon variants from native items and owned copy bindings."""

import json
import re
from functools import lru_cache

from guardian_tales.content.regions import regional_value, service_for
from guardian_tales.core.validation import integer

TABLE = "custom_weapon_copies"
VISUAL_FIELDS = ("Attachment", "AttachmentCondition", "AttachmentSpriteName")
WEAPON_FRAME = re.compile(
    r"_(sword|bow|staff|rifle|claw|shield|basket|gauntlet|blade|katana|saber|dagger|chakram)$"
    r"|^(cwp|onehandsword|twohandsword|assaultrifle|bow|staff|claw|shield|basket|gauntlet)_"
)


@lru_cache(maxsize=3)
def _item_frames(path, mtime_ns, size):
    # Read only the atlas index. The game backend does not need to decode the texture.
    import UnityPy

    for obj in UnityPy.load(str(path)).objects:
        if obj.type.name == "TextAsset" and obj.peek_name() == "items":
            entries = json.loads(obj.read().m_Script)["frames"]
            return {
                name: tuple(entry["frame"][key] for key in ("x", "y", "w", "h"))
                for name, entry in entries.items()
                if re.fullmatch(r"[A-Za-z0-9_]{1,100}", name)
                and entry["frame"]["w"] > 1
                and entry["frame"]["h"] > 1
            }
    return {}


def item_frames(references):
    path = references.directory.parent / "resources/files/AssetBundles/Android/spritesheets/items"
    try:
        stat = path.stat()
        return _item_frames(path, stat.st_mtime_ns, stat.st_size)
    except (ImportError, OSError, ValueError, KeyError, TypeError, EOFError):
        return {}


def sprite(spec):
    sprites = spec.get("SpriteName")
    return sprites.get("default") if isinstance(sprites, dict) else None


def _local_spec(base, ident):
    # Keep private copies out of Item Knowledge, summons and random evolution.
    spec = dict(
        base,
        Id=ident,
        Name=f"local_custom_weapon_{ident}",
        SortingNumber=-1,
        Summonable=False,
        Composable=False,
    )
    spec.pop("EvolveTo", None)
    return spec


def variant(base, frame, ident):
    if (
        base.get("Type") != "weapon"
        or not integer(base.get("ExclusiveCharacterId"), minimum=1)
        or not frame
        or sprite(base) == frame
    ):
        raise ValueError("Choose an exclusive weapon and a different appearance.")
    spec = _local_spec(base, ident)
    spec["SpriteName"] = {"default": frame}
    # Hero-specific attachments can cover the new sprite. Never copy attack data.
    for key in VISUAL_FIELDS:
        spec.pop(key, None)
    return spec


def owned_copies(db, user=None):
    """Match the current owner's registry by both inventory ID and custom spec."""
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (TABLE,)
    ).fetchone():
        return {}
    if user is None:
        row = db.execute("SELECT profile FROM local_account WHERE id=1").fetchone()
        if not row:
            return {}
        user = json.loads(row[0])["User"]
    owned = {w["Id"]: w["ItemId"] for w in user["ItemWeapons"]}
    return {
        copy: (spec, base, look)
        for copy, spec, base, look in db.execute(
            f"SELECT copy, spec, base, look FROM {TABLE} WHERE owner=? ORDER BY spec",
            (user["Id"],),
        )
        if owned.get(copy) == spec
    }


def bindings(db, user=None):
    return {spec: (base, look) for spec, base, look in owned_copies(db, user).values()}


def definitions(pairs, items, references):
    result = {}
    frames = item_frames(references) if pairs else {}
    for ident, (base, look) in pairs.items():
        if ident in items or base not in items:
            continue
        original = items[base]
        source = items.get(look, {})
        if isinstance(look, str):
            frame = look if look in frames and WEAPON_FRAME.search(look) else None
        else:
            frame = sprite(source) if source.get("Type") == "weapon" else None
            if frames and frame not in frames:
                frame = None
        if frame and frame != sprite(original):
            result[ident] = variant(original, frame, ident)
        else:
            # Keep the copy playable and removable if an update retires its artwork.
            result[ident] = _local_spec(original, ident)
    return result


def catalog_definitions(pairs, items, references):
    """Supply the client's rarity chain without creating lower-tier inventory copies."""
    owned = definitions(pairs, items, references)
    result = {}
    for ident, spec in owned.items():
        base = pairs[ident][0]
        rarity, origin = spec["Rarity"], spec["OriginRarity"]
        # The item details screen starts at Id - Rarity + OriginRarity and follows
        # EvolveTo. Each copy already reserves its own ten-ID family on creation.
        family = {}
        for offset in range(1, rarity - origin + 1):
            target = ident - offset
            previous = items.get(base - offset, {})
            link = previous.get("EvolveTo") or {}
            if (
                target in items
                or target in owned
                or target in result
                or previous.get("Type") != "weapon"
                or previous.get("WeaponType") != spec["WeaponType"]
                or previous.get("OriginRarity") != origin
                or previous.get("Rarity") != rarity - offset
                or regional_value(link, service_for(references)) != base - offset + 1
            ):
                # Never link into another weapon if the installed catalog changes.
                family.clear()
                spec["OriginRarity"] = rarity
                break
            entry = _local_spec(previous, target)
            entry["EvolveTo"] = {"Default": target + 1}
            family[target] = entry
        result.update(sorted(family.items()))
        result[ident] = spec
    return result
