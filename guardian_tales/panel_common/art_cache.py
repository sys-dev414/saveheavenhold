# SPDX-License-Identifier: Apache-2.0
"""Reuse rendered artwork across dashboard processes and local restarts."""

import hashlib
import json
import os
import re
import stat
import tempfile
import threading
import time
from contextlib import suppress
from pathlib import Path

# Larger renders still reach the browser but bypass the optional disk cache.
MAX_CACHED_ART = 32 * 1024 * 1024


_DAY = 86400
_swept = {}
_sweep_lock = threading.Lock()


def _prune(directory, current):
    """Sweep a single cache shard at most once per day per process."""
    now = time.time()
    with _sweep_lock:
        if now - _swept.get(directory, 0) < _DAY:
            return
        _swept[directory] = now
    with os.scandir(directory) as entries:
        for entry in entries:
            if entry.name == current:
                continue
            if re.fullmatch("[0-9a-f]{62}", entry.name):
                age = 30 * _DAY
            elif re.fullmatch(r"[.]render-[a-z0-9_]{8}[.]tmp", entry.name):
                age = _DAY
            else:
                continue
            with suppress(OSError):
                info = entry.stat(follow_symlinks=False)
                if stat.S_ISREG(info.st_mode) and info.st_mtime < now - age:
                    os.unlink(entry.path)


def _refresh(target, root, shard, info):
    if info.st_mtime < time.time() - _DAY and info.st_nlink == 1:
        with suppress(OSError, RuntimeError):
            if target.resolve() == root.resolve() / shard / target.name:
                os.utime(target)


def cached_art(source, variant, revision, render):
    """Keep one atomically replaced entry per source and output variant."""
    root = Path(
        os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    )
    identity = json.dumps([os.path.normcase(str(source.resolve())), variant]).encode()
    key = hashlib.sha256(identity).hexdigest()
    shard = Path("guardian-tales-local") / "panel-art" / key[:2]
    target = root / shard / key[2:]
    # Bump the format revision when a renderer or its layout changes.
    stamp = hashlib.sha256(json.dumps([1, revision]).encode()).digest()
    try:
        with target.open("rb") as stream:
            if stream.read(len(stamp)) == stamp:
                checksum = stream.read(32)
                info = os.fstat(stream.fileno())
                size = info.st_size - stream.tell()
                if 0 < size <= MAX_CACHED_ART:
                    data = stream.read(size + 1)
                    if len(data) == size and hashlib.sha256(data).digest() == checksum:
                        _refresh(target, root, shard, info)
                        return data
    except OSError:
        pass

    data = render()
    if not 0 < len(data) <= MAX_CACHED_ART:
        return data
    temporary = None
    try:
        # Skip maintenance and writes through redirected application directories.
        if target.parent.resolve() != root.resolve() / shard:
            return data
        target.parent.mkdir(parents=True, exist_ok=True)
        with suppress(OSError):
            _prune(target.parent, target.name)
        with tempfile.NamedTemporaryFile(
            dir=target.parent, prefix=".render-", suffix=".tmp", delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(stamp)
            stream.write(hashlib.sha256(data).digest())
            stream.write(data)
        temporary.replace(target)
    except (OSError, RuntimeError):
        # Read-only or full cache directories still allow normal rendering.
        pass
    finally:
        if temporary is not None:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
    return data
