# SPDX-License-Identifier: Apache-2.0
"""Launcher startup errors, console options and local port checks."""

import errno
import os
import socket
import subprocess
import sys
from contextlib import contextmanager
from typing import NamedTuple


class ServicePorts(NamedTuple):
    api: int
    auth: int
    health: int
    panel: int
    cdn: int


DEVICE_PORTS = ServicePorts(10100, 10500, 17657, 17658, 18081)
SERVER_ONLY_PORTS = ServicePorts(19100, 19500, 19657, 19658, 19881)
SERVICE_START_SECONDS = 120
SERVICE_STOP_SECONDS = 30
BRIDGE_TIMEOUT_SECONDS = 180


class SessionIssue(RuntimeError):
    """A session failure with a recovery action the launcher can offer."""

    def __init__(self, message, action, *, log=None):
        super().__init__(message)
        self.log = log if log and log.is_file() else None
        self.action = "Open log" if self.log else action


@contextmanager
def startup_step(description, action="Retry", *, log=None):
    try:
        yield
    except SessionIssue:
        raise
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        raise SessionIssue(f"{description} {error}", action, log=log) from error


def hidden_console():
    if os.name != "nt":
        return {}
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return {"startupinfo": info, "creationflags": subprocess.CREATE_NEW_CONSOLE}


def _bind_local_probe(test, address):
    try:
        test.bind(address)
    except OSError as error:
        if sys.platform != "darwin" or error.errno != errno.EADDRINUSE:
            raise
        # macOS also returns EADDRINUSE while a closed session drains in TIME_WAIT.
        # Check for a live listener first: SO_REUSEADDR alone can shadow a wildcard listener.
        with socket.socket() as client:
            client.settimeout(0.5)
            if client.connect_ex(address) != errno.ECONNREFUSED:
                raise
        test.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        test.bind(address)


def require_free_ports(ports):
    for port in ports:
        with socket.socket() as test:
            if os.name == "nt":
                test.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                _bind_local_probe(test, ("127.0.0.1", port))
            except OSError as exc:
                raise ValueError(
                    f"Port {port} is in use. Close the other service using that port, then retry."
                ) from exc
