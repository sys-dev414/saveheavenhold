# SPDX-License-Identifier: Apache-2.0
"""Portrait frames and badge ownership in the local account editor."""

from datetime import datetime, timezone

from guardian_tales.content.release import available_in_client
from guardian_tales.rewards.challenges import allocate_reward_item
from guardian_tales.settlement.village import integer

CHINA_FRAME = 220008


class AccountAppearance:
    def __init__(self, catalog):
        self.catalog = catalog
        self.version = tuple(map(int, catalog.refs.client["version"].split(".")))
        self.specs = {
            ident: spec
            for ident, spec in catalog.specs.items()
            if spec.get("Type") in ("portraitframe", "profilebadge")
        }

    def snapshot(self, user):
        owned = {i["ItemId"] for i in user.get("ItemMiscs", []) if i.get("Amount", 0) > 0}
        representative = user.get("RepresentativeCharacterId")
        portrait = next(
            (h["CharacterId"] for h in user.get("Characters", []) if h["Id"] == representative),
            None,
        )
        result = {
            "frame": user.get("FrameId") or None,
            "portrait": portrait,
            "frames": [],
            "badges": [],
        }
        now = datetime.now(timezone.utc)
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
        if not isinstance(edits, dict) or edits.keys() - {"frame", "badges"}:
            raise ValueError("Choose a portrait frame or badges.")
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
        if "frame" in edits and frame != current["frame"]:
            user["FrameId"] = frame
            return True
        return bool(grants)
