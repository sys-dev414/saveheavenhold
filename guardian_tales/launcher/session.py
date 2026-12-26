# SPDX-License-Identifier: Apache-2.0
"""Own only the CLI processes started for this profile."""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from guardian_tales.content.versions import DEFAULT_VERSION, installed_version, is_kr
from guardian_tales.launcher.mumu import GameUpdateRequired as GameUpdateRequired
from guardian_tales.launcher.mumu import (
    check_build,
    connect_device,
    install_apks,
    open_game_activity,
)
from guardian_tales.launcher.mumu import check_package_build as check_package_build
from guardian_tales.launcher.mumu import find_mumu_cli as find_mumu_cli
from guardian_tales.launcher.mumu import instances as instances
from guardian_tales.launcher.packages import apk_files as apk_files
from guardian_tales.launcher.packages import apk_install_error as apk_install_error
from guardian_tales.launcher.packages import imported_apks
from guardian_tales.launcher.setup import content_status
from guardian_tales.launcher.startup import (
    BRIDGE_TIMEOUT_SECONDS,
    DEVICE_PORTS,
    SERVER_ONLY_PORTS,
    SERVICE_START_SECONDS,
    SERVICE_STOP_SECONDS,
    SessionIssue,
    hidden_console,
    require_free_ports,
    startup_step,
)
from guardian_tales.runtime.android_bridge import PACKAGE as PACKAGE
from guardian_tales.runtime.android_bridge import preflight
from guardian_tales.runtime.client_cert import generate, launcher_ca_due
from guardian_tales.runtime.service_control import active_services


def _stop_worker(process, timeout):
    """Request a cooperative shutdown and only release a confirmed exit."""
    try:
        if not process.stdin.closed:
            process.stdin.close()
        process.wait(timeout=timeout)
    except (OSError, ValueError, subprocess.SubprocessError):
        # The worker may have exited while its pipe was being closed.
        try:
            return process.poll() is not None
        except (OSError, ValueError, subprocess.SubprocessError):
            return False
    return True


class Session:
    def __init__(self, profile):
        self.profile = profile
        self.local = profile / "local"
        self.content = self.local / "client-data"
        self.state = self.local / "state"
        self.client_version = DEFAULT_VERSION
        self.bridge = self.local / "android-bridge"
        self.workers = {}
        self._verify_restoration = False
        self.panel_port = None
        self.game_device = None
        self.logs = profile / "logs"

    def spawn(self, name, args):
        self.logs.mkdir(exist_ok=True, parents=True)
        executable = (
            Path(sys.executable).with_name("python.exe")
            if os.name == "nt"
            else Path(sys.executable)
        )
        with (self.logs / (name + ".log")).open("wb") as log:
            self.workers[name] = subprocess.Popen(
                [
                    str(executable),
                    "-B",
                    "-u",
                    "-m",
                    "guardian_tales.launcher.worker",
                    *map(str, args),
                ],
                cwd=self.profile,
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])},
                **hidden_console(),
            )

    def ensure_alive(self):
        for name, process in self.workers.items():
            if process.poll() is not None:
                path = self.logs / (name + ".log")
                lines = (
                    path.read_text(errors="replace").strip().splitlines() if path.is_file() else []
                )
                detail = lines[-1] if lines else "No output was recorded."
                raise SessionIssue(
                    f"{name} exited ({process.returncode}). {detail}", "Retry", log=path
                )

    def bridge_record(self):
        record = self.bridge / "session.json"
        try:
            data = json.loads(record.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        if not isinstance(data, dict) or not isinstance(data.get("active"), bool):
            raise ValueError("Invalid MuMu recovery record.")
        return data

    def needs_recovery(self):
        # Rendering and region changes must remain safe even if the record is unreadable.
        try:
            return self.bridge_record().get("active", False)
        except (OSError, ValueError, RecursionError):
            return True

    @property
    def cert(self):
        return self.local / ("client-tls-kr" if is_kr(self.client_version) else "client-tls")

    def prepare_cert(self):
        # Both launchers hold the profile lock. Restore a swap interrupted between renames.
        previous = self.local / f".{self.cert.name}-previous"
        if previous.exists() and not self.cert.exists():
            previous.rename(self.cert)
        replacing = self.cert.exists()
        if replacing and not launcher_ca_due(self.cert):
            return
        if self.workers or self.bridge_record().get("active"):
            raise SessionIssue("Restore MuMu before changing local certificates.", "Restore MuMu")
        if previous.exists() or self.cert.is_symlink():
            raise ValueError("Check the existing certificate folders before replacing them.")

        self.local.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=self.local) as folder:
            # Generate and verify the whole chain before moving the old keys or Android CA.
            staged = generate(Path(folder) / "cert", version=self.client_version)
            if replacing:
                self.cert.rename(previous)
            try:
                staged.rename(self.cert)
            except OSError:
                if replacing:
                    previous.rename(self.cert)
                raise
            if replacing:
                shutil.rmtree(previous)

    def start(self, cli, target, status, *, launch_game=False):
        if self.workers:
            raise ValueError("Stop this session before starting another.")
        with startup_step("Check the content pack and local account in Setup.", "Open Setup"):
            if not content_status(self.content) or not (self.state / "server.sqlite3").is_file():
                raise ValueError("Import the content pack and account before starting.")
            version = self.client_version = installed_version(self.content)
        if target:
            if not Path(cli).is_file():
                raise SessionIssue("The configured MuMu tool could not be found.", "Locate MuMu")
            with startup_step(f"Could not connect to {target[1]}.", "Refresh MuMu"):
                device = connect_device(cli, target)
            with startup_step(
                f"Could not check the installed game on {target[1]}.", "Refresh MuMu"
            ):
                try:
                    check_build(device, version)
                except SessionIssue as error:
                    if (
                        error.action != "Install APK files"
                        or not (self.content / "installers").is_dir()
                    ):
                        raise
                    packages = imported_apks(self.content)
                    if not packages:
                        raise
                    status("Installing your imported APKs in MuMu…")
                    install_apks(cli, target, packages, version=version)
                    check_build(device, version)
            if self.bridge_record().get("active"):
                raise SessionIssue(
                    "The previous MuMu session still needs restoration.", "Restore MuMu"
                )
        # Server-only preview uses its own ports so the regular installation can keep running.
        ports = DEVICE_PORTS if target else SERVER_ONLY_PORTS
        api, auth, health, panel, cdn = ports
        with startup_step("Could not reserve the local session ports."):
            require_free_ports(list(ports))
        status("Preparing local certificates…")
        with startup_step(
            "Could not prepare the local certificates. Check that Player data is writable.",
            "Open data folder",
        ):
            self.prepare_cert()
        refs = self.content / "reference"
        status("Starting the game backend and resource server…")
        try:
            with startup_step("Could not start the game backend.", log=self.logs / "game.log"):
                self.spawn(
                    "game",
                    [
                        "serve",
                        "--data-dir",
                        self.state,
                        "--reference-dir",
                        refs,
                        "--cert-dir",
                        self.cert,
                        "--api-port",
                        api,
                        "--auth-port",
                        auth,
                        "--status-port",
                        health,
                        "--raid-panel-port",
                        panel,
                    ],
                )
            with startup_step("Could not start the content server.", log=self.logs / "cdn.log"):
                self.spawn(
                    "cdn",
                    [
                        "assets",
                        "--reference-dir",
                        refs,
                        "--resource-root",
                        self.content / "resources/files",
                        "--port",
                        cdn,
                        "--journal",
                        self.local / "cdn-requests.jsonl",
                    ],
                )
            deadline = time.monotonic() + SERVICE_START_SECONDS
            with startup_step("The game backend did not become ready.", log=self.logs / "game.log"):
                self.wait_for(
                    lambda: any(
                        p == api for p, *_ in active_services("game", self.state / "server.sqlite3")
                    ),
                    deadline,
                )
            with startup_step(
                "The content server did not become ready.", log=self.logs / "cdn.log"
            ):
                self.wait_for(
                    lambda: any(p == cdn for p, *_ in active_services("cdn", self.content)),
                    deadline,
                )
            with startup_step("The web panel did not become ready.", log=self.logs / "game.log"):
                with socket.create_connection(("127.0.0.1", panel), timeout=5):
                    pass
            if target:
                with startup_step("The local connection check failed before connecting MuMu."):
                    preflight(self.cert, cdn, version)
                status("Connecting the selected MuMu instance…")
                with startup_step(
                    f"The connection to {target[1]} did not become ready.",
                    log=self.logs / "bridge.log",
                ):
                    self.spawn(
                        "bridge",
                        [
                            "android-bridge",
                            "run",
                            "--mumu-cli",
                            cli,
                            "--index",
                            target[0],
                            "--name",
                            target[1],
                            "--cert-dir",
                            self.cert,
                            "--session-dir",
                            self.bridge,
                            "--cdn-port",
                            cdn,
                            "--client-version",
                            version,
                        ],
                    )
                    self.wait_for(
                        lambda: "BRIDGE READY:"
                        in (self.logs / "bridge.log").read_text(errors="replace"),
                        time.monotonic() + BRIDGE_TIMEOUT_SECONDS,
                    )
                self.game_device = device
            self.panel_port = panel
        except BaseException:
            self.stop()
            raise
        if target and launch_game:
            status(f"Opening Guardian Tales on {target[1]}…")
            self.open_game()

    def open_game(self):
        device = self.game_device
        if not device or not self.panel_port:
            raise RuntimeError("Start a local MuMu session first.")
        self.ensure_alive()
        open_game_activity(device.name, device.adb, self.client_version)

    def wait_for(self, condition, deadline):
        while time.monotonic() < deadline:
            self.ensure_alive()
            if condition():
                return
            time.sleep(0.25)
        raise TimeoutError("The readiness check timed out.")

    def stop(self):
        self.panel_port = None
        self.game_device = None
        # A failed wait must not prevent the remaining services from receiving EOF.
        # Keep ownership of any unconfirmed processes so Stop can safely retry.
        pending = []
        for name, label in (
            ("bridge", "MuMu bridge"),
            ("restore", "MuMu restoration"),
            ("cdn", "content server"),
            ("game", "game backend"),
        ):
            process = self.workers.get(name)
            if process is None:
                continue
            emulator = name in ("bridge", "restore")
            if emulator:
                self._verify_restoration = True
            if _stop_worker(
                process, timeout=BRIDGE_TIMEOUT_SECONDS if emulator else SERVICE_STOP_SECONDS
            ):
                self.workers.pop(name)
            else:
                pending.append(label)

        if pending:
            raise SessionIssue(
                f"Still waiting for {', '.join(pending)}. Retry stopping the session.",
                "Retry stop",
            )
        if self._verify_restoration:
            self._verify_restoration = False
            try:
                active = self.bridge_record().get("active", False)
            except (OSError, ValueError, RecursionError) as error:
                raise SessionIssue(
                    "Services stopped. Cannot read the MuMu recovery record. "
                    "Check local/android-bridge/session.json before playing again.",
                    "Open data folder",
                ) from error
            if active:
                raise SessionIssue(
                    "MuMu still needs restoration before playing again.", "Restore MuMu"
                )

    def restore(self, cli, target):
        if not target or self.workers or not self.bridge_record().get("active"):
            raise ValueError("Select the affected MuMu instance with the local session stopped.")
        args = [
            "android-bridge",
            "restore",
            "--mumu-cli",
            cli,
            "--index",
            target[0],
            "--name",
            target[1],
            "--session-dir",
            self.bridge,
            "--cert-dir",
            self.cert,
            "--client-version",
            self.client_version,
        ]
        self.spawn("restore", args)
        process = self.workers["restore"]
        try:
            result = process.wait(timeout=BRIDGE_TIMEOUT_SECONDS)
        except (OSError, subprocess.SubprocessError) as error:
            # Use the same shutdown and retry path as a stalled play session.
            self.stop()
            raise SessionIssue(
                "Could not confirm MuMu restoration.",
                "Open data folder",
                log=self.logs / "restore.log",
            ) from error
        self.workers.pop("restore")
        process.stdin.close()
        if result or self.needs_recovery():
            raise SessionIssue(
                "Restoration failed. Check restore.log and retry on the original instance.",
                "Restore MuMu",
                log=self.logs / "restore.log",
            )
