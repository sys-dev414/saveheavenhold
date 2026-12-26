# SPDX-License-Identifier: Apache-2.0
"""Shared request checks for the game mode editors."""

from guardian_tales.core.validation import integer


def require_revision(body: object, message: str, *, text: bool = False) -> None:
    revision = body.get("revision") if isinstance(body, dict) else None
    valid = isinstance(revision, str) if text else integer(revision)
    if not valid:
        raise ValueError(message)
