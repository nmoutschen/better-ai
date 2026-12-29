"""Tree: a whole and its parts, with the count of each.

The root sits on top, its branches in a row below, and each branch lists its leaves under it, a link drawn from the
branch to every leaf. A branch with more leaves than shown says "+N more" after the last one. The root and each branch
carry the count of the leaves they hold, from the leaves shown and the `more` the data names.

The drawing keeps its own geometry (a root, a row of columns and a text list under each): the layered layout of
`graph.py` has no place for a list of leaves under a node.
"""

from __future__ import annotations

import random

from ..problem import Problem
from ..scene import Box, Path, Rect, Scene, Text, text_width
from ._common import name_list, too_wide
from ._sample import fit_text

KIND = "tree"
NAME = "Tree"
TASK = "a whole and its parts"
SIZE = (600, 420)
ORDER = 180  # the kind's place in the library
LIMITS = {"items": 30, "label": 40, "root": 40, "unit": 20, "branches": 30, "leaves": 30}
# What each field of the data means, by its path.
MEANINGS = {
    "root": "the whole",
    "unit": "what the counts count",
    "branches": "its parts",
    "branches.label": "the part",
    "branches.leaves": "what it holds, listed under it",
    "branches.more": "how many more it holds than the leaves listed",
}

M = 12  # the drawing keeps this far from the frame
ROOT_H, BRANCH_H = 54, 64
COL_GAP = 16
LEAF_PITCH = 32
LEAF_INDENT = 34  # a leaf's text starts this far in from its column's left


def _schema():
    label = {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["root", "branches"],
        "properties": {
            "root": {"type": "string", "minLength": 1, "maxLength": LIMITS["root"]},
            "unit": {"type": "string", "minLength": 1, "maxLength": LIMITS["unit"]},
            "branches": {
                "type": "array",
                "minItems": 1,
                "maxItems": LIMITS["branches"],
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["label", "leaves"],
                    "properties": {
                        "label": label,
                        "leaves": {"type": "array", "maxItems": LIMITS["leaves"], "items": label},
                        "more": {"type": "integer", "minimum": 0, "maximum": 99999},
                    },
                },
            },
        },
    }


SCHEMA = _schema()


ROOT_MAX, LABEL_MAX = 520, 380  # the widest root (19 bold) and branch or leaf (15) that a column holds


def check(data: dict, where: str = "data") -> list[Problem]:
    found = [too_wide("root", data["root"], 19, 700, ROOT_MAX)]
    for i, b in enumerate(data["branches"]):
        found.append(too_wide(f"branches[{i}].label", b["label"], 15, 700, LABEL_MAX))
        for j, leaf in enumerate(b["leaves"]):
            found.append(too_wide(f"branches[{i}].leaves[{j}]", leaf, 15, 400, LABEL_MAX))
    return [p for p in found if p]


def _unit(data):
    return data.get("unit") or "items"


def _noun(n, unit):
    """`unit` in the plural, or its singular for one: "1 component", "2 components"."""
    if n != 1:
        return f"{n} {unit}"
    if unit.endswith("ies"):
        one = unit[:-3] + "y"
    elif unit.endswith(("ses", "xes", "ches", "shes")):
        one = unit[:-2]
    elif unit.endswith("s") and not unit.endswith(("ss", "is", "us")):
        one = unit[:-1]
    else:
        one = unit  # not a plain plural: keep the word whole rather than guess
    return f"1 {one}"


def _count(branch):
    return len(branch["leaves"]) + branch.get("more", 0)


def scene(data: dict, frame: Box, point: list[str]) -> Scene:
    named = set(point)
    unit = _unit(data)
    branches = data["branches"]
    total = sum(_count(b) for b in branches)
    root_text = f"{data['root']} ({total})"

    widths = []  # each column's width
    for b in branches:
        top = max(text_width(b["label"], 15, 700), text_width(_noun(_count(b), unit), 14)) + 28
        leaves = [text_width(x, 15) for x in b["leaves"]]
        if b.get("more"):
            leaves.append(text_width(f"+{b['more']} more", 15))
        below = LEAF_INDENT + max(leaves, default=0) + 12
        widths.append(max(130, top, below))
    root_w = max(180, text_width(root_text, 19, 700) + 32)
    row_w = sum(widths) + COL_GAP * (len(widths) - 1)
    content = max(row_w, root_w)
    w = max(frame.w, content + 2 * M)
    left = (w - content) / 2 + (content - row_w) / 2  # the row's left edge, centred
    xs = []
    x = left
    for cw in widths:
        xs.append(x)
        x += cw + COL_GAP
    root_cx = (xs[0] + xs[-1] + widths[-1]) / 2
    root_x = root_cx - root_w / 2

    out = Scene(Box(0, 0, w, frame.h))
    root_y = M
    branch_y = root_y + ROOT_H + 56
    bus_y = root_y + ROOT_H + 28

    def lit(name):
        return name in named

    out.add(
        Rect(
            root_x,
            root_y,
            root_w,
            ROOT_H,
            fill="background",
            stroke="highlight" if lit(data["root"]) else "border",
            width=2 if lit(data["root"]) else 1,
            role="point" if lit(data["root"]) else "node",
        )
    )
    out.add(
        Text(
            root_cx,
            root_y + ROOT_H / 2 + 0.3 * 19,
            root_text,
            19,
            700,
            fill="heading",
            anchor="middle",
            role="value",
            attrs={"data-value": f"{data['root']}: {_noun(total, unit)}"},
        )
    )
    bottom = branch_y + BRANCH_H
    for b, bx, cw in zip(branches, xs, widths, strict=True):
        cx = bx + cw / 2
        pts = [(root_cx, root_y + ROOT_H)]
        if abs(cx - root_cx) > 0.01:
            pts += [(root_cx, bus_y), (cx, bus_y)]
        pts.append((cx, branch_y))
        out.add(Path(pts, stroke="border", width=1.5, role="link"))
        hot = lit(b["label"])
        out.add(
            Rect(
                bx,
                branch_y,
                cw,
                BRANCH_H,
                fill="background",
                stroke="highlight" if hot else "border",
                width=2 if hot else 1,
                role="point" if hot else "node",
            )
        )
        out.add(Text(cx, branch_y + 28, b["label"], 15, 700, fill="heading", anchor="middle"))
        out.add(
            Text(
                cx,
                branch_y + 50,
                _noun(_count(b), unit),
                14,
                anchor="middle",
                role="value",
                attrs={"data-value": f"{b['label']}: {_noun(_count(b), unit)}"},
            )
        )
        rows = list(b["leaves"]) + ([f"+{b['more']} more"] if b.get("more") else [])
        for k, leaf in enumerate(rows):
            base = branch_y + BRANCH_H + 24 + k * LEAF_PITCH
            mid = base - 5
            more = bool(b.get("more")) and k == len(rows) - 1
            if not more:
                end = bx + LEAF_INDENT - 6
                out.add(
                    Path([(bx + 14, branch_y + BRANCH_H), (bx + 14, mid), (end, mid)], stroke="border", role="link")
                )
            if not more and lit(leaf):
                tw = text_width(leaf, 15)
                out.add(
                    Rect(
                        bx + LEAF_INDENT - 6,
                        mid - 12,
                        tw + 12,
                        24,
                        fill=None,
                        stroke="highlight",
                        width=2,
                        role="point",
                    )
                )
            attrs = {"data-value": f"{b['label']}: {b['more']} more"} if more else {}
            out.add(
                Text(
                    bx + LEAF_INDENT,
                    base,
                    leaf,
                    15,
                    fill="muted" if more else "ink",
                    role="value" if more else "leaf",
                    attrs=attrs,
                )
            )
            bottom = max(bottom, base + 10)
    out.frame = Box(0, 0, w, bottom + M)
    return out


def text(data: dict, width: int, markdown: bool) -> list[str]:
    unit = _unit(data)
    total = sum(_count(b) for b in data["branches"])
    lines = [f"{data['root']} ({_noun(total, unit)})"]
    for b in data["branches"]:
        shown = ", ".join(b["leaves"])
        more = f" and {b['more']} more" if b.get("more") else ""
        body = f"{shown}{more}" if shown else f"{b.get('more', 0)} more"
        lines.append(f"{'- ' if markdown else ''}{b['label']} ({_noun(_count(b), unit)}): {body}")
    return lines


def sample(rng: random.Random) -> dict:
    """Small trees, one with 30 branches, one with a branch of 30 leaves, and the longest labels."""
    mode = rng.choice(["small", "small", "wide", "tall", "long"])
    label_len = 40 if mode == "long" else rng.choice([6, 12, 40])

    def lab(weight):
        return fit_text(rng, label_len, 15, weight, LABEL_MAX - 1)

    if mode == "wide":
        n_branches, leaves = 30, lambda: rng.randint(0, 2)
    elif mode == "tall":
        n_branches, leaves = rng.randint(2, 5), lambda: rng.choice([0, 30, 5])
    elif mode == "long":
        n_branches, leaves = rng.randint(1, 4), lambda: rng.randint(1, 4)
    else:
        n_branches, leaves = rng.randint(1, 6), lambda: rng.randint(0, 6)
    branches = []
    for i in range(n_branches):
        k = leaves()
        if mode == "wide" and i == 0:
            k = 30
        b = {"label": lab(700), "leaves": [lab(400) for j in range(k)]}
        if rng.random() < 0.4:
            b["more"] = rng.choice([1, 8, 99999])
        branches.append(b)
    root = (
        fit_text(rng, 40, 19, 700, ROOT_MAX - 1) if mode == "long" else rng.choice(["Library", "Everything", lab(700)])
    )
    data = {"root": root, "branches": branches}
    if rng.random() < 0.6:
        data["unit"] = rng.choice(["components", "papers", "u" * 20])
    return data


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: the root, a branch or a leaf, by its label."""
    return name_list([data["root"], *(x for b in data["branches"] for x in (b["label"], *b["leaves"]))])
