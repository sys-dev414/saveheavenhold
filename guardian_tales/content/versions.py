# SPDX-License-Identifier: Apache-2.0
"""Versioned Google Play distributions supported by the local launcher."""

import json
from pathlib import Path

GLOBAL_BUILDS = {"3.57.0": 431, "3.58.0": 433}
KR_VERSION = "3.59.0"
BUILDS = {**GLOBAL_BUILDS, KR_VERSION: 435}
DEFAULT_VERSION = "3.57.0"


def is_kr(version):
    return version == KR_VERSION


def region(version):
    return "kr" if is_kr(version) else "eu"


def package_name(version):
    return "com.kakaogames.gdtskr" if is_kr(version) else "com.kakaogames.gdts"


def app_id(version):
    return "441530" if is_kr(version) else "422316"


def cdn_path(version):
    return "/live/kr/03476" if is_kr(version) else "/live/global/0491"


def master_path(version):
    if version not in BUILDS:
        raise ValueError(f"Unsupported game version: {version}")
    return f"master-{'kr' if is_kr(version) else 'global'}-v{version}"


def client_identity(version):
    return {"version": version, "version_code": BUILDS[version], "region": region(version)}


def manifest_version(manifest):
    client = manifest.get("client") if isinstance(manifest, dict) else None
    version = client.get("version") if isinstance(client, dict) else None
    if not isinstance(version, str) or version not in BUILDS:
        raise ValueError(f"Unsupported content manifest or client version: {version}")
    code = client.get("version_code", BUILDS[version])
    if type(code) is not int or code != BUILDS[version]:
        raise ValueError("The content manifest's game version and build code do not match.")
    service = client.get("region", region(version))
    allowed = ("kr", "korea") if is_kr(version) else ("eu", "europe")
    if not isinstance(service, str) or service.casefold() not in allowed:
        raise ValueError("The content manifest's region and build do not match.")
    if client.get("package", package_name(version)) != package_name(version):
        raise ValueError("The content manifest's Android package and build do not match.")
    return version


def installed_version(content_dir):
    """Unversioned resource directories predate the launcher and use the original build."""
    manifest = Path(content_dir) / "content-manifest.json"
    try:
        with manifest.open(encoding="utf-8") as stream:
            return manifest_version(json.load(stream))
    except FileNotFoundError:
        return DEFAULT_VERSION


def initial_zip(version):
    return master_path(version) + ".Android.zip"
