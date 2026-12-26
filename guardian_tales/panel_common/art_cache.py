# SPDX-License-Identifier: Apache-2.0
"""Reuse rendered artwork across dashboard processes and local restarts."""

import hashlib
import json
import os
import tempfile
from contextlib import suppress
from pathlib import Path

# Larger renders still reach the browser but bypass the optional disk cache.
MAX_CACHED_ART = 32 * 1024 * 1024


def cached_art(source, variant, revision, render):
    """Keep one atomically replaced entry per source and output variant."""
    root = Path(
        os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    )
    identity = json.dumps([os.path.normcase(str(source.resolve())), variant]).encode()
    key = hashlib.sha256(identity).hexdigest()
    target = root / "guardian-tales-local" / "panel-art" / key[:2] / key[2:]
    # Bump the format revision when a renderer or its layout changes.
    stamp = hashlib.sha256(json.dumps([1, revision]).encode()).digest()
    try:
        with target.open("rb") as stream:
            if stream.read(len(stamp)) == stamp:
                checksum = stream.read(32)
                size = os.fstat(stream.fileno()).st_size - stream.tell()
                if 0 < size <= MAX_CACHED_ART:
                    data = stream.read(size + 1)
                    if len(data) == size and hashlib.sha256(data).digest() == checksum:
                        return data
    except OSError:
        pass

    data = render()
    if not 0 < len(data) <= MAX_CACHED_ART:
        return data
    temporary = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(stamp)
            stream.write(hashlib.sha256(data).digest())
            stream.write(data)
        temporary.replace(target)
    except OSError:
        # Read-only or full cache directories still allow normal rendering.
        pass
    finally:
        if temporary is not None:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
    return data
