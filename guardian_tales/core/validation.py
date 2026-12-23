# SPDX-License-Identifier: Apache-2.0
"""Strict checks for integer fields in game data."""

from .limits import INT_MAX


def integer(value, maximum=INT_MAX, minimum=0):
    return type(value) is int and minimum <= value <= maximum
