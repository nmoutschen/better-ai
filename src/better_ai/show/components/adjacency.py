"""Adjacency matrix: entities in rows and columns, a filled cell where the row's entity links to the column's.

A caption above the grid says what a filled cell means ("a filled cell: the row uses the column"), from the `verb` of
the data. A highlighted entity has its row and its column outlined. Each filled cell carries `data-value`.
"""

from __future__ import annotations

import random

from ..problem import Problem
from ..scene import Box, Rect, Scene, text_width
from ._common import PITCH, block_height, name_list, outline, put, put_lines, wrap
from ._sample import longest, unique
from .matrix import M

KIND = "adjacency"
NAME = "Adjacency matrix"
TASK = "many connections"
SIZE = (560, 510)
ORDER = 170  # the kind's place in the library
LIMITS = {"items": 30, "entities": 30, "links": 900, "label": 40, "verb": 30}
# What each field of the data means, by its path.
MEANINGS = {
    "verb": "what a filled cell means, as the row's entity <verb> the column's, such as uses",
    "entities": "the entities, the same in the rows and the columns",
    "links": "one filled cell per link",
    "links.from": "the row's entity, one of `entities`",
    "links.to": "the column's entity, one of `entities`",
}

PITCH_MAX, PITCH_MIN = 70, 44


def _schema():
    label = {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["verb", "entities", "links"],
        "properties": {
            "verb": {"type": "string", "minLength": 1, "maxLength": LIMITS["verb"]},
            "entities": {"type": "array", "minItems": 1, "maxItems": LIMITS["entities"], "items": label},
            "links": {
                "type": "array",
                "maxItems": LIMITS["links"],
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["from", "to"],
                    "properties": {"from": label, "to": label},
                },
            },
        },
    }


SCHEMA = _schema()


def check(data: dict, where: str = "data") -> list[tuple[str, str, str | None]]:
    found: list[tuple[str, str, str | None]] = []
    ents = data.get("entities", [])
    for i, e in enumerate(ents):
        if ents.index(e) != i:
            found.append((f"entities[{i}]", f"duplicate entity {e!r}", "each entity once"))
    seen = set()
    for i, link in enumerate(data.get("links", [])):
        for end in ("from", "to"):
            if link.get(end) not in ents:
                found.append((f"links[{i}].{end}", f"no entity {link.get(end)!r}", ", ".join(ents)))
        key = (link.get("from"), link.get("to"))
        if key in seen:
            found.append((f"links[{i}]", f"the link {key[0]!r} to {key[1]!r} is listed twice", "each link once"))
        seen.add(key)
    return [Problem(*p) for p in found]


def scene(data: dict, frame: Box, point: list[str]) -> Scene:
    ents = data["entities"]
    n = len(ents)
    named = set(point)
    caption = f"a filled cell: the row {data['verb']} the column"
    row_w = min(200, max([80] + [text_width(e, 15, 700) + 12 for e in ents]))
    floor = max(block_height(wrap(e, 15, row_w - 14, 700), 15) for e in ents) + 10  # a row label fits its row

    def pitch(width):
        return max(PITCH_MIN, min(PITCH_MAX, (width - 2 * M - row_w) / n), floor)

    def height(s):
        heads = max(block_height(wrap(e, 13, s - 8, 700), 13) for e in ents)
        return M + 4 + 14 + PITCH + 8 + heads + 10 + n * s + M + 4

    # Cells grow with a wider frame only while the grid still fits the frame's height, and never shrink below their
    # size at the preferred width: a box at least as large as the preferred drawing always holds it.
    least, s = pitch(SIZE[0]), pitch(frame.w)
    while s > least and height(s) > frame.h:
        s = max(least, s - 1)
    w = max(frame.w, 2 * M + row_w + n * s, text_width(caption, 14) + 2 * M)
    out = Scene(Box(0, 0, w, frame.h))
    y = put(out, M + 4, M + 4, caption, 14, fill="muted", role="caption") + 8
    heads = [wrap(e, 13, s - 8, 700) for e in ents]
    head_h = max(block_height(h, 13) for h in heads)
    ox = M + row_w
    for j, lines in enumerate(heads):
        put_lines(out, ox + j * s + s / 2, y, lines, 13, weight=700, anchor="middle", fill="heading", role="column")
    oy = y + head_h + 10
    linked = {(link["from"], link["to"]) for link in data["links"]}
    for i, r in enumerate(ents):
        lab = wrap(r, 15, row_w - 14, 700)
        put_lines(
            out,
            ox - 8,
            oy + i * s + (s - block_height(lab, 15)) / 2,
            lab,
            15,
            weight=700,
            anchor="end",
            fill="heading",
            role="row",
        )
        for j, c in enumerate(ents):
            on = (r, c) in linked
            attrs = {"data-value": f"{r} {data['verb']} {c}"} if on else {}
            out.add(
                Rect(
                    ox + j * s,
                    oy + i * s,
                    s,
                    s,
                    fill="series-1" if on else "background",
                    stroke="rule",
                    role="cell",
                    attrs=attrs,
                )
            )
    for k, e in enumerate(ents):
        if e in named:
            outline(out, Box(ox - row_w + 2, oy + k * s, row_w + n * s - 2, s), 3)
            outline(out, Box(ox + k * s, oy, s, n * s), 3)
    out.frame = Box(0, 0, w, oy + n * s + M + 4)
    return out


def text(data: dict, width: int, markdown: bool) -> list[str]:
    lines = [f"A link means the row {data['verb']} the column."]
    for e in data["entities"]:
        to = [link["to"] for link in data["links"] if link["from"] == e]
        lines.append(f"{'- ' if markdown else ''}{e} {data['verb']} {', '.join(to) if to else 'nothing'}")
    return lines


def sample(rng: random.Random) -> dict:
    """Random data: small cases, and (one in three) 30 entities with the longest labels and every one of the 900
    links, or a share of them."""
    full = rng.random() < 0.34
    n = LIMITS["entities"] if full else rng.choice([1, 2, 4, 6, 10, 20, 30, rng.randint(1, 30)])
    ents = unique(rng, n, LIMITS["label"] if full else rng.choice([10, 20, 40]), full)
    share = 1 if full and rng.random() < 0.5 else rng.choice([0.05, 0.2, 0.5])
    links = [{"from": a, "to": b} for a in ents for b in ents if rng.random() < share]
    verb = longest(rng, LIMITS["verb"]) if full else rng.choice(["uses", "depends on", "calls", "cites"])
    return {"verb": verb, "entities": ents, "links": links}


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: an entity, by its name: its row and its column."""
    return name_list(data["entities"])
