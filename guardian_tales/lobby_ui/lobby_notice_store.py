# SPDX-License-Identifier: Apache-2.0
"""Bounded reads and lossless recovery for the optional local lobby notice."""

import hashlib
import json
import os
import re
import stat

from guardian_tales.core.validation import integer

SETTINGS = "lobby_notice.json"
REPORTS = "lobby_notice_snapshots.json"
MAX_HISTORY = 8 * 1024 * 1024


def _read(path, limit):
    try:
        if path.is_symlink():
            raise ValueError("Invalid notice file")
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError("Invalid notice file")
        with path.open("rb") as stream:
            raw = stream.read(info.st_size + 1)
    except FileNotFoundError:
        return None
    if len(raw) != info.st_size:
        raise ValueError("Notice file changed while reading")
    return raw


def _backup(path, raw):
    # Repeated checks of the same broken configuration should leave only one copy.
    suffix = hashlib.sha256(raw).hexdigest()[:16]
    backup = path.with_name(f"{path.name}.{suffix}.bak")
    try:
        with backup.open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError:
        if _read(backup, len(raw)) != raw:
            raise


def settings(references, *, preserve=False):
    path = references.directory / SETTINGS
    raw = _read(path, 64 * 1024)
    if raw is None:
        return None
    try:
        value = json.loads(raw)
        if (
            not isinstance(value, dict)
            or type(value.get("enabled")) is not bool
            or not integer(value.get("generation"), minimum=1)
            or value.get("mode", "image") not in ("image", "settings")
        ):
            raise ValueError("Invalid lobby notice settings")
        return value["enabled"], value["generation"], value.get("mode", "image")
    except (ValueError, RecursionError):
        if preserve:
            _backup(path, raw)
        raise


def valid_cards(cards):
    return isinstance(cards, list) and all(
        isinstance(card, dict)
        and all(isinstance(card.get(key), str) for key in ("name", "summary", "caption"))
        and isinstance(card.get("details"), list)
        and all(
            isinstance(pair, (list, tuple))
            and len(pair) == 2
            and all(isinstance(item, str) for item in pair)
            for pair in card["details"]
        )
        for card in cards
    )


def history(path, *, signature=None, cards=None):
    """Keep usable in-flight links. Only the publisher may back up damaged data."""
    raw = _read(path, MAX_HISTORY)
    if raw is None:
        return [], False
    try:
        entries = json.loads(raw)
    except (ValueError, RecursionError):
        entries = None
    valid = []
    if isinstance(entries, list):
        for entry in entries[:2]:
            if (
                isinstance(entry, dict)
                and integer(entry.get("revision"), minimum=1)
                and isinstance(entry.get("signature"), str)
                and re.fullmatch("[a-f0-9]{64}", entry["signature"])
                and valid_cards(entry.get("cards"))
                and (not valid or entry["revision"] < valid[0]["revision"])
                # A signature by itself cannot detect a damaged card under the same URL.
                and (
                    entry["signature"] != signature
                    or json.dumps(entry["cards"], sort_keys=True)
                    == json.dumps(cards, sort_keys=True)
                )
            ):
                valid.append(entry)
    damaged = not isinstance(entries, list) or len(valid) != len(entries)
    if damaged and signature is not None:
        _backup(path, raw)
    return valid, damaged


def custom_image(directory, generation):
    path = directory / f"lobby_notice_{generation}.png"
    # Reject missing or truncated banners without decoding pixels during login.
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing lobby notice image")
    with path.open("rb") as stream:
        if stream.read(16) != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
            raise ValueError("Invalid lobby notice image")
        stream.seek(-12, os.SEEK_END)
        if stream.read(12) != b"\x00\x00\x00\x00IEND\xaeB\x60\x82":
            raise ValueError("Incomplete lobby notice image")
    return path
