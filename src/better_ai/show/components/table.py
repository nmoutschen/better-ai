"""Table: exact values in rows and columns; numeric columns right-aligned, the highlighted cell outlined.

A point names a cell as "<first cell of the row> / <column label>", or a whole row by its first cell. Each value
carries `data-value`.
"""

from __future__ import annotations

import random

from ..problem import Problem
from ..scene import Box, Line, Scene, text_width
from ._common import Fixed, block_height, markdown_table, name_list, outline, put_lines, wrap
from ._numbers import fmt
from ._sample import longest, unique
from .matrix import M

KIND = "table"
NAME = "Table"
TASK = "exact values"
SIZE = (560, 360)
ORDER = 50  # the kind's place in the library
LIMITS = {"items": 30, "rows": 30, "columns": 8, "label": 40, "cell": 40}
# What each field of the data means, by its path.
MEANINGS = {
    "columns": "the columns, in order",
    "columns.label": "the column heading",
    "columns.numeric": "`true` when the column holds numbers: it is aligned right",
    "rows": "one list of cells per row, one cell per column; the first cell names the row",
}


def _schema():
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["columns", "rows"],
        "properties": {
            "columns": {
                "type": "array",
                "minItems": 1,
                "maxItems": LIMITS["columns"],
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["label"],
                    "properties": {
                        "label": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
                        "numeric": {"type": "boolean"},
                    },
                },
            },
            "rows": {
                "type": "array",
                "minItems": 1,
                "maxItems": LIMITS["items"],
                "items": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": LIMITS["columns"],
                    "items": {"type": ["string", "number"], "maxLength": LIMITS["cell"]},
                },
            },
        },
    }


SCHEMA = _schema()


def _cell(v) -> str:
    return fmt(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)


def check(data: dict, where: str = "data") -> list[tuple[str, str, str | None]]:
    found: list[tuple[str, str, str | None]] = []
    cols = data.get("columns", [])
    for i, row in enumerate(data.get("rows", [])):
        if len(row) != len(cols):
            found.append((f"rows[{i}]", f"{len(row)} cells for {len(cols)} columns", "one cell per column"))
            continue
        for j, v in enumerate(row):
            if isinstance(v, float) and v != v or v in (float("inf"), float("-inf")):
                found.append((f"rows[{i}][{j}]", "not a finite number", "a finite number or text"))
            elif not str(v).strip():
                found.append((f"rows[{i}][{j}]", "an empty cell", "text or a number; write a dash for none"))
            elif cols[j].get("numeric") and not any(ch.isdigit() for ch in str(v)):
                found.append(
                    (
                        f"rows[{i}][{j}]",
                        f"{str(v)!r} in a numeric column holds no digit",
                        "a number, with its unit if any",
                    )
                )
    firsts = [_cell(r[0]) for r in data.get("rows", []) if r]
    for i, f in enumerate(firsts):
        if firsts.index(f) != i:
            found.append(
                (f"rows[{i}][0]", f"duplicate row name {f!r}", "first cells differ, so a highlight names one row")
            )
    return [Problem(*p) for p in found]


def scene(data: dict, frame: Box, point: list[str]) -> Scene:
    cols = data["columns"]
    rows = [[_cell(v) for v in r] for r in data["rows"]]
    n = len(cols)
    named = set(point)
    base = [max([text_width(cols[j]["label"], 15, 700)] + [text_width(r[j], 15) for r in rows]) + 24 for j in range(n)]
    cap = max(120.0, (frame.w - 2 * M) / n)
    widths = [min(b, max(cap, 120.0)) for b in base]
    w = max(frame.w, 2 * M + sum(widths))
    spare = (w - 2 * M - sum(widths)) / n
    widths = [x + spare for x in widths]
    xs = [M]
    for x in widths:
        xs.append(xs[-1] + x)
    out = Scene(Box(0, 0, w, frame.h))

    def edge(j):  # where the text of column j sits
        return (xs[j + 1] - 10, "end") if cols[j].get("numeric") else (xs[j] + 10, "start")

    y = M + 6
    heads = [wrap(c["label"], 15, widths[j] - 20, 700) for j, c in enumerate(cols)]
    for j, lines in enumerate(heads):
        x, anchor = edge(j)
        put_lines(
            out,
            x,
            y,
            lines,
            15,
            weight=700,
            anchor=anchor,
            fill="heading",
            attrs={"data-value": cols[j]["label"]},
            role="column",
        )
    y += max(block_height(h, 15) for h in heads) + 10
    out.add(Line(M, y, w - M, y, stroke="ink", width=1.5))
    for row in rows:
        cells = [wrap(v, 15, widths[j] - 20) for j, v in enumerate(row)]
        h = max(block_height(c, 15) for c in cells) + 22
        for j, lines in enumerate(cells):
            x, anchor = edge(j)
            put_lines(
                out,
                x,
                y + 11 + (h - 22 - block_height(lines, 15)) / 2,
                lines,
                15,
                anchor=anchor,
                fill="ink",
                weight=400,
                attrs={
                    "data-value": f"{row[0]}, {cols[j]['label']}: {row[j]}" if j else f"{cols[0]['label']}: {row[0]}"
                },
            )
        y += h
        out.add(Line(M, y, w - M, y, stroke="rule", width=1))
        if row[0] in named:
            outline(out, Box(M, y - h, w - 2 * M, h))
        for j in range(1, n):
            if f"{row[0]} / {cols[j]['label']}" in named:
                outline(out, Box(xs[j] + 3, y - h + 3, widths[j] - 6, h - 6))
    out.frame = Box(0, 0, w, y + M + 6)
    return out


def text(data: dict, width: int, markdown: bool) -> list[str]:
    cols = [c["label"] for c in data["columns"]]
    rows = [[_cell(v) for v in r] for r in data["rows"]]
    if markdown:
        return markdown_table(cols, rows)
    ws = [max(len(c), *(len(r[j]) for r in rows)) for j, c in enumerate(cols)]
    right = [bool(c.get("numeric")) for c in data["columns"]]

    def line(r):
        return "  ".join(v.rjust(ws[j]) if right[j] else v.ljust(ws[j]) for j, v in enumerate(r)).rstrip()

    return [Fixed(line(r)) for r in [cols, *rows]]


def sample(rng: random.Random) -> dict:
    """Random data: small cases, and (one in three) 8 columns and 30 rows with every text at its limit, in wide
    letters."""
    full = rng.random() < 0.34
    n = LIMITS["columns"] if full else rng.choice([1, 2, 3, 4, 6, 8, rng.randint(1, 8)])
    labels = unique(rng, n, LIMITS["label"] if full else rng.choice([8, 16, 40]), full)
    numeric = [j > 0 and (full or rng.random() < 0.6) for j in range(n)]
    cols = [{"label": lab, **({"numeric": True} if num else {})} for lab, num in zip(labels, numeric, strict=True)]
    rows = []
    count = LIMITS["rows"] if full else rng.choice([1, 3, 5, 10, 30, rng.randint(1, 30)])
    for name in unique(rng, count, LIMITS["cell"] if full else rng.choice([10, 40]), full):
        row = [name]
        for j in range(1, n):
            if numeric[j]:
                if full:
                    row.append("8" + longest(rng, LIMITS["cell"] - 1))
                else:
                    row.append(
                        rng.choice(["$%.2f", "%.1f", "%d", "%.0f%%", "%.3f"]) % (rng.random() * 10 ** rng.randint(0, 6))
                    )
            else:
                row.append(longest(rng, LIMITS["cell"]) if full else unique(rng, 1, rng.choice([6, 20, 40]))[0])
        rows.append(row[:n])
    return {"columns": cols, "rows": rows}


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a row, by its first cell, or one cell, as `<first cell> / <column
    label>`."""
    cols = [c["label"] for c in data["columns"]]
    names = [_cell(row[0]) for row in data["rows"]]
    return name_list([x for name in names for x in (name, *(f"{name} / {c}" for c in cols[1:]))])
