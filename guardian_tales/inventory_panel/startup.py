# SPDX-License-Identifier: Apache-2.0
"""Prepare optional display readers and manage one inventory per dashboard."""

import site
import subprocess
import sys
from importlib import import_module, invalidate_caches
from pathlib import Path
from threading import Lock

from guardian_tales.panel_common.artwork import decoder_available

from .application import InventoryApplication

# Also declared by the panel-art extra. Bare checkouts lack installed package metadata.
PANEL_ART_REQUIREMENTS = ("UnityPy>=1.25.4,<2", "xxhash>=3.5,<5")


def display_readers_available():
    try:
        import_module("xxhash")
    except (ImportError, OSError):
        return False
    return decoder_available()


def ensure_display_readers():
    if display_readers_available():
        return
    print(
        "Installing the inventory artwork and name readers in this Python environment.",
        file=sys.stderr,
    )
    try:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "--disable-pip-version-check",
                "install",
                "--no-input",
                *PANEL_ART_REQUIREMENTS,
            ],
            check=True,
        )
        # A first user-site install can create a directory missing from the startup path.
        if site.ENABLE_USER_SITE:
            user_site = site.getusersitepackages()
            if user_site not in sys.path and Path(user_site).is_dir():
                site.addsitedir(user_site)
        invalidate_caches()
        if display_readers_available():
            return
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"Inventory display setup failed: {error}", file=sys.stderr)
    print(
        "Opening the inventory panel with placeholders. "
        "Run the same command again to retry inventory display setup.",
        file=sys.stderr,
    )


class InventoryProvider:
    """Hold the startup lock until all editors are ready, including on concurrent first visits."""

    def __init__(self, database, references, prepare_inventory=None):
        self.database = database
        self.references = references
        self.prepare_inventory = prepare_inventory
        self._inventory = None
        self._lock = Lock()

    def get(self):
        with self._lock:
            if self._inventory is None:
                if self.database is None:
                    raise ValueError("This dashboard has no working game save.")
                if self.prepare_inventory is not None:
                    self.prepare_inventory()
                    self.prepare_inventory = None
                self._inventory = InventoryApplication(self.database, self.references)
            return self._inventory

    def close_preview(self):
        with self._lock:
            if self._inventory is not None:
                self._inventory.close_preview()
