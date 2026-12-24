# SPDX-License-Identifier: Apache-2.0
"""Selectable Dungeon Kingdom Arena practice, with independent battle receipts."""

import argparse
import json
from datetime import datetime, timedelta, timezone

from guardian_tales.content.reference import ReferenceData
from guardian_tales.content.regions import GLOBAL, service_timezone, timezone_for
from guardian_tales.modes import solo_dungeons as dungeons

from .guild_menu import own_guild

PREFIX = "/guild-punchking/"
ENTRY = PREFIX + "enter"
START = PREFIX + "start-stage"
END = PREFIX + "end-stage"
RANKINGS = tuple(PREFIX + "get-" + kind + "-rankings" for kind in ("guild", "member", "user"))
MESSAGE = PREFIX + "set-message"
CLAIM = PREFIX + "claim-point-rewards"
ALL = PREFIX + "claim-all-point-rewards"
BUY = PREFIX + "buy-items"
ACTIONS = (START, END, MESSAGE, CLAIM, ALL, BUY)
ROUTES = (ENTRY, *ACTIONS, *RANKINGS)
CATALOG = "guild_punchking_catalog.json"
SELECTION = "guild_punchking_selection.json"
PRACTICE = "punchking-practice"


def integer(value, minimum=0, maximum=0x7FFFFFFF):
    return type(value) is int and minimum <= value <= maximum


def utc_now():
    return datetime.now(timezone.utc)


def create_tables(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS punchking_active (id INTEGER PRIMARY KEY CHECK(id=1), token TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS punchking_requests (operation_id TEXT PRIMARY KEY, request TEXT NOT NULL, token TEXT NOT NULL)"
    )


def load_catalog(references):
    path = references.directory / CATALOG
    if not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("Dungeon Kingdom Arena requires a matching external practice catalog")
    value = references.json(CATALOG)
    if (
        not isinstance(value, dict)
        or set(value) != {"client", "practice_only", "variants"}
        or value["client"] != references.client
        or value["practice_only"] is not True
    ):
        raise ValueError("Invalid Dungeon Kingdom Arena practice policy")
    variants = value["variants"]
    if not isinstance(variants, list) or len(variants) != 3:
        raise ValueError("Configure exactly three Dungeon Kingdom Arena variants")
    for variant in variants:
        if (
            not isinstance(variant, dict)
            or set(variant) != {"id", "season_id", "calendar_id", "days"}
            or not integer(variant["id"], 1, 3)
            or not integer(variant["season_id"], 1)
            or not integer(variant["calendar_id"], 5300001, 5300999)
        ):
            raise ValueError("Invalid Dungeon Kingdom Arena variant")
        if not isinstance(variant["days"], list) or len(variant["days"]) != 7:
            raise ValueError("Each Dungeon Kingdom Arena variant needs seven days")
        for day in variant["days"]:
            if (
                not isinstance(day, dict)
                or set(day) != {"id", "monster_id", "stage_id", "weak_point", "element"}
                or any(not integer(day[k], 1) for k in ("id", "monster_id", "stage_id"))
                or day["weak_point"] not in ("Down", "Poison", "Aerial")
                or not isinstance(day["element"], str)
            ):
                raise ValueError("Invalid Dungeon Kingdom Arena monster/day catalog")
    if (
        {v["id"] for v in variants} != {1, 2, 3}
        or len({v["season_id"] for v in variants}) != 3
        or len({v["calendar_id"] for v in variants}) != 3
    ):
        raise ValueError("Dungeon Kingdom Arena variants must have distinct identities")
    return value


def window(day, now=None, service=GLOBAL):
    now = (now or utc_now()).astimezone(service_timezone(service))
    if not integer(day, 1, 7):
        raise ValueError("Choose a Dungeon Kingdom Arena day from 1 to 7")
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - timedelta(days=day - 1)
    return today.date().isoformat(), {
        "from": start.isoformat(),
        "to": (start + timedelta(days=7, seconds=-1)).isoformat(),
    }


def selected(references, value):
    from .punchking_static import raid_digest

    variant = next(v for v in load_catalog(references)["variants"] if v["id"] == value["variant"])
    if value["content_date"] != utc_now().astimezone(
        timezone_for(references)
    ).date().isoformat() or value["raid_sha256"] != raid_digest(references):
        raise ValueError("Restart the game to refresh Dungeon Kingdom Arena static data")
    return variant


def context(account, selection):
    if account.needs_prologue():
        raise ValueError("Complete the prologue before entering Dungeon Kingdom Arena")
    guild = own_guild(account, None)["Guild"]
    if guild is None:
        raise ValueError("Dungeon Kingdom Arena requires owned guild membership")
    variant = selected(account.references, selection)
    profile = account.profile()
    saved = profile.get("UserRaid")
    previous_season = saved.get("PunchKingSeasonId", 0) if isinstance(saved, dict) else 0
    own_record = dungeons.active(
        account.db, f"punchking-{previous_season}-{guild['Id']}", previous_season
    )
    if saved is not None and (not isinstance(saved, dict) or previous_season and not own_record):
        raise ValueError(
            "Preserved Dungeon Kingdom Arena progress needs its own validated contract"
        )
    return variant, profile, guild


def practice_state(db, selection, variant, guild):
    from .punchking_season import empty_record

    monster = variant["days"][selection["day"] - 1]["id"]
    key = [
        guild["Id"],
        variant["season_id"],
        selection["variant"],
        selection["day"],
        selection.get("practice_revision", 0),
    ]
    state = dungeons.active(db, PRACTICE, monster)
    if not state or state["key"] != key:
        state = {"key": key, "record": empty_record()}
    return monster, state


def practice_view(selection, variant, profile, guild, state):
    from . import punchking_season

    member = str(profile["User"]["Id"])
    start = datetime.fromisoformat(selection["period"]["from"])
    status = punchking_season.daily_status(start, member)
    status[selection["day"] - 1]["UserStatus"][member] = state["record"]
    return punchking_season.view(variant["season_id"], guild, status)


def handle(account, route, body, operation_id):
    from . import punchking_season, punchking_static

    if route == ENTRY:
        if (
            not isinstance(body, dict)
            or set(body) != {"IsPartial"}
            or type(body["IsPartial"]) is not bool
        ):
            raise ValueError("Arena entry requires Boolean IsPartial")
    elif route in RANKINGS:
        if body not in (None, {}):
            raise ValueError("Arena rankings accept no parameters")
    elif route == START:
        if (
            not isinstance(body, dict)
            or set(body) != {"MonsterId"}
            or not integer(body["MonsterId"], 1)
        ):
            raise ValueError("Arena stage entry requires its configured MonsterId")
    elif route == END:
        if (
            not isinstance(body, dict)
            or set(body) != {"Damage", "Abandoned"}
            or not integer(body["Damage"])
            or type(body["Abandoned"]) is not bool
        ):
            raise ValueError(
                "Arena completion requires nonnegative Int32 Damage and Boolean Abandoned"
            )
    elif route in (MESSAGE, CLAIM, ALL, BUY):
        fields = {
            MESSAGE: {"MonsterId", "Message"},
            CLAIM: {"RewardSetId", "Step"},
            ALL: {"RewardSetId"},
            BUY: {"BuyShopId", "Count"},
        }
        if (
            not isinstance(body, dict)
            or set(body) != fields[route]
            or any(not integer(body[key], 1) for key in fields[route] - {"Message"})
        ):
            raise ValueError("Invalid Dungeon Kingdom Arena exchange or message request")
    else:
        raise ValueError("Unsupported Dungeon Kingdom Arena operation")
    selection, _ = punchking_static.effective_selection(account.references)
    if selection is None:
        return punchking_season.handle(account, route, body, operation_id)
    variant, profile, guild = context(account, selection)
    monster, state = practice_state(account.db, selection, variant, guild)
    if route not in (START, END):
        view = practice_view(selection, variant, profile, guild, state)
    if route in (MESSAGE, CLAIM, ALL, BUY):
        return punchking_season.practice_action(
            account, route, body, operation_id, selection, variant, view
        )
    if route == ENTRY:
        return {
            "UserRaid": {
                "UserId": profile["User"]["Id"],
                "PunchKingSeasonId": variant["season_id"],
            },
            "GuildRaid": view,
        }
    if route in RANKINGS:
        return punchking_season.rankings(route, guild, profile, view)
    if not isinstance(operation_id, str) or not 1 <= len(operation_id) <= 200:
        raise ValueError("Arena stage requests require an operation identity")
    encoded = json.dumps({"route": route, "body": body}, sort_keys=True, separators=(",", ":"))
    token = selection["static_data_sha256"]
    previous = account.db.execute(
        "SELECT request,token FROM punchking_requests WHERE operation_id=?", (operation_id,)
    ).fetchone()
    if previous:
        if previous != (encoded, token):
            raise ValueError(
                "Arena request identity or selected variant/day conflicts with its receipt"
            )
    else:
        if route == START:
            if body["MonsterId"] != monster:
                raise ValueError(
                    "Arena boss differs from the selected variant/day; restart the game"
                )
            state["party"] = punchking_season.party_characters(account, profile)
        elif account.db.execute("SELECT token FROM punchking_active WHERE id=1").fetchone() != (
            token,
        ):
            raise ValueError("Finish a started battle under the same arena variant/day")
        with account.db:
            if route == START:
                account.db.execute(
                    "INSERT INTO punchking_active VALUES(1,?) ON CONFLICT(id) DO UPDATE SET token=excluded.token",
                    (token,),
                )
            else:
                account.db.execute("DELETE FROM punchking_active WHERE id=1")
                party = state.pop("party", [])
                if punchking_season.record_result(
                    state["record"],
                    punchking_season.rules(account.references),
                    monster,
                    body,
                    party,
                ):
                    state["best_operation"] = operation_id
            dungeons.save_run(account.db, PRACTICE, monster, state)
            account.db.execute(
                "INSERT INTO punchking_requests VALUES(?,?,?)", (operation_id, encoded, token)
            )
    if route == START:
        return {"Messages": punchking_season.practice_messages(account, selection, variant)}
    # Replayed finishes show the current best without consuming a newer battle.
    return {
        "GuildRaid": practice_view(selection, variant, profile, guild, state),
        "Abandoned": body["Abandoned"],
        "IsRenew": state.get("best_operation") == operation_id,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Select Dungeon Kingdom Arena practice variant/day"
    )
    parser.add_argument("action", choices=("list", "set"))
    parser.add_argument("variant", type=int, nargs="?")
    parser.add_argument("--day", type=int, default=1)
    parser.add_argument("--reference-dir", default="local/client-data/reference")
    args = parser.parse_args(argv)
    refs = ReferenceData(args.reference_dir)
    try:
        if args.action == "set":
            from .punchking_static import select

            select(refs, args.variant, args.day)
            print(
                json.dumps(
                    {
                        "variant": args.variant,
                        "day": args.day,
                        "restart_game_required": True,
                        "practice_without_rewards": True,
                    }
                )
            )
        else:
            if args.variant is not None:
                raise ValueError("Use dka-season list, or dka-season set VARIANT --day DAY")
            print(json.dumps(load_catalog(refs), indent=2))
    except (ValueError, OSError) as error:
        parser.error(str(error))
