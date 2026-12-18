# SPDX-License-Identifier: Apache-2.0
"""Owned hero portraits, frames and badges in the local account editor."""

from collections import Counter
from datetime import datetime, timezone

from guardian_tales.content.release import available_in_client
from guardian_tales.rewards.challenges import allocate_reward_item
from guardian_tales.settlement.village import integer
from guardian_tales.summons.summon_draw import CATEGORIES

from .hero_portraits import PORTRAITS

CHINA_FRAME = 220008


class AccountAppearance:
    def __init__(self, catalog, hero_specs):
        self.catalog = catalog
        self.heroes = hero_specs
        self.version = tuple(map(int, catalog.refs.client["version"].split(".")))
        self.specs = {
            ident: spec
            for ident, spec in catalog.specs.items()
            if spec.get("Type") in ("portraitframe", "profilebadge")
        }

    def face(self, spec_id):
        # Equipment thumbnails prefer Myth artwork even for earlier forms.
        key = self.heroes.get(spec_id, {}).get("PortraitAssetName")
        if not key:
            raise FileNotFoundError("Hero portrait unavailable")
        return PORTRAITS.read(self.catalog.refs, frame=key)

    def portraits(self, user, now):
        roster = user.get("Characters") or []
        if not isinstance(roster, list) or not all(
            isinstance(hero, dict) and integer(hero.get("Id"), minimum=1) for hero in roster
        ):
            return []
        counts = Counter(hero["Id"] for hero in roster)
        result = []
        for hero in roster:
            ident = hero["Id"]
            spec_id = hero.get("CharacterId")
            if counts[ident] != 1 or not integer(spec_id, minimum=1):
                continue
            spec = self.heroes.get(spec_id, {})
            origin = self.heroes.get(spec.get("OriginId"), {})
            if (
                spec.get("Playable") is not True
                or not spec.get("PortraitAssetName")
                or origin.get("Playable") is not True
                or origin.get("SummonCategory") not in CATEGORIES
                or not available_in_client(origin, self.version, now)
                or not available_in_client(spec, self.version, now)
            ):
                continue
            name = self.catalog.equipment.hero_names.get(spec_id)
            if not name:
                name = spec["PortraitAssetName"].replace("_", " ").title()
            result.append(dict(id=ident, spec=spec_id, name=name, owned=True))
        current = user.get("RepresentativeCharacterId")
        return sorted(
            result, key=lambda row: (row["id"] != current, row["name"].casefold(), row["id"])
        )

    def snapshot(self, user):
        owned = {i["ItemId"] for i in user.get("ItemMiscs", []) if i.get("Amount", 0) > 0}
        representative = user.get("RepresentativeCharacterId")
        # Preserve the current thumbnail even if this save uses a non-roster hero.
        portrait = next(
            (h["CharacterId"] for h in user.get("Characters", []) if h["Id"] == representative),
            None,
        )
        now = datetime.now(timezone.utc)
        result = {
            "frame": user.get("FrameId") or None,
            "portrait": portrait,
            "representative": representative,
            "portraits": self.portraits(user, now),
            "frames": [],
            "badges": [],
        }
        for ident, spec in sorted(self.specs.items()):
            frame = spec["Type"] == "portraitframe"
            special = (
                ident == CHINA_FRAME
                and frame
                and spec["Name"] == "frame_season_cn"
                and (spec.get("SpriteName") or {}).get("default") == "frame_season_cn"
            )
            if special:
                # The Global pack calls this design "Not currently used".
                try:
                    self.catalog.icon(ident)
                except (KeyError, OSError, ValueError):
                    if ident not in owned:
                        continue
                name = "China Season Frame"
            elif available_in_client(spec, self.version, now) and spec.get("SortingNumber") != -1:
                name = self.catalog.names.get(ident) or spec["Name"].replace("_", " ").title()
            else:
                continue
            result["frames" if frame else "badges"].append(
                dict(id=ident, name=name, owned=ident in owned, experimental=special)
            )
        return result

    @staticmethod
    def apply(user, current, edits):
        # The client keeps its active badge in device preferences. Only grant badge ownership.
        if not isinstance(edits, dict) or edits.keys() - {"representative", "frame", "badges"}:
            raise ValueError("Choose an owned hero, a frame or badges.")
        representative = edits.get("representative")
        if "representative" in edits and (
            not integer(representative, minimum=1)
            or not any(item["id"] == representative for item in current["portraits"])
        ):
            raise ValueError("Choose a standard hero from your inventory.")
        badges = edits.get("badges", [])
        if (
            not isinstance(badges, list)
            or not all(integer(i, minimum=1) for i in badges)
            or len(set(badges)) != len(badges)
            or not set(badges) <= {b["id"] for b in current["badges"] if not b["owned"]}
        ):
            raise ValueError("Select distinct missing badges from this catalog.")
        grants = list(badges)
        frame = edits.get("frame")
        if "frame" in edits and frame is not None:
            frames = {f["id"]: f for f in current["frames"]}
            if not integer(frame, minimum=1) or frame not in frames:
                raise ValueError("Choose a frame from this catalog.")
            if not frames[frame]["owned"]:
                grants.append(frame)
        if grants:
            items = user["ItemMiscs"]
            if set(grants).intersection(item["ItemId"] for item in items):
                raise ValueError("A selected cosmetic already has an inventory entry.")
            for ident in grants:
                items.append(allocate_reward_item(user, ident))
        changed = bool(grants)
        if "representative" in edits and representative != current["representative"]:
            user["RepresentativeCharacterId"] = representative
            changed = True
        if "frame" in edits and frame != current["frame"]:
            user["FrameId"] = frame
            changed = True
        return changed
