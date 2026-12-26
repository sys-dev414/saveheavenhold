# SPDX-License-Identifier: Apache-2.0
"""Publish the local game mode summary in the client's native lobby notice."""

import hashlib
import json
import logging
import re
import sqlite3
import time
from functools import lru_cache
from pathlib import Path
from threading import Lock

from guardian_tales.content.reference import ReferenceData
from guardian_tales.content.static_cache import selected_static_seed
from guardian_tales.content.static_tables import compress, decode, digest, records, source_tables
from guardian_tales.core.atomic import atomic_write
from guardian_tales.core.validation import integer
from guardian_tales.modes.guild.raid_static import LOCAL_FROM, LOCAL_TO
from guardian_tales.runtime.packet_reader import MAX_PACKET

from . import lobby_notice_store as store

SETTINGS = store.SETTINGS
settings = store.settings
NOTICE_ID = 900001
MEDIA_PREFIX = "media/local/lobby-notice-"
REPORTS = store.REPORTS
DEFAULT_SETTINGS = (True, 2, "settings")
_publish_lock = Lock()


_NOTICE_ERRORS = (
    ValueError,
    KeyError,
    TypeError,
    AttributeError,
    IndexError,
    OSError,
    ImportError,
    OverflowError,
    RecursionError,
    StopIteration,
    sqlite3.Error,
)


def _record(references, issue):
    if getattr(references, "notice_issue", None) != issue:
        references.notice_issue = issue
        logging.getLogger(__name__).warning("Local lobby notice: %s", issue)


def notice_fields(catalog):
    notices, dates = catalog["WebNotice"], catalog["NoticeDate"]
    if not all(isinstance(rows, list) for rows in (notices, dates)):
        raise ValueError("Invalid web notice catalog")
    if any(row["Id"] == NOTICE_ID for row in (*notices, *dates)):
        raise ValueError("The local lobby notice ID is already in use")
    template = next((row for row in notices if row.get("LobbyPopup")), None)
    if template is None:
        raise ValueError("Missing the localized lobby notice template")
    locales, publishers = json.loads(template["LobbyPopup"]), template["NoticeUrl"]
    if not all(isinstance(keys, dict) and keys for keys in (locales, publishers)):
        raise ValueError("Missing lobby notice locales or publishers")
    return notices, dates, locales, publishers


@lru_cache(maxsize=2)
def supports_summary(path, modified, size):
    if not 5 <= size <= MAX_PACKET:
        return False
    try:
        tables = source_tables(path.read_bytes())
        if "__checksum__" not in tables:
            return False
        notice_fields(json.loads(tables["webnotice"][1]))
    except _NOTICE_ERRORS:
        return False
    return True


def selection(references, db=None):
    try:
        with _publish_lock:
            return _publish(references, db)
    except _NOTICE_ERRORS:
        _record(references, "skipped")
        return False, 0


def _publish(references, db):
    configured = settings(references, preserve=True)
    if configured is None:
        source = references.directory / "static_data_get.bin"
        try:
            stat = source.stat()
        except FileNotFoundError:
            return False, 0
        if not supports_summary(source, stat.st_mtime_ns, stat.st_size):
            return False, 0
    enabled, generation, mode = configured or DEFAULT_SETTINGS
    path = references.directory / REPORTS
    if mode == "image":
        if enabled:
            store.custom_image(references.directory, generation)
        if not path.exists():
            return enabled, generation

    from .lobby_settings import report

    rows = report(references, db) if enabled and mode == "settings" else []
    if not store.valid_cards(rows) or (enabled and mode == "settings" and not rows):
        raise ValueError("Invalid lobby notice report")
    contents = [enabled, mode, generation, rows]
    if rows:
        from .lobby_notice_art import DESIGN, renderer

        contents.extend((DESIGN, renderer(), references.client))
    signature = hashlib.sha256(json.dumps(contents, sort_keys=True).encode()).hexdigest()
    history, damaged = store.history(path, signature=signature, cards=rows)
    current = history[0] if history else None
    if not damaged and current and current["signature"] == signature:
        return _selected(enabled, mode, generation, current["revision"])

    revision = max(generation, current["revision"] + 1 if current else 1)
    if damaged:
        # A truncated file may have lost the latest revision. Avoid stale client URLs.
        revision = max(revision + 1, int(time.time() // 60))
    if not integer(revision, minimum=1):
        raise ValueError("Invalid lobby notice revision")
    snapshot = {"revision": revision, "signature": signature, "cards": rows}
    data = json.dumps([snapshot, *history[:1]], separators=(",", ":")).encode()
    if len(data) > store.MAX_HISTORY:
        raise ValueError("Lobby notice report too large")
    atomic_write(path, data)
    if damaged:
        _record(references, "recovered")
    return _selected(enabled, mode, generation, revision)


def _selected(enabled, mode, generation, revision):
    if not enabled:
        return False, revision
    return (f"settings-{revision}" if mode == "settings" else str(generation)), revision


class _NoticeUnavailable(Exception):
    def __init__(self, source):
        super().__init__("Local notice unavailable")
        self.source = source


def _optional_prepare(body, enabled, generation):
    try:
        return prepare(body, enabled, generation)
    except _NOTICE_ERRORS as exc:
        raise _NoticeUnavailable(body) from exc


def bootstrap_seed(references, filename, request, parent, db):
    try:
        return selected_static_seed(
            references,
            filename,
            request,
            parent,
            lambda refs: selection(refs, db),
            _optional_prepare,
        )
    except _NoticeUnavailable as exc:
        # Only the optional transform failed. Keep the parent check/get pair intact.
        _record(references, "skipped")
        if filename == "static_data_get.bin":
            return exc.source
        return parent(references, filename, request)


def media_path(generation):
    return f"{MEDIA_PREFIX}{generation}.png"


def image(directory, relative):
    if not relative or not relative.startswith(MEDIA_PREFIX):
        return None
    try:
        return _image(Path(directory), relative)
    except _NOTICE_ERRORS as exc:
        raise ValueError("Local lobby notice is not ready") from exc


def _image(directory, relative):
    enabled, generation, mode = settings(ReferenceData(directory)) or DEFAULT_SETTINGS
    if not enabled:
        return None
    if mode == "image" and relative == media_path(generation):
        return store.custom_image(directory, generation).read_bytes()
    match = re.fullmatch(
        re.escape(MEDIA_PREFIX) + r"settings-([1-9][0-9]{0,9})\.(png|html)", relative
    )
    cache = Path(directory) / REPORTS
    if mode == "settings" and match and cache.is_file():
        from .lobby_notice_art import render

        history, _ = store.history(cache)
        for snapshot in history:
            if snapshot["revision"] == int(match[1]) and snapshot["cards"]:
                return render(
                    Path(directory), json.dumps(snapshot["cards"]), match[2], snapshot["revision"]
                )
    return None


@lru_cache(maxsize=2)
def prepare(body, enabled, generation):
    lines, tables = records(decode(body))
    if not {"webnotice", "__checksum__"} <= tables.keys():
        raise ValueError("The lobby notice requires the matching web notice catalog")
    content = tables["webnotice"][1]
    if enabled:
        catalog = json.loads(content)
        notices, dates, locales, publishers = notice_fields(catalog)
        media = media_path(generation if enabled is True else enabled)
        target = (
            media.removesuffix(".png") + ".html"
            if isinstance(enabled, str) and enabled.startswith("settings-")
            else media
        )
        notices.append(
            {
                "Id": NOTICE_ID,
                "Type": "GET",
                "Param": None,
                "Rewards": [],
                "NoticeUrl": dict.fromkeys(publishers, f"http://127.0.0.1:18080/{target}"),
                "LobbyPopup": json.dumps(dict.fromkeys(locales, media)),
                "NoticeType": "None",
                "NoticeTitle": "",
                "DailyDisabling": False,
            }
        )
        dates.append(
            {
                "Id": NOTICE_ID,
                "From": dict.fromkeys(publishers, LOCAL_FROM),
                "To": dict.fromkeys(publishers, LOCAL_TO),
            }
        )
        content = json.dumps(catalog, ensure_ascii=False, separators=(",", ":"))
    checksum = digest(f"lobby-notice/{generation}/{tables['__checksum__'][1]}/{content}".encode())
    for name, value in (("webnotice", content), ("__checksum__", checksum)):
        index, _, revision = tables[name]
        if not integer(revision + generation, minimum=1):
            raise ValueError("The lobby notice revision exceeds the client limit")
        lines[index : index + 4] = [
            f"{part}\n" for part in (name, value, revision + generation, digest(value.encode()))
        ]
    return compress("".join(lines).encode()), checksum
