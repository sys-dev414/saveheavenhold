# SPDX-License-Identifier: Apache-2.0
"""Region selection, per-region sessions and launcher settings."""

import json
import tempfile
from pathlib import Path

from guardian_tales.content.content_pack import bundle_version
from guardian_tales.content.versions import KR_VERSION, installed_version, is_kr

REGIONS = ("Global", "KR")


def _read_object(path):
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None, {}
    try:
        value = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        value = None
    return raw, value if isinstance(value, dict) else None


def _recover(path, original, settings, backups):
    # Keep the exact original bytes, including unreadable text. Never reuse a backup name.
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=path.name + ".", suffix=".bak", delete=False
    ) as backup:
        backup.write(original)
    write_settings(path, settings)
    if backups is not None:
        backups.append(Path(backup.name))


def _detect_base(profile):
    content = profile / "local/client-data"
    try:
        if (content / "content-manifest.json").is_file():
            return "KR" if is_kr(installed_version(content)) else "Global"
    except (ValueError, RecursionError):
        pass
    bundle = content / "resources/files/assetbundle-version"
    if bundle.is_file():
        try:
            return "KR" if is_kr(bundle_version(bundle)) else "Global"
        except ValueError:
            pass
    # The secondary profile lives under its own label, never under the base label.
    secondary = [label for label in REGIONS if (profile / "regions" / label / "local").is_dir()]
    if len(secondary) == 1:
        return "Global" if secondary[0] == "KR" else "KR"
    return None


def initial_regions(profile, region_file, *, backups=None):
    raw, marker = _read_object(region_file)
    marker = marker or {}
    base, active = marker.get("base"), marker.get("active")
    if base in REGIONS and active in REGIONS:
        return base, active
    detected = _detect_base(profile)
    if raw is None:
        # Legacy profiles without a marker default to Global.
        base = detected or "Global"
        return base, base
    if not detected and any(
        key in marker and marker[key] not in REGIONS for key in ("base", "active")
    ):
        raise ValueError("Invalid launcher region. Check launcher-region.json.")
    if not detected and base not in REGIONS and (profile / "local/state/server.sqlite3").exists():
        raise ValueError(
            "Cannot identify the save region. Restore launcher-region.json from a backup."
        )
    base = detected or (base if base in REGIONS else "Global")
    active = active if active in REGIONS else base
    _recover(region_file, raw, {"base": base, "active": active}, backups)
    return base, active


def profile_path(home, base_region, label):
    profile = home if label == base_region else home / "regions" / label
    if profile != home and profile.resolve() != home.resolve() / "regions" / label:
        raise ValueError("The region directory must stay inside the launcher profile.")
    return profile


def load_profile(profile, label, session_class, settings_name, *, backups=None):
    profile.mkdir(parents=True, exist_ok=True)
    session = session_class(profile)
    settings_path = profile / settings_name
    raw, original = _read_object(settings_path)
    settings = dict(original or {})
    for key in ("cli", "target", "app", "serial", "mumu_bundle"):
        if key in settings and (not isinstance(settings[key], str) or "\x00" in settings[key]):
            del settings[key]
    if settings != original:
        # Reconfirm the instance before applying any temporary MuMu changes.
        settings.pop("confirmed", None)
        settings.pop("confirmed_kr", None)
        _recover(settings_path, raw, settings, backups)
    if label == "KR":
        # Keep the KR certificate directory even while Setup repairs an incomplete profile.
        session.client_version = KR_VERSION
        try:
            version = installed_version(session.content)
        except (OSError, ValueError, RecursionError):
            pass
        else:
            if is_kr(version):
                session.client_version = version
    return session, settings_path, settings


def write_settings(path, settings):
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        temporary = Path(folder) / path.name
        temporary.write_text(json.dumps(settings), encoding="utf-8")
        temporary.replace(path)
