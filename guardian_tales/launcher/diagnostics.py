# SPDX-License-Identifier: Apache-2.0
"""On-demand support report. Only fixed labels and validated public versions leave here."""

import errno
import json
import re
import time
from enum import Enum
from http.client import HTTPConnection, HTTPException
from pathlib import Path

from guardian_tales.content.content_pack import REFERENCES
from guardian_tales.content.versions import BUILDS, is_kr, manifest_version
from guardian_tales.launcher.setup import content_pending, content_status
from guardian_tales.launcher.startup import DEVICE_PORTS, SERVER_ONLY_PORTS, SessionIssue
from guardian_tales.runtime.client_cert import _expires_at
from guardian_tales.runtime.rejection_reasons import rejection_label
from guardian_tales.runtime.service_control import active_services, service_state

_UNREADABLE = (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError)
_SESSION_PORTS = {ports.panel: ports for ports in (DEVICE_PORTS, SERVER_ONLY_PORTS)}
_CATALOGS = tuple(name for name in REFERENCES if name.endswith("_catalog.json"))


class Issue(Enum):
    BACKEND = "Game backend"
    CDN = "Content server"
    BRIDGE = "MuMu bridge"
    DEVICE = "Emulator connection"
    INSTALL = "APK installation or version"
    OPEN = "Game launch"
    SETUP = "Game files or setup"
    ACCOUNT = "Save operation"
    UPDATE = "Launcher update"
    PERMISSION = "File access denied"
    TIMEOUT = "Operation timed out"
    CONNECTION = "Connection failed"
    PORT = "Local port in use"
    SESSION = "Session operation"


def classify(error):
    """Never use exception text, device labels or log contents as report fields."""
    if isinstance(error, SessionIssue):
        if error.log:
            return {
                "game.log": Issue.BACKEND,
                "cdn.log": Issue.CDN,
                "bridge.log": Issue.BRIDGE,
                "restore.log": Issue.BRIDGE,
            }.get(error.log.name, Issue.SESSION)
        action = {
            "Refresh MuMu": Issue.DEVICE,
            "Locate MuMu": Issue.DEVICE,
            "Install APK files": Issue.INSTALL,
            "Restore MuMu": Issue.BRIDGE,
            "Open Setup": Issue.SETUP,
            "Retry opening game": Issue.OPEN,
        }.get(error.action)
        if action:
            return action
        error = error.__cause__
    for cause in (error, getattr(error, "__cause__", None)):
        if isinstance(cause, OSError) and cause.errno in (errno.EADDRINUSE, 10048):
            return Issue.PORT
    if isinstance(error, PermissionError):
        return Issue.PERMISSION
    if isinstance(error, TimeoutError):
        return Issue.TIMEOUT
    if isinstance(error, ConnectionError):
        return Issue.CONNECTION
    return Issue.SESSION


def _release(package, updater):
    if not package:
        return "Development"
    try:
        version, build = updater.installed_details(package)
        has_build = type(build) is int and 0 < build < 10**9
        if isinstance(version, str) and re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6}){1,2}", version):
            return f"{version} (build {build})" if has_build else version
        if has_build:
            return f"Build {build}"
    except _UNREADABLE:
        pass
    return "Unknown"


def _certificate(path):
    try:
        if not path.is_file():
            return "Not found"
        return "Expired" if _expires_at(path) <= time.time() else "Not expired"
    except _UNREADABLE:
        return "Unreadable"


def _installation(content):
    try:
        if content_pending(content):
            return "Pending installation"
        return "Installed" if content_status(content) else "Not set up"
    except _UNREADABLE:
        return "Incomplete"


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


def _content(content, region):
    path = content / "content-manifest.json"
    try:
        if not path.is_file():
            return None, "Not installed", "Unknown", "Unknown"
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
            _files(content / "reference", catalogs),
            _files(content / "installers", installers),
        )
    except _UNREADABLE:
        return None, "Invalid or unsupported manifest", "Unknown", "Unknown"


def _worker(session, name):
    process = session.workers.get(name)
    if process is None:
        return "Stopped"
    return "Running" if process.poll() is None else "Exited"


def _game_signals(counters, reasons=None, notice_issue=None):
    # Never echo arbitrary counter keys, even from a local service.
    def recorded(key):
        value = counters.get(key)
        return type(value) is int and value > 0

    signals = []
    if notice_issue == "recovered":
        signals.append("Lobby notice history recovered")
    elif notice_issue == "skipped":
        signals.append("Local lobby notice skipped")
    for key, label in (
        ("unsupported_client_version", "Version mismatch"),
        ("unsupported_operations", "Unsupported request"),
        ("invalid_or_interrupted_messages", "Invalid or interrupted message"),
    ):
        if recorded(key):
            signals.append(label)
    if any(key.startswith("rejected_api:") and recorded(key) for key in counters):
        from guardian_tales.runtime.bootstrap_routes import BOOTSTRAP_ROUTES

        # Session errors are ordered by last occurrence, oldest first.
        rejected = [
            key.removeprefix("rejected_api:")
            for key in reversed(counters)
            if key.startswith("rejected_api:")
            and key.removeprefix("rejected_api:") in BOOTSTRAP_ROUTES
            and recorded(key)
        ]
        if not isinstance(reasons, dict):
            reasons = {}
        for route in rejected[:4]:
            signals.append(f"Rejected: {route} - {rejection_label(reasons.get(route))}")
        if not rejected:
            signals.append("Rejected: Unrecognized request")
        elif len(rejected) > 4:
            signals.append("(more rejected operations)")
    return "\n".join(signals) or "No recorded request errors"


def _health(port, version):
    # Fixed loopback endpoint only. No system proxy, redirects, cookies or uploaded data.
    connection = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", "/health")
        response = connection.getresponse()
        if response.status != 200:
            return "Status unavailable", "Unavailable"
        status = json.loads(response.read(1024 * 1024))
        if (
            status.get("service") != f"Guardian Tales {version} local"
            or status.get("client_version") != version
        ):
            return "Unexpected status response", "Unavailable"
        # Older backends only expose lifetime totals. Never attribute those to this run.
        errors = status.get("session_errors")
        if not isinstance(errors, dict):
            return "Running", "Session errors unavailable"
        return "Running", _game_signals(
            errors, status.get("rejection_reasons"), status.get("notice_issue")
        )
    except (HTTPException, *_UNREADABLE):
        return "Status unavailable", "Unavailable"
    finally:
        connection.close()


def _game_marker(session, api):
    services = active_services("game", session.state / "server.sqlite3")
    matches = [marker for port, _, marker in services if port == api]
    return matches[0] if len(matches) == 1 else None


def _backend(session, process, version):
    # A dashboard stop keeps the worker alive to handle a future restart.
    inactive = "Unavailable (no active backend)"
    unknown = ("Status unavailable", "Unavailable")
    if process != "Running":
        return process, inactive
    ports = _SESSION_PORTS.get(session.panel_port)
    if not ports:
        return unknown
    try:
        marker = _game_marker(session, ports.api)
        if marker is None:
            return unknown
        state = service_state(marker)
        if state == "stopped":
            return "Stopped via web panel", inactive
        if state != "running" or not version:
            return unknown
        result = _health(ports.health, version)
        # Discard the response if a restart or profile switch reused the port.
        if _game_marker(session, ports.api) != marker or service_state(marker) != "running":
            return unknown
        return result
    except _UNREADABLE:
        return unknown


def report(session, region, package, updater, *, mac, issue):
    """Read the selected profile without opening its database or calling the emulator."""
    region = "KR" if region == "KR" else "Global"
    version, client, catalogs, apks = _content(session.content, region)
    process = _worker(session, "game")
    backend, errors = _backend(session, process, version)
    bridge = _worker(session, "bridge")
    if bridge != "Running":
        try:
            if session.bridge_record().get("active"):
                bridge = "Restore pending"
        except _UNREADABLE:
            bridge = "Unknown"
    save = (session.state / "server.sqlite3").is_file()
    return "\n".join(
        (
            "Guardian Tales - Diagnostics",
            f"Launcher: {_release(package, updater)}",
            "Platform: macOS" if mac else "Platform: Windows",
            f"Region: {region}",
            f"Game: {client}",
            f"Installation: {_installation(session.content)}",
            f"Catalogs: {catalogs}",
            f"Imported APKs: {apks}",
            "Save: Present" if save else "Save: Not found",
            f"Root CA: {_certificate(session.cert / 'ca.pem')}",
            f"Server certificate: {_certificate(session.cert / 'localhost-cert.pem')}",
            f"Backend process: {process}",
            f"Backend: {backend}",
            f"CDN: {_worker(session, 'cdn')}",
            f"Bridge: {bridge}",
            "Last launcher error (this profile): "
            + (issue.value if isinstance(issue, Issue) else "None recorded"),
            "",
            "Game request errors (current backend session only)",
            errors,
        )
    )
