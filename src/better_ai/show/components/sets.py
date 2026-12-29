"""Linear sets: items in several categories, with the matrix marks: a yes or no per item and set.

Each item names the sets it is in. The scene draws a round mark per item and set, so a reader sees which items are in
all sets, in none, or in some. Each mark carries `data-value` (`<item>, <set>: yes` or no).
"""

from __future__ import annotations

import random

from ..problem import Problem
from ..scene import Box, Line, Mark, Scene, text_width
from ._common import block_height, name_list, outline, put_lines, wrap
from ._sample import unique
from .matrix import M

KIND = "sets"
NAME = "Linear sets"
TASK = "items in several categories"
SIZE = (560, 400)
ORDER = 190  # the kind's place in the library
LIMITS = {"items": 30, "sets": 6, "in": 6, "label": 40}
# What each field of the data means, by its path.
MEANINGS = {
    "sets": "the categories",
    "items": "the items",
    "items.label": "the item",
    "items.in": "each category it is in, one of `sets`; empty when it is in none",
}

CW = 100  # a set column
R = 13  # the radius of a mark


def _schema():
    label = {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["sets", "items"],
        "properties": {
            "sets": {"type": "array", "minItems": 1, "maxItems": LIMITS["sets"], "items": label},
            "items": {
                "type": "array",
                "minItems": 1,
                "maxItems": LIMITS["items"],
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["label", "in"],
                    "properties": {"label": label, "in": {"type": "array", "maxItems": LIMITS["in"], "items": label}},
                },
            },
        },
    }


SCHEMA = _schema()


def check(data: dict, where: str = "data") -> list[tuple[str, str, str | None]]:
    found: list[tuple[str, str, str | None]] = []
    sets = data.get("sets", [])
    for i, s in enumerate(sets):
        if sets.index(s) != i:
            found.append((f"sets[{i}]", f"duplicate set {s!r}", "each set once"))
    labels: list[str] = []
    for i, item in enumerate(data.get("items", [])):
        if item.get("label") in labels:
            found.append(
                (f"items[{i}].label", f"duplicate item {item['label']!r}", "each item once, so a highlight names one")
            )
        labels.append(item.get("label"))
        for k, s in enumerate(item.get("in", [])):
            if s not in sets:
                found.append((f"items[{i}].in[{k}]", f"no set {s!r}", ", ".join(sets)))
    return [Problem(*p) for p in found]


def scene(data: dict, frame: Box, point: list[str]) -> Scene:
    sets, items = data["sets"], data["items"]
    n = len(sets)
    named = set(point)
    label_w = min(220, max([100] + [text_width(i["label"], 14) + 12 for i in items]))
    w = max(frame.w, M + label_w + n * CW + M)
    free = w - (M + label_w + n * CW + M)
    cw = CW + min(free / n, 60)
    label_w += free - min(free / n, 60) * n
    x0 = M + label_w
    out = Scene(Box(0, 0, w, frame.h))
    y = M + 4
    heads = [wrap(s, 14, cw - 12, 700) for s in sets]
    for j, lines in enumerate(heads):
        put_lines(out, x0 + j * cw + cw / 2, y, lines, 14, weight=700, anchor="middle", fill="heading", role="set")
    y += max(block_height(h, 14) for h in heads) + 10
    out.add(Line(M, y, w - M, y, stroke="ink", width=1.5))
    for item in items:
        lab = wrap(item["label"], 14, label_w - 12)
        h = max(2 * R + 16, 12 + block_height(lab, 14) + 8)
        put_lines(out, M + 4, y + (h - block_height(lab, 14)) / 2, lab, 14, fill="ink", role="item")
        for j, s in enumerate(sets):
            mark = "yes" if s in item["in"] else "no"
            out.add(
                Mark(
                    x0 + j * cw + cw / 2,
                    y + h / 2,
                    R,
                    mark,
                    attrs={"data-value": f"{item['label']}, {s}: {mark}", "data-item": item["label"], "data-set": s},
                )
            )
        y += h
        out.add(Line(M, y, w - M, y, stroke="rule", width=1))
        if item["label"] in named:
            outline(out, Box(M, y - h, w - 2 * M, h))
    out.frame = Box(0, 0, w, y + 14)
    return out


def text(data: dict, width: int, markdown: bool) -> list[str]:
    sets = data["sets"]
    lines = [f"Sets: {', '.join(sets)}."]
    for item in data["items"]:
        member = [s for s in sets if s in item["in"]]
        said = ", ".join(member) if member else "no set"
        lines.append(f"{'- ' if markdown else ''}{item['label']}: in {said}")
    return lines


def sample(rng: random.Random) -> dict:
    """Random data: small cases, and (one in three) 6 sets and 30 items with the longest labels, in wide letters."""
    full = rng.random() < 0.34
    sets = unique(
        rng, LIMITS["sets"] if full else rng.choice([1, 2, 3, 3, 4, 6, rng.randint(1, 6)]), 40 if full else 28, full
    )
    n = LIMITS["items"] if full else rng.choice([1, 3, 6, 12, 30, rng.randint(1, 30)])
    return {
        "sets": sets,
        "items": [
            {"label": label, "in": [s for s in sets if full or rng.random() < 0.5]}
            for label in unique(rng, n, LIMITS["label"], full)
        ],
    }


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: an item, by its label."""
    return name_list(item["label"] for item in data["items"])
