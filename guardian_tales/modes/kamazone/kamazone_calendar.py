# SPDX-License-Identifier: Apache-2.0
"""Shared calendar rules for current and archived Kama-ZONE seasons."""

from datetime import datetime

FIELDS = ("From", "To", "RewardUntil")
REGION = "KakaoGlobal"


def timestamp(value):
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError("Invalid Kama-ZONE calendar timestamp")
    date = datetime.fromisoformat(value)
    if date.utcoffset() is None:
        raise ValueError("Kama-ZONE calendar requires timezone-aware timestamps")
    return date


def one(rows, key, value):
    found = [r for r in rows if isinstance(r, dict) and r.get(key) == value]
    if len(found) != 1:
        raise ValueError(f"Kama-ZONE requires one {key}={value}")
    return found[0]
