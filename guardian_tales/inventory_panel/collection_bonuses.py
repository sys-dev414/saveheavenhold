# SPDX-License-Identifier: Apache-2.0
"""Edit flat collection bonuses independently of Book ownership and Guardian Mastery."""

import hashlib
import json

from guardian_tales.administration.admin_test_items import save_profile
from guardian_tales.core.limits import INT_MAX, MAX_REVISION
from guardian_tales.core.validation import integer
from guardian_tales.rewards.equipment_book import collection_extras

from .game_save import GameSaveEditor

SOURCES = ("HeroCollection", "ItemCollection")
STATS = {"ATK": 36, "HP": 38, "DEF": 37}
# Native option levels are tenths of a percentage point. This is a panel limit.
MAX_EXTRA = 1000


def read_bonuses(db, user):
    groups = {}
    for source in SOURCES:
        rows = user["Options"].get(source)
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError("This save has no valid collection data.")
        extras = collection_extras(db, user["Id"], source)
        stats = groups[source] = {}
        for name, option in STATS.items():
            matches = [r for r in rows if r.get("OptionId") == option]
            extra, created = extras.get(option, (0, False))
            total = matches[0].get("Level") if matches else 0
            if (
                len(matches) > 1
                or not integer(extra, MAX_EXTRA)
                or not integer(total, minimum=extra)
            ):
                raise ValueError(f"Invalid {source} {name} bonus. Check the saved options.")
            stats[name] = dict(base=total - extra, extra=extra, created=bool(created))
    encoded = json.dumps([user["Id"], groups], sort_keys=True).encode()
    return dict(groups=groups, version=hashlib.sha256(encoded).hexdigest(), maxExtra=MAX_EXTRA)


class CollectionBonuses(GameSaveEditor):
    def info(self):
        with self.reader() as db:
            data = read_bonuses(db, self.profile(db)["User"])
        return dict(**data, **self.status())

    def apply_locked(self, db, body):
        if not isinstance(body, dict) or set(body) != {"version", "extras"}:
            raise ValueError("Expected collection bonuses and a save version.")
        extras = body["extras"]
        if (
            not isinstance(extras, dict)
            or set(extras) != set(SOURCES)
            or any(
                not isinstance(group, dict)
                or group.keys() != STATS.keys()
                or not all(integer(value, MAX_EXTRA) for value in group.values())
                for group in extras.values()
            )
        ):
            raise ValueError("Enter ATK, HP and DEF bonuses from 0 to 100% in steps of 0.1%.")
        profile = self.profile(db)
        user = profile["User"]
        state = read_bonuses(db, user)
        if state["version"] != body["version"]:
            return 409, {"error": "Collection bonuses changed. Reload before applying."}
        changes = [
            (source, stat, value)
            for source, group in extras.items()
            for stat, value in group.items()
            if value != state["groups"][source][stat]["extra"]
        ]
        if not changes:
            return 200, state
        if not integer(user["Cas"], MAX_REVISION - 1):
            raise ValueError("The save revision has reached its limit.")
        db.execute(
            "CREATE TABLE IF NOT EXISTS custom_collection_bonuses ("
            "user_id INTEGER NOT NULL, source TEXT NOT NULL, option_id INTEGER NOT NULL, "
            "extra INTEGER NOT NULL, created INTEGER NOT NULL, "
            "PRIMARY KEY(user_id, source, option_id))"
        )
        for source, stat, value in changes:
            option = STATS[stat]
            rows = user["Options"][source]
            row = next((r for r in rows if r.get("OptionId") == option), None)
            old = state["groups"][source][stat]
            total = old["base"] + value
            if total > INT_MAX:
                raise ValueError("Collection bonus exceeds the game counter range.")
            created = old["created"] or row is None
            if row is None:
                row = dict(OptionId=option, Locked=False, OptionSource=0)
                rows.append(row)
            if created and not total:
                rows.remove(row)
            else:
                row["Level"] = total
            key = (user["Id"], source, option)
            if value:
                db.execute(
                    "INSERT OR REPLACE INTO custom_collection_bonuses VALUES(?,?,?,?,?)",
                    (*key, value, created),
                )
            else:
                db.execute(
                    "DELETE FROM custom_collection_bonuses WHERE user_id=? "
                    "AND source=? AND option_id=?",
                    key,
                )
        save_profile(db, profile)
        return 200, read_bonuses(db, user)
