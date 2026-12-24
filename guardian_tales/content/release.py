# SPDX-License-Identifier: Apache-2.0
"""Availability of an item or collection in the installed game catalog."""

from .regions import regional_date, regional_value, service_key
from .versions import DEFAULT_VERSION


def client_version(references=None):
    """Use the installed version, with the original build for unversioned catalogs."""
    version = getattr(references, "client", {}).get("version", DEFAULT_VERSION)
    return tuple(map(int, version.split(".")))


def available_in_client(row, version, now, service=None):
    if service is None:
        service = service_key(".".join(map(str, version)))
    start_version = regional_value(row.get("VersionFrom"), service)
    if start_version and tuple(map(int, start_version.lstrip("v").split("."))) > version:
        return False
    stamp = regional_value(row.get("DateFrom"), service)
    return not stamp or regional_date(stamp, service) <= now
