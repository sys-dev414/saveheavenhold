# SPDX-License-Identifier: Apache-2.0
"""Apply data-only packs to the effective static tables, leaving the source intact."""

import json
import re

from guardian_tales.content.reference import TEMPLATES
from guardian_tales.content.stage_levels import pack_stage_levels
from guardian_tales.modes.guild.punchking_static import atomic_write
from guardian_tales.modes.guild.raid_static import decode, records, source_tables
from guardian_tales.runtime.state_lock import StateLock
from guardian_tales.settlement.village import integer

SELECTION = "mod_packs.json"
BUILTINS = ("raid-local-client", "raid-hell-four", "raid-hero-switch", "raid-arena-music")
LOCAL_SWITCH = "local-client"
LOCAL_VERSION = "3.58.0"
RETIRED_SWITCH = "hell4-first"
SWITCH = "SwitchPartyMember.lua"
HELL = "StoryHell"
MUSIC = ("bgm_arena_main", "bgm_battle_normal", "bgm_colosseum")


class Changed(ValueError):
    """The browser's list of active packs is stale."""


def validate(pack, *, saved=False):
    if (
        not isinstance(pack, dict)
        or set(pack) != {"format", "id", "name", "changes"}
        or not integer(pack["format"], 1, 1)
        or not isinstance(pack["id"], str)
        or not re.fullmatch("[a-z][a-z0-9-]{0,47}", pack["id"])
        or not isinstance(pack["name"], str)
        or not pack["name"].strip()
        or len(pack["name"]) > 64
        or not pack["name"].isprintable()
    ):
        raise ValueError("Expected a format 1 pack with a lowercase ID and a short display name.")
    changes = pack["changes"]
    if (
        not isinstance(changes, dict)
        or not changes
        or changes.keys() - {"raidPartySwitch", "raidMusic"}
        or (
            "raidPartySwitch" in changes
            and changes["raidPartySwitch"] is not True
            and changes["raidPartySwitch"] not in ("hell4", LOCAL_SWITCH, RETIRED_SWITCH)
        )
    ):
        raise ValueError("Choose a supported Raid switch experiment or Raid music.")
    if not saved and changes.get("raidPartySwitch") == RETIRED_SWITCH:
        raise ValueError("Hell first is disabled because it prevents Raid battles from starting.")
    if "raidMusic" in changes and changes["raidMusic"] not in MUSIC:
        raise ValueError("Choose a supported Raid music track: " + ", ".join(MUSIC))


def combined(packs):
    changes = {}
    seen = set()
    for pack in packs:
        validate(pack, saved=True)
        if pack["id"] in seen or changes.keys() & pack["changes"].keys():
            raise ValueError("Remove the pack with the same ID or effect before applying this one.")
        changes.update(pack["changes"])
        seen.add(pack["id"])
    # Keep old selections removable without serving the failing launch routine.
    # A custom pack may still have an independent music setting.
    if changes.get("raidPartySwitch") == RETIRED_SWITCH:
        del changes["raidPartySwitch"]
    return changes


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate field in mod pack settings.")
    return fields


def load(refs):
    path = refs.directory / SELECTION
    if not path.exists():
        return {"active": [], "revision": 0}
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    if (
        not isinstance(data, dict)
        or set(data) != {"active", "revision"}
        or not isinstance(data["active"], list)
        or not integer(data["revision"], minimum=1)
    ):
        raise ValueError("Invalid mod pack settings.")
    return data


def state(refs):
    available = [json.loads((TEMPLATES / f"{key}.json").read_text("utf-8")) for key in BUILTINS]
    return {**load(refs), "available": available}


def selection(refs):
    data = load(refs)
    return combined(data["active"]), data["revision"]


def apply(refs, body):
    if not isinstance(body, dict) or not integer(body.get("revision")):
        raise ValueError("A current mod pack revision is required.")
    with StateLock(refs.directory, filename=".mod_packs.lock"):
        data = load(refs)
        if data["revision"] != body["revision"]:
            raise Changed("Mod packs changed. Review the current list and try again.")
        active = data["active"]
        action = body.get("action")
        if action in ("apply", "replaceSwitch") and set(body) == {"action", "revision", "pack"}:
            validate(body["pack"])
            if action == "replaceSwitch":
                # Only replace a standalone switch test. Keep unrelated packs and
                # refuse to discard effects from a custom multi-effect pack.
                previous = [p for p in active if set(p["changes"]) == {"raidPartySwitch"}]
                if len(previous) != 1 or set(body["pack"]["changes"]) != {"raidPartySwitch"}:
                    raise ValueError("Choose two standalone Raid switch tests.")
                active.remove(previous[0])
            active.append(body["pack"])
            changes = combined(active)
            if (
                changes.get("raidPartySwitch") == LOCAL_SWITCH
                and refs.client["version"] != LOCAL_VERSION
            ):
                raise ValueError(
                    "This switch test requires the separate local Global 3.58.0 client."
                )
            if changes.get("raidPartySwitch") is True:
                scripts = refs.directory.parent / "resources/files/GameScript"
                for folder in (scripts, scripts / "stageeventcontrollers"):
                    if not (folder / "SwitchPartyMember.encrypted").is_file():
                        raise ValueError("The installed game files lack the party switch scripts.")
            # Check compatibility before publication. Removal must work even without the files.
            stage_content(source_tables(refs.read_bytes("static_data_get.bin")), changes)
        elif body.get("action") == "remove" and set(body) == {"action", "revision", "id"}:
            remaining = [pack for pack in active if pack["id"] != body["id"]]
            if len(remaining) == len(active):
                raise ValueError("Choose an active pack to remove.")
            data["active"] = remaining
        else:
            raise ValueError("Choose a pack to apply or remove.")
        data["revision"] += 1
        atomic_write(refs.directory / SELECTION, json.dumps(data).encode())


def stage_content(tables, changes):
    if not {"stages", "guildraid2", "__checksum__"} <= tables.keys():
        raise ValueError("The installed files lack the required Raid tables.")
    if changes == {"raidPartySwitch": LOCAL_SWITCH}:
        # The separate client reads a flag. Keep the parent stage bytes intact,
        # including whitespace, when restoring a previous stage experiment.
        return tables["stages"][1]
    stages = json.loads(tables["stages"][1])
    raid = json.loads(tables["guildraid2"][1])
    targets = {detail["StageId"] for detail in raid["BossDetails"]}
    encounters = [row for row in stages if row["Id"] in targets]
    if (
        not targets
        or {row["Id"] for row in encounters} != targets
        or len(encounters) != len(targets)
        or any(
            not isinstance(row.get("Event"), list) or "GuildRaid.lua" not in row["Event"]
            for row in encounters
        )
    ):
        raise ValueError("The installed Guild Raid stages are incompatible with this pack.")
    switch = changes.get("raidPartySwitch")
    if switch == "hell4":
        if not any(
            row.get("PartyLimit") == 3 and HELL in (row.get("Event") or []) for row in stages
        ):
            raise ValueError("This client lacks the three-hero Hell stage used for this test.")
        for row in encounters:
            if SWITCH in row["Event"]:
                raise ValueError("The underlying Raid stage already uses the story switch event.")
            if HELL not in row["Event"]:
                row["Event"].append(HELL)
            row["PartyLimit"] = 4
    elif switch is True:
        if not any(SWITCH in (row.get("Event") or []) for row in stages):
            raise ValueError("This client has no example of the party switch event.")
        for row in encounters:
            if SWITCH not in row["Event"]:
                row["Event"].append(SWITCH)
    if "raidMusic" in changes:
        track = changes["raidMusic"]
        if not any(row.get("CombatMusicName") == track for row in stages):
            raise ValueError("This client lacks the selected music.")
        for row in encounters:
            row["CombatMusicName"] = track
            row["FieldMusicName"] = track
    return json.dumps(stages, ensure_ascii=False, separators=(",", ":"))


def prepare(source, changes, revision):
    lines, tables = records(decode(source))
    # After the last removal, republish the parent content with a fresh revision
    # so a client caching the modified stages also receives the restoration.
    content = stage_content(tables, changes) if changes else tables["stages"][1]
    # Advance past cached Hell-first stages even if the saved list has not changed.
    return pack_stage_levels(lines, tables, content, revision + 1, b"local-mod-packs-v2")
