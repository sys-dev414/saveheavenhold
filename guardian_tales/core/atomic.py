# SPDX-License-Identifier: Apache-2.0
"""Atomic file publication for local data and selections."""

import json
import os
import tempfile
import time
from pathlib import Path


def atomic_replace(source, target):
    """Keep atomic publication while tolerating brief Windows sharing locks."""
    for attempt in range(6):
        try:
            return os.replace(source, target)
        except PermissionError as error:
            if getattr(error, "winerror", None) not in (32, 33) or attempt == 5:
                raise
            time.sleep(0.05 * (attempt + 1))


def atomic_write(path, data):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".dka-", delete=False) as stream:
            temporary = stream.name
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        atomic_replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            os.unlink(temporary)


def write_catalog_json(path: Path, value: object, *, ensure_ascii: bool = True) -> None:
    """Preserve the dump writer's compact JSON and platform text line endings."""
    text = json.dumps(value, ensure_ascii=ensure_ascii, separators=(",", ":"))
    atomic_write(path, (text + os.linesep).encode("utf-8"))
