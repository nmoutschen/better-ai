"""Structure map: the sections of a long document in reading order down a column, each with its share of the text, and
the relations between sections drawn to the side with their labels.

Reading order is a sand arrow from each section to the next; a relation is an ink arrow with a label. The drawing
keeps its own square routes (D15): each relation leaves the section's right side and runs in a channel of its own,
right of every label, so that no line crosses a label; a relation that runs back up the column has role "loop".
"""

from __future__ import annotations

import math
import random

from ..problem import Problem
from ..scene import ASCENT, Box, Path, Rect, Scene, Text, text_width
from ._common import name_list, too_wide
from ._numbers import fmt
from ._numbers import total as exact_total
from ._sample import fit_text

KIND = "structure"
NAME = "Structure map"
TASK = "a long document"
SIZE = (560, 640)
ORDER = 200  # the kind's place in the library
LIMITS = {"items": 30, "label": 40, "sections": 30, "relations": 30, "relation": 30}
# What each field of the data means, by its path.
MEANINGS = {
    "sections": "the sections of the document, in reading order",
    "sections.label": "the section heading",
    "sections.share": "its share of the text, in percent",
    "relations": "how sections relate, drawn to the side",
    "relations.from": "the `label` of a section",
    "relations.to": "the `label` of a section",
    "relations.label": "the relation, such as gives the evidence for",
}

SECTION_MAX, RELATION_MAX = 480, 280  # the widest section name (18 bold) and relation label (15) that fit


def _schema():
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["sections"],
        "properties": {
            "sections": {
                "type": "array",
                "minItems": 1,
                "maxItems": LIMITS["sections"],
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["label", "share"],
                    "properties": {
                        "label": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
                        "share": {"type": "number", "minimum": 0, "maximum": 100},
                    },
                },
            },
            "relations": {
                "type": "array",
                "maxItems": LIMITS["relations"],
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["from", "to", "label"],
                    "properties": {
                        "from": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
                        "to": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
                        "label": {"type": "string", "minLength": 1, "maxLength": LIMITS["relation"]},
                    },
                },
            },
        },
    }


SCHEMA = _schema()


def _pct(v) -> str:
    return f"{fmt(v)}%"


def check(data: dict, where: str = "data") -> list[Problem]:
    found: list[Problem | None] = []
    secs = data["sections"]
    labels = [s["label"] for s in secs]
    for i, s in enumerate(secs):
        if labels.index(s["label"]) != i:
            found.append(Problem(f"sections[{i}].label", f"duplicate section {s['label']!r}", "each section once"))
        found.append(too_wide(f"sections[{i}].label", s["label"], 18, 700, SECTION_MAX))
    total = exact_total(s["share"] for s in secs)
    if total > 100.5:
        found.append(Problem("sections", f"the shares add up to {_pct(total)}", "at most 100%"))
    seen = set()
    for i, r in enumerate(data.get("relations", [])):
        for end in ("from", "to"):
            if r[end] not in labels:
                found.append(Problem(f"relations[{i}].{end}", f"no section {r[end]!r}", ", ".join(labels)))
        if r["from"] == r["to"]:
            found.append(Problem(f"relations[{i}]", f"{r['from']!r} is related to itself", "two different sections"))
        key = (r["from"], r["to"])
        if key in seen:
            found.append(Problem(f"relations[{i}]", f"{key[0]!r} to {key[1]!r} is listed twice", "each relation once"))
        seen.add(key)
        found.append(too_wide(f"relations[{i}].label", r["label"], 15, 400, RELATION_MAX))
    found = [p for p in found if p]
    return found


M = 12  # the drawing keeps this far from the frame
PAD = 16  # a section's name keeps this far from its sides
MIN_W, BASE_H = 170, 66
GAP = 48  # between two sections: the reading arrow's length
PORT_SEP = 28  # relations leave and enter a section's right side this far apart: a label fits between two
CHANNEL_SEP = 16
LABEL_GAP = 8  # a relation's label starts this far from the section


def scene(data: dict, frame: Box, point: list[str]) -> Scene:
    named = set(point)
    secs = data["sections"]
    index = {s["label"]: i for i, s in enumerate(secs)}
    notes = [f"{_pct(s['share'])} of the text" for s in secs]
    bw = max(
        MIN_W,
        *(max(text_width(s["label"], 18, 700), text_width(n, 14)) + 2 * PAD for s, n in zip(secs, notes, strict=True)),
    )
    bw = 2 * math.ceil(bw / 2)
    rels = [(index[r["from"]], index[r["to"]], r["label"]) for r in data.get("relations", [])]

    # The ports on each section's right side, ordered by the section at the other end.
    ports: list[list] = [[] for _ in secs]
    for k, (a, b, _) in enumerate(rels):
        ports[a].append((b, 0, k))
        ports[b].append((a, 1, k))
    heights = [max(BASE_H, 28 + (len(p) - 1) * PORT_SEP) for p in ports]
    tops, y = [], float(M)
    for h in heights:
        tops.append(y)
        y += h + GAP
    bottom = y - GAP
    port_y = {}
    for i, plist in enumerate(ports):
        mid = tops[i] + heights[i] / 2
        for n, (_, end, k) in enumerate(sorted(plist)):
            port_y[(k, end)] = mid + (n - (len(plist) - 1) / 2) * PORT_SEP

    label_w = max((text_width(lab, 15) for *_, lab in rels), default=0)
    first = LABEL_GAP + label_w + 24  # the first channel is right of every label
    order = sorted(range(len(rels)), key=lambda k: (abs(rels[k][1] - rels[k][0]), min(rels[k][:2]), k))
    channel = {k: first + n * CHANNEL_SEP for n, k in enumerate(order)}
    content = bw + (max(channel.values()) + 12 if rels else 0)
    w = max(frame.w, content + 2 * M)
    left = (w - content) / 2
    right = left + bw

    out = Scene(Box(0, 0, w, bottom + M), direction="down")
    for i, s in enumerate(secs):
        hot = s["label"] in named
        out.add(
            Rect(
                left,
                tops[i],
                bw,
                heights[i],
                fill="background",
                stroke="highlight" if hot else "border",
                width=2 if hot else 1,
                role="point" if hot else "node",
            )
        )
        cy = tops[i] + heights[i] / 2
        top = cy - (18 + 6 + 14) / 2
        out.add(Text(left + bw / 2, top + ASCENT * 18, s["label"], 18, 700, fill="heading", anchor="middle"))
        out.add(
            Text(
                left + bw / 2,
                top + 24 + ASCENT * 14,
                notes[i],
                14,
                anchor="middle",
                role="value",
                attrs={"data-value": f"{s['label']}: {notes[i]}"},
            )
        )
        if i:
            cx = left + bw / 2
            out.add(
                Path([(cx, tops[i - 1] + heights[i - 1]), (cx, tops[i])], stroke="border", arrow=True, role="reading")
            )
    for k, (a, b, lab) in enumerate(rels):
        y0, y1, x = port_y[(k, 0)], port_y[(k, 1)], right + channel[k]
        out.add(
            Path(
                [(right, y0), (x, y0), (x, y1), (right, y1)],
                stroke="ink",
                arrow=True,
                role="loop" if b < a else "relation",
            )
        )
        out.add(Text(right + LABEL_GAP, y0 - 6, lab, 15, fill="muted", role="relation"))
    return out


def text(data: dict, width: int, markdown: bool) -> list[str]:
    lines = []
    for s in data["sections"]:
        lines.append(f"{'- ' if markdown else ''}{s['label']}: {_pct(s['share'])} of the text")
    for r in data.get("relations", []):
        lines.append(f"{'- ' if markdown else ''}{r['from']} {r['label']} {r['to']}")
    return lines


def sample(rng: random.Random) -> dict:
    """Small maps, one with 30 sections and 30 relations, and labels of the longest length that fits."""
    mode = rng.choice(["small", "small", "full", "long", "dense"])
    n = 30 if mode in ("full", "dense") else rng.randint(1, 8)
    size = 40 if mode == "long" else rng.choice([8, 14, 40])
    labels = []
    for i in range(n):
        lab = fit_text(rng, size, 18, 700, SECTION_MAX - 1)
        while lab in labels:
            lab = f"{lab[: max(size - 3, 1)]}{i}".strip()[:40]
        labels.append(lab)
    cuts = sorted(rng.random() for _ in range(n - 1))
    shares = [100 * (b - a) for a, b in zip([0, *cuts], [*cuts, 1], strict=True)]
    shares = [round(x, 1) for x in shares]
    shares = [min(x, 100) for x in shares]
    while sum(shares) > 100:
        shares[shares.index(max(shares))] -= 0.1
        shares = [round(x, 1) for x in shares]
    data = {"sections": [{"label": a, "share": s} for a, s in zip(labels, shares, strict=True)]}
    if n >= 2:
        pairs = [(a, b) for a in labels for b in labels if a != b]
        k = 30 if mode == "dense" else rng.randint(0, min(6, len(pairs)))
        rels = []
        for a, b in rng.sample(pairs, min(k, len(pairs))):
            lab = fit_text(rng, 30 if mode in ("dense", "long") else rng.choice([8, 24]), 15, 400, RELATION_MAX - 1)
            rels.append({"from": a, "to": b, "label": lab})
        if rels:
            data["relations"] = rels
    return data


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a section, by its label."""
    return name_list(s["label"] for s in data["sections"])
