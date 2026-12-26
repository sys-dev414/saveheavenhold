# SPDX-License-Identifier: Apache-2.0
"""Read-only lobby summaries. Publish display values, never a copy of the account."""

import json
import sqlite3
from datetime import datetime
from types import SimpleNamespace

from guardian_tales.content.regions import timezone_for
from guardian_tales.heroes import guardian_level
from guardian_tales.inventory import custom_weapons
from guardian_tales.modes import (
    colosseum_formations,
    colosseum_practice,
    solo_dungeons,
    tower_boss,
    tower_levels,
)
from guardian_tales.modes.guild import guild_meteor, meteor_calendar, punchking, punchking_season
from guardian_tales.settlement import mastery

UNAVAILABLE = (
    ValueError,
    KeyError,
    TypeError,
    IndexError,
    AttributeError,
    OSError,
    ImportError,
    OverflowError,
    StopIteration,
    sqlite3.Error,
)


def card(summary, caption="", details=(), *, status="Original", **extra):
    return dict(summary=summary, caption=caption, details=list(details), status=status, **extra)


def read_profile(db):
    if db is not None:
        try:
            row = db.execute("SELECT profile FROM local_account WHERE id=1").fetchone()
            if row:
                profile = json.loads(row[0])
                return profile if isinstance(profile, dict) else {}
        except UNAVAILABLE:
            pass
    return {}


def portraits(refs, ids):
    if not ids:
        return []
    specs = guardian_level.catalog(refs.read_bytes("static_data_get.bin"))[2]
    return [specs.get(i, {}).get("PortraitAssetName") for i in ids]


def arena_best(refs, db, profile, selection, variant, stock):
    guild = (profile.get("GuildMember") or {}).get("GuildId")
    if not guild or db is None:
        return {}
    if stock:
        season = variant["season_id"]
        saved = solo_dungeons.active(db, f"punchking-{season}-{guild}", season)
        raid = profile.get("GuildRaid") or {}
        if saved:
            days = saved["status"]
        elif raid.get("GuildId") == guild and raid.get("PunchKingSeasonId") == season:
            days = raid["PunchKingStatus"]
        else:
            return {}
        best = days[selection["day"] - 1]["UserStatus"].get(str(profile["User"]["Id"]), {})
    else:
        _, state = punchking.practice_state(db, selection, variant, {"Id": guild})
        best = state["record"]
    if not best.get("Damage"):
        return {}
    return dict(
        damage=best["Damage"],
        score=best["Score"],
        portraits=portraits(refs, best.get("Characters")),
    )


def stock_arena(refs, variants):
    now = punchking.utc_now()
    current = punchking_season.current_period(punchking_season.rules(refs), now)
    if current:
        start, _, season = current
        day = (now.astimezone(start.tzinfo).date() - start.date()).days + 1
        for variant in variants:
            if (
                variant["season_id"] == season["Id"]
                and [d["id"] for d in variant["days"]] == season["Monsters"]
                and 1 <= day <= len(variant["days"])
            ):
                return {"variant": variant["id"], "day": day}
    return None


def colosseum_card(refs, db, profile):
    if not profile:
        return card("No local team", status="Unavailable")
    user = profile["User"]
    library = colosseum_practice.practice_library(db, user["Id"])
    slots = library["slots"]
    active = {
        t["id"]: t
        for t in library["teams"]
        if t["id"] in slots and colosseum_practice.available_team(t, profile)
    }
    first = next((active[k] for k in slots if k in active), None)
    roster = {h["Id"]: h["CharacterId"] for h in user["Characters"]}
    if not first:
        defense, _ = colosseum_formations.defense_state(
            SimpleNamespace(db=db, references=refs), profile
        )
        if not defense:
            return card(
                "My defense", "Default practice", [("Practice rivals", "No defense selected")]
            )
        ids = [
            roster[m["Id"]] for m in defense["Preset"]["Characters"] if m and m.get("Id") in roster
        ]
        team = dict(name="My defense", auto=False, faces=portraits(refs, ids))
        return card("My defense", "Default practice", teams=[team])
    teams = []
    for key in slots:
        team = active.get(key, first)
        ids = [roster[m["Id"]] for m in team["members"] if m["Id"]]
        teams.append(dict(name=team["name"], auto=key not in active, faces=portraits(refs, ids)))
    n = len(active)
    return card(
        f"{n} custom defense" + ("s" if n != 1 else ""),
        "Practice opponents",
        status="Custom",
        teams=teams,
    )


def meteor_card(refs):
    state = meteor_calendar.state(refs)
    until = state["activeUntil"]
    now = guild_meteor.utc_now()
    season = state["active"] or guild_meteor.current_season(refs, now)
    details = []
    if until:
        end = datetime.fromisoformat(until).astimezone(timezone_for(refs))
        hours = max(0, int((end - now).total_seconds() // 3600))
        caption = f"{hours // 24}d {hours % 24}h left" if hours else "Under 1h left"
        details.append(
            (
                "Ends",
                end.strftime("%d %b %Y · %H:%M ")
                + ("KST" if refs.client["region"] == "kr" else "UTC"),
            )
        )
    else:
        caption = "Original calendar"
    row = next((s for s in state["seasons"] if s["id"] == season), None)
    if row:
        for i, mission in enumerate(row["missions"], 1):
            details.append(
                (
                    f"Daily mission {i}",
                    f"{mission['picks']} pickaxe" + ("" if mission["picks"] == 1 else "s"),
                )
            )
    return card(
        f"Season {season}" if season else "No season",
        caption,
        details,
        status="Active" if until else "Original",
    )


def towers_card(refs):
    (pairs, boss, service), _ = tower_levels.selection(refs)
    details = []
    extra = {}
    if pairs or boss:
        source = refs.read_bytes("static_data_get.bin")
        floors = tower_levels.catalog(source, service)
        names = {tower_levels.NORMAL_TOWER: "Normal", tower_levels.HEAVENHOLD_TOWER: "Heavenhold"}
        names.update({i: f"Horizon · {e.title()}" for e, i in tower_levels.HORIZON_TOWERS.items()})
        names.update({i: hero[0] for i, hero in tower_levels.HERO_TOWERS.items()})
        for key, level in pairs:
            floor = floors[key]
            details.append(
                (f"{names[key//10000]} · F{floor['floor']}", f"Lv. {floor['original']} → {level}")
            )
        if boss:
            row = next(b for b in tower_boss.choices(source, refs) if b["id"] == boss)
            extra.update(sprite=f"/towers/bosses/{boss}.png", boss=row["name"], phase=row["phase"])
    count = len(details)
    summary = f"{count} edited floor" + ("s" if count != 1 else "") if count else "Original levels"
    return card(
        summary,
        "Normal · F40" if boss else "Normal · Heavenhold · Horizon · Hero",
        details,
        status="Experimental" if boss else "Custom" if pairs else "Original",
        **extra,
    )


def account_card(refs, db, profile):
    from guardian_tales.inventory_panel.cards import HIDDEN_CARDS
    from guardian_tales.inventory_panel.collection_bonuses import read_bonuses
    from guardian_tales.inventory_panel.costumes import (
        HIDDEN_EQUIPMENT_COSTUMES,
        HIDDEN_HERO_COSTUMES,
    )
    from guardian_tales.inventory_panel.equipment_grants import HIDDEN_EQUIPMENT
    from guardian_tales.inventory_panel.experimental_heroes import SPECIAL_FORMS

    user = profile["User"]
    roster = user["Characters"]
    levels = guardian_level.catalog(refs.read_bytes("static_data_get.bin"))[0]
    level = levels[guardian_level.current_index(levels, user["GuardianExperience"])]["Level"]
    weapons = user["ItemWeapons"]
    miscs = user["ItemMiscs"]
    counts = [("Heroes", str(len(roster))), ("Equipment", str(len(weapons)))]
    try:
        costs = mastery.load_catalog(refs)["level_costs"]
        skills = user["Options"]["GuardianMastery"]["GuardianMasterySkill"]
        points = mastery.invested_points(skills, costs)
        counts.append(("Mastery points invested", f"{points:,}"))
    except UNAVAILABLE:
        counts.append(("Mastery points invested", "Unavailable"))
    bonuses = []
    try:
        groups = read_bonuses(db, user)["groups"]
        for source, label in (("HeroCollection", "Heroes"), ("ItemCollection", "Items")):
            bonuses.append(
                (
                    label,
                    "   ·   ".join(
                        f"{key} +{value['extra']/10:g}%" for key, value in groups[source].items()
                    ),
                )
            )
    except UNAVAILABLE:
        pass
    content = [
        ("Experimental heroes", sum(h["CharacterId"] in SPECIAL_FORMS for h in roster)),
        ("Custom weapons", len(custom_weapons.owned_copies(db, user))),
        ("Hidden equipment", sum(i["ItemId"] in HIDDEN_EQUIPMENT for i in weapons)),
        ("Hidden cards", sum(i["ItemId"] in HIDDEN_CARDS for i in miscs)),
        (
            "Hidden costumes",
            sum(
                i["ItemId"] in HIDDEN_HERO_COSTUMES or i["ItemId"] in HIDDEN_EQUIPMENT_COSTUMES
                for i in miscs
            ),
        ),
    ]
    return card(
        f"Guardian Lv. {level}",
        "Local collection",
        counts,
        bonuses=bonuses,
        experimental=[(k, str(v)) for k, v in content if v],
        status="Read only",
    )
