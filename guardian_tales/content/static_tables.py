# SPDX-License-Identifier: Apache-2.0
"""Read, validate and encode the client static table format."""

import base64
import hashlib
import struct
from array import array
from functools import lru_cache
from types import MappingProxyType

from guardian_tales.runtime.packet_reader import MAX_PACKET, lz4_block, read_lz4_sequences

try:
    from lz4 import block as native_lz4
except (ImportError, OSError):
    native_lz4 = None

MAX_STATIC = 64 * 1024 * 1024


def digest(data):
    return base64.b64encode(hashlib.sha256(data).digest()).decode("ascii")


def record_bytes(name, content):
    return base64.b64decode(content, validate=True) if name.endswith("-bin") else content.encode()


def compress(data):
    """Encode a bounded block, using native LZ4 for full-size startup tables."""
    if not 0 < len(data) <= MAX_STATIC:
        raise ValueError("Static table text exceeds its preparation limit")
    if native_lz4 is not None and len(data) > MAX_PACKET:
        # A cold start can transform the 55 MB Korean table multiple times.
        block = native_lz4.compress(data, mode="high_compression", compression=3, store_size=False)
        if len(block) + 4 > MAX_PACKET - 1024:
            raise ValueError("Prepared static tables exceed the existing packet limit")
        return block + struct.pack("<I", len(data))
    out = bytearray()
    positions = array("i", [-1]) * 65536
    anchor = at = 0
    end = len(data) - 5

    def extra(length):
        while length >= 255:
            out.append(255)
            length -= 255
        out.append(length)

    while at <= len(data) - 12:
        word = struct.unpack_from("<I", data, at)[0]
        key = ((word * 2654435761) & 0xFFFFFFFF) >> 16
        previous = positions[key]
        positions[key] = at
        if (
            previous < 0
            or at - previous > 65535
            or data[previous : previous + 4] != data[at : at + 4]
        ):
            at += 1
            continue
        length = 4
        while (
            at + length + 64 <= end
            and data[previous + length : previous + length + 64]
            == data[at + length : at + length + 64]
        ):
            length += 64
        while at + length < end and data[previous + length] == data[at + length]:
            length += 1
        literals = at - anchor
        out.append((min(literals, 15) << 4) | min(length - 4, 15))
        if literals >= 15:
            extra(literals - 15)
        out.extend(data[anchor:at])
        out.extend(struct.pack("<H", at - previous))
        if length >= 19:
            extra(length - 19)
        at += length
        anchor = at
    literals = len(data) - anchor
    out.append(min(literals, 15) << 4)
    if literals >= 15:
        extra(literals - 15)
    out.extend(data[anchor:])
    out.extend(struct.pack("<I", len(data)))
    if len(out) > MAX_PACKET - 1024:
        raise ValueError("Prepared static tables exceed the existing packet limit")
    return bytes(out)


@lru_cache(maxsize=1)
def korean_wire_body(body):
    """Restore the blank record separators and final empty record from KR 3.59."""
    lines, entries = records(decode(body))
    if not entries or "__checksum__" not in entries:
        raise ValueError("Missing overall KR static table checksum")
    # Keep revisions and checksums from the final offline overrides intact.
    blocks = ("".join(lines[i : i + 4]).rstrip("\r\n") for i, _, _ in entries.values())
    return compress(("\n\n".join(blocks) + "\n\n\n\n").encode())


def decode(body):
    if not 5 <= len(body) <= MAX_PACKET:
        raise ValueError("Invalid external static table body size")
    expected = struct.unpack("<I", body[-4:])[0]
    block = body[:-4]
    if native_lz4 is not None:
        # Preserve our bounds and match-offset rules before passing local data to liblz4.
        read_lz4_sequences(block, expected, limit=MAX_STATIC)
        try:
            raw = native_lz4.decompress(block, uncompressed_size=expected)
        except native_lz4.LZ4BlockError:
            # Some supported legacy blocks end in a match instead of a literal run.
            pass
        else:
            if len(raw) == expected:
                return raw
    return lz4_block(block, expected, limit=MAX_STATIC)


def records(raw):
    lines = raw.decode("utf-8").splitlines(keepends=True)
    result = {}
    for at in range(0, len(lines), 4):
        if all(not line.strip() for line in lines[at:]):
            break
        if at + 3 >= len(lines):
            raise ValueError("Incomplete static table record")
        name, content, version, checksum = (s.rstrip("\r\n") for s in lines[at : at + 4])
        if not name or name in result or digest(record_bytes(name, content)) != checksum:
            raise ValueError("Invalid static table name or content checksum")
        revision = int(version)
        if not 0 <= revision <= 0x7FFFFFFF:
            raise ValueError("Invalid static table revision")
        result[name] = (at, content, revision)
    return lines, result


@lru_cache(maxsize=1)
def source_tables(body):
    """Share one verified, read-only stock catalog across mode readers."""
    return MappingProxyType(records(decode(body))[1])
