# SPDX-License-Identifier: Apache-2.0
"""Read-only, bounded checks for the selected launcher installation."""

import hashlib
import json
import os
import re
import stat
import time
from pathlib import Path
from types import SimpleNamespace

from guardian_tales.content.content_pack import REFERENCES
from guardian_tales.content.versions import BUILDS, is_kr, manifest_version
from guardian_tales.launcher.setup import recent_import
from guardian_tales.lobby_ui import lobby_notice_store

_UNREADABLE = (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError)
_CATALOGS = tuple(name for name in REFERENCES if name.endswith("_catalog.json"))
_MIB = 1024 * 1024


def _redirected(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def storage(content):
    """Report logical game file sizes only. Do not descend into saves or other profiles."""
    total = 0
    deadline = time.monotonic() + 2
    pending = [content]
    try:
        if not content.is_dir() or _redirected(content.lstat()):
            return "Unavailable"
        while pending:
            if time.monotonic() >= deadline:
                return "Unavailable"
            with os.scandir(pending.pop()) as entries:
                for index, entry in enumerate(entries):
                    if index % 256 == 0 and time.monotonic() >= deadline:
                        return "Unavailable"
                    info = entry.stat(follow_symlinks=False)
                    if _redirected(info):
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        pending.append(entry.path)
                    elif stat.S_ISREG(info.st_mode):
                        total += info.st_size
    except OSError:
        return "Unavailable"
    return f"{total / _MIB:.0f} MiB" if total >= _MIB else "<1 MiB"


def notice(content):
    directory = content / "reference"
    try:
        if not directory.is_dir() or _redirected(directory.lstat()):
            return "Unavailable"
        config = lobby_notice_store.settings(SimpleNamespace(directory=directory))
        if config is None:
            return "Default"
        enabled, _, mode = config
        if not enabled:
            return "Disabled"
        return "Custom image" if mode == "image" else "Summary"
    except _UNREADABLE:
        return "Invalid or unreadable"


def import_label(state, region, version):
    label = recent_import(state)
    if not label:
        return "No label available"
    source, original = label
    # Only public builds may appear in the report, never a custom metadata value.
    name = f"{source} {original}" if original in BUILDS else source
    if source != region:
        return name + " (different region, check compatibility)"
    if original in BUILDS and version and original != version:
        return name + " (different version, check compatibility)"
    return name


def _catalog_problem(path, record):
    try:
        info = path.lstat()
        if _redirected(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return "Not checked"
        if not isinstance(record, dict) or type(record.get("bytes")) is not int:
            return "Invalid metadata"
        if info.st_size != record["bytes"]:
            return "Size mismatch"
        if "sha256" in record:
            digest = record["sha256"]
            if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
                return "Invalid metadata"
            if info.st_size > 128 * _MIB:
                return "Not checked"
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                    return "Checksum mismatch"
    except FileNotFoundError:
        return "Missing"
    except OSError:
        return "Unreadable"


def _catalogs(directory, entries):
    if not isinstance(entries, dict):
        return "Invalid manifest"
    if not entries:
        return "Not listed"
    try:
        if directory.exists() and _redirected(directory.lstat()):
            return "Could not check"
    except OSError:
        return "Could not check"
    problems = []
    for name, record in entries.items():
        problem = _catalog_problem(directory / name, record)
        if problem:
            problems.append(f"{problem}: {name}")
    if problems:
        extra = f" (+{len(problems)-3} more)" if len(problems) > 3 else ""
        return ", ".join(problems[:3]) + extra
    verified = sum("sha256" in value for value in entries.values())
    if not verified:
        return "Present (sizes checked)"
    return f"Present (sizes checked, SHA-256 {verified}/{len(entries)})"


def _files(directory, entries):
    if not isinstance(entries, dict):
        return "Invalid manifest"
    if not entries:
        return "Not listed"
    try:
        for name, metadata in entries.items():
            if not name or Path(name).name != name or ":" in name or "\\" in name or "\0" in name:
                return "Invalid manifest"
            path = directory / name
            if path.is_symlink() or not path.is_file() or path.stat().st_size != metadata["bytes"]:
                return "Missing or size mismatch"
    except _UNREADABLE:
        return "Could not check"
    return "Present (sizes checked)"


def content_details(content, region):
    path = content / "content-manifest.json"
    try:
        if not path.is_file():
            return None, "Not installed", "Unknown", "Unknown"
        if _redirected(path.lstat()) or path.stat().st_size > 64 * _MIB:
            return None, "Manifest not checked", "Unknown", "Unknown"
        manifest = json.loads(path.read_bytes())
        version = manifest_version(manifest)
        client = f"{version} ({BUILDS[version]})"
        if is_kr(version) != (region == "KR"):
            return None, client + " - region mismatch", "Unknown", "Unknown"
        references = manifest.get("references", {})
        catalogs = (
            {name: references[name] for name in _CATALOGS if name in references}
            if isinstance(references, dict)
            else None
        )
        installers = manifest.get("installers", {})
        if isinstance(installers, dict) and any(
            not name.lower().endswith(".apk") for name in installers
        ):
            installers = None
        return (
            version,
            client,
            _catalogs(content / "reference", catalogs),
            _files(content / "installers", installers),
        )
    except _UNREADABLE:
        return None, "Invalid or unsupported manifest", "Unknown", "Unknown"
