"""Minimal readers for Apple iWork (.pages) IWA archives: Snappy and protobuf.

IWA files are a sequence of chunks: a zero byte, a 3-byte little-endian length,
then raw Snappy data. The decompressed stream holds length-prefixed ArchiveInfo
messages, each followed by the payloads its MessageInfo entries describe.
Only the generic protobuf wire format is decoded; field meanings used by
pages.py come from the public iWork archive descriptions and are validated
against real files in tests.
"""
from __future__ import annotations

from typing import Dict, Iterator, List, Tuple

MAX_DECOMPRESSED = 200 * 1024 * 1024


class IWAError(ValueError):
    pass


def _varint(data: bytes, pos: int) -> Tuple[int, int]:
    result = shift = 0
    while True:
        if pos >= len(data):
            raise IWAError("truncated varint")
        b = data[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, pos
        shift += 7
        if shift > 70:
            raise IWAError("varint too long")


def snappy_decompress(data: bytes) -> bytes:
    length, pos = _varint(data, 0)
    if length > MAX_DECOMPRESSED:
        raise IWAError("decompressed size too large")
    out = bytearray()
    n = len(data)
    while pos < n:
        tag = data[pos]
        pos += 1
        kind = tag & 3
        if kind == 0:  # literal
            size = tag >> 2
            if size >= 60:
                extra = size - 59
                size = int.from_bytes(data[pos:pos + extra], "little")
                pos += extra
            size += 1
            out += data[pos:pos + size]
            pos += size
            continue
        if kind == 1:
            size = ((tag >> 2) & 7) + 4
            offset = ((tag >> 5) << 8) | data[pos]
            pos += 1
        elif kind == 2:
            size = (tag >> 2) + 1
            offset = int.from_bytes(data[pos:pos + 2], "little")
            pos += 2
        else:
            size = (tag >> 2) + 1
            offset = int.from_bytes(data[pos:pos + 4], "little")
            pos += 4
        if offset == 0 or offset > len(out):
            raise IWAError("bad snappy offset")
        start = len(out) - offset
        for i in range(size):  # may overlap
            out.append(out[start + i])
        if len(out) > MAX_DECOMPRESSED:
            raise IWAError("decompressed size too large")
    if len(out) != length:
        raise IWAError("snappy length mismatch")
    return bytes(out)


def iwa_decompress(data: bytes) -> bytes:
    pos, out = 0, bytearray()
    while pos < len(data):
        if data[pos] != 0:
            raise IWAError("unknown IWA chunk type")
        size = int.from_bytes(data[pos + 1:pos + 4], "little")
        pos += 4
        out += snappy_decompress(data[pos:pos + size])
        pos += size
        if len(out) > MAX_DECOMPRESSED:
            raise IWAError("decompressed size too large")
    return bytes(out)


def parse_message(data: bytes) -> Dict[int, List]:
    """Decode one protobuf message into {field: [values]} (bytes for length-delimited)."""
    fields: Dict[int, List] = {}
    pos, n = 0, len(data)
    while pos < n:
        key, pos = _varint(data, pos)
        field, wire = key >> 3, key & 7
        if wire == 0:
            value, pos = _varint(data, pos)
        elif wire == 1:
            value = data[pos:pos + 8]
            pos += 8
        elif wire == 2:
            size, pos = _varint(data, pos)
            value = data[pos:pos + size]
            pos += size
        elif wire == 5:
            value = data[pos:pos + 4]
            pos += 4
        else:
            raise IWAError("unsupported wire type")
        if pos > n:
            raise IWAError("truncated field")
        fields.setdefault(field, []).append(value)
    return fields


def iter_objects(stream: bytes) -> Iterator[Tuple[int, int, bytes]]:
    """Yield (object identifier, message type, payload) for every message in a stream."""
    pos, n = 0, len(stream)
    while pos < n:
        size, pos = _varint(stream, pos)
        info = parse_message(stream[pos:pos + size])
        pos += size
        identifier = info.get(1, [0])[0]
        for raw in info.get(2, []):
            msg = parse_message(raw)
            mtype = msg.get(1, [0])[0]
            length = msg.get(3, [0])[0]
            yield identifier, mtype, stream[pos:pos + length]
            pos += length
