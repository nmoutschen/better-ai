"""The advance widths of a font file's printable ASCII characters, read with the standard library only.

show-better lays text out from a table of advance widths (`show/text_widths.py`, in em). A brand theme names its own
font files, and `advances(path)` reads the same table from them: TrueType and CFF OpenType files, and WOFF 1 files,
whose tables are compressed with zlib. A WOFF2 file (Brotli), a font collection and a variable font are refused: a
variable font's widths change with its weight, and the file gives only the default ones.

The widths come from the `hmtx` table, through the `cmap` table (formats 4 and 12), divided by `head.unitsPerEm`. A
character the font does not map takes the font's average width over the characters it does.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

FIRST, LAST = 32, 126  # printable ASCII, as text_widths.py


class FontError(ValueError):
    """The file is not a font this reader takes; the message says why, in a few words."""


def advances(path: Path) -> tuple[float, ...]:
    """The advance width of each character from U+0020 to U+007E, in em."""
    try:
        data = Path(path).read_bytes()
    except OSError as error:
        raise FontError(f"cannot be read ({error.strerror or type(error).__name__})") from None
    tables = _tables(data)
    for tag in ("head", "hhea", "hmtx", "cmap"):
        if tag not in tables:
            raise FontError(f"has no {tag} table")
    if "fvar" in tables:
        raise FontError("is a variable font: give one static file per weight")
    try:
        upem = struct.unpack_from(">H", tables["head"], 18)[0]
        metrics = struct.unpack_from(">H", tables["hhea"], 34)[0]
        glyph_of = _cmap(tables["cmap"])
        hmtx = tables["hmtx"]
        if not upem or not metrics:
            raise FontError("has no units per em or no metrics")

        def width(glyph: int) -> int:
            return struct.unpack_from(">H", hmtx, 4 * min(glyph, metrics - 1))[0]

        found = {c: width(glyph_of[c]) / upem for c in range(FIRST, LAST + 1) if glyph_of.get(c)}
    except struct.error:
        raise FontError("is cut short") from None
    if not found:
        raise FontError("maps none of the printable ASCII characters")
    average = sum(found.values()) / len(found)
    return tuple(found.get(c, average) for c in range(FIRST, LAST + 1))


def _tables(data: bytes) -> dict[str, bytes]:
    head = data[:4]
    if head == b"wOF2":
        raise FontError("is WOFF2, which needs Brotli: give the TTF, OTF or WOFF file")
    if head == b"ttcf":
        raise FontError("is a font collection: give one font file per weight")
    try:
        if head == b"wOFF":
            return _woff(data)
        if head in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
            return _sfnt(data)
    except (struct.error, zlib.error):
        raise FontError("is cut short or damaged") from None
    raise FontError("is not a TTF, OTF or WOFF font")


def _sfnt(data: bytes) -> dict[str, bytes]:
    count = struct.unpack_from(">H", data, 4)[0]
    out = {}
    for i in range(count):
        tag, _, offset, length = struct.unpack_from(">4sIII", data, 12 + 16 * i)
        if offset + length > len(data):
            raise struct.error("table past the end")
        out[tag.decode("latin-1")] = data[offset : offset + length]
    return out


def _woff(data: bytes) -> dict[str, bytes]:
    count = struct.unpack_from(">H", data, 12)[0]
    out = {}
    for i in range(count):
        tag, offset, packed, length, _ = struct.unpack_from(">4sIIII", data, 44 + 20 * i)
        if offset + packed > len(data):
            raise struct.error("table past the end")
        body = data[offset : offset + packed]
        out[tag.decode("latin-1")] = zlib.decompress(body) if packed < length else body
    return out


def _cmap(table: bytes) -> dict[int, int]:
    """Character to glyph, from the best Unicode subtable: format 12, then format 4."""
    count = struct.unpack_from(">H", table, 2)[0]
    subtables = {}
    for i in range(count):
        platform, encoding, offset = struct.unpack_from(">HHI", table, 4 + 8 * i)
        if (platform, encoding) in ((3, 1), (3, 10), (0, 3), (0, 4), (0, 6)) or platform == 0:
            fmt = struct.unpack_from(">H", table, offset)[0]
            subtables.setdefault(fmt, offset)
    if 12 in subtables:
        return _format12(table, subtables[12])
    if 4 in subtables:
        return _format4(table, subtables[4])
    raise FontError("has no Unicode character map of format 4 or 12")


def _format4(table: bytes, at: int) -> dict[int, int]:
    seg = struct.unpack_from(">H", table, at + 6)[0] // 2
    ends = struct.unpack_from(f">{seg}H", table, at + 14)
    starts = struct.unpack_from(f">{seg}H", table, at + 16 + 2 * seg)
    deltas = struct.unpack_from(f">{seg}H", table, at + 16 + 4 * seg)
    ranges_at = at + 16 + 6 * seg
    ranges = struct.unpack_from(f">{seg}H", table, ranges_at)
    out = {}
    for i in range(seg):
        for c in range(max(starts[i], FIRST), min(ends[i], LAST) + 1):
            if ranges[i] == 0:
                glyph = (c + deltas[i]) % 65536
            else:
                where = ranges_at + 2 * i + ranges[i] + 2 * (c - starts[i])
                glyph = struct.unpack_from(">H", table, where)[0]
                glyph = (glyph + deltas[i]) % 65536 if glyph else 0
            out[c] = glyph
    return out


def _format12(table: bytes, at: int) -> dict[int, int]:
    groups = struct.unpack_from(">I", table, at + 12)[0]
    out = {}
    for i in range(groups):
        start, end, glyph = struct.unpack_from(">III", table, at + 16 + 12 * i)
        for c in range(max(start, FIRST), min(end, LAST) + 1):
            out[c] = glyph + c - start
    return out
