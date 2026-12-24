# SPDX-License-Identifier: Apache-2.0
"""Select one Meteor Excavation season on the local calendar."""

import json
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from guardian_tales.content.regions import GLOBAL, regional_date, service_for
from guardian_tales.content.static_cache import selected_static_seed
from guardian_tales.content.static_tables import compress, decode, digest, records, source_tables
from guardian_tales.core.atomic import atomic_write

from .guild_meteor import load_catalog
from .punchking_static import selection_lock

FILENAME = "guild_meteor_selection.json"


class MeteorChanged(ValueError):
    """The editor needs to load a newer selection."""


@lru_cache(maxsize=2)
def source_seasons(path, stamp):
    table = source_tables(path.read_bytes()).get("guildmeteor")
    if table is None:
        raise ValueError("Meteor Excavation needs the matching client tables")
    catalog = json.loads(table[1])
    daily = {
        row["Id"]: {"type": row["Type"], "target": row["Value"], "picks": row["PickAxe"]}
        for row in catalog.get("Missions", [])
        if row.get("ResetType") == "Daily"
    }
    return {
        row["Id"]: [daily[mid] for mid in row.get("MeteorMissions", []) if mid in daily]
        for row in catalog["Seasons"]
    }


def selection(references):
    path = references.directory / FILENAME
    return references.json(FILENAME) if path.is_file() else None


def _active_until(selected, now):
    if selected and selected["season"] is not None:
        start = datetime.fromisoformat(selected["start"])
        end = start + timedelta(days=7)
        if start <= now < end:
            return end
    return None


def active(references, now):
    selected = selection(references)
    return selected["season"] if _active_until(selected, now) else None


def state(references):
    path = references.directory / "static_data_get.bin"
    seasons = source_seasons(path, path.stat().st_mtime_ns)
    dates = [
        {"id": sid, "date": date.date().isoformat(), "missions": seasons[sid]}
        for date, sid in reversed(load_catalog(references))
        if sid in seasons
    ]
    current = selection(references) or {}
    end = _active_until(current, datetime.now(timezone.utc))
    return {
        "seasons": dates,
        "active": current["season"] if end else None,
        "activeUntil": end.isoformat() if end else None,
        "revision": current.get("revision", 0),
    }


def apply(references, body):
    if (
        not isinstance(body, dict)
        or body.keys() != {"season", "revision"}
        or type(body["revision"]) is not int
        or (body["season"] is not None and type(body["season"]) is not int)
    ):
        raise ValueError("Choose a season using the current revision")
    with selection_lock(references):
        current = state(references)
        if current["revision"] != body["revision"]:
            raise MeteorChanged("Reload the Meteor calendar before saving again.")
        season = body["season"]
        if season is not None and season not in {row["id"] for row in current["seasons"]}:
            raise ValueError("This Meteor season is unavailable")
        start = datetime.now(timezone.utc).replace(microsecond=0)
        value = {
            "season": season,
            "start": start.isoformat(),
            "revision": max(int(time.time()), current["revision"] + 1),
        }
        atomic_write(references.directory / FILENAME, json.dumps(value).encode())


def prepare(source, selected, revision):
    service = selected.get("service", GLOBAL)
    lines, entries = records(decode(source))
    meteors = json.loads(entries["guildmeteor"][1])["Seasons"]
    calendar = json.loads(entries["seasondate"][1])
    ids = {row["Id"]: row["SeasonId"] for row in meteors}
    if selected["season"] is not None:
        start = datetime.fromisoformat(selected["start"])
        stop = start + timedelta(days=7)
        target = ids[selected["season"]]
        found = False
        for row in calendar["EventPeriod"]:
            if row["Id"] == target:
                row["From"][service] = start.isoformat()
                row["To"][service] = stop.isoformat()
                found = True
            elif row["Id"] in ids.values():
                # The client selects a single current Meteor period. Shift
                # conflicting service windows only while a local one is selected.
                a, b = (row[key].get(service) for key in ("From", "To"))
                if (
                    a
                    and b
                    and (regional_date(a, service) < stop and regional_date(b, service) >= start)
                ):
                    row["From"][service] = "2000-01-01T00:00:00+00:00"
                    row["To"][service] = "2000-01-08T00:00:00+00:00"
        if not found:
            raise ValueError("Missing selected Meteor calendar row")
    text = json.dumps(calendar, ensure_ascii=False, separators=(",", ":"))
    checksum = digest(
        b"local-meteor-calendar-v1\n" + entries["__checksum__"][1].encode() + text.encode()
    )
    revision = max(revision, entries["seasondate"][2] + 1, entries["__checksum__"][2] + 1)
    for name, content in (("seasondate", text), ("__checksum__", checksum)):
        at = entries[name][0]
        lines[at : at + 4] = [
            f"{name}\n",
            f"{content}\n",
            f"{revision}\n",
            f"{digest(content.encode())}\n",
        ]
    return compress("".join(lines).encode()), checksum


def bootstrap_seed(references, filename, request, parent):
    def selected(refs):
        value = selection(refs)
        if not value:
            return None, 0
        return dict(value, service=service_for(refs)), value["revision"]

    return selected_static_seed(references, filename, request, parent, selected, prepare)
