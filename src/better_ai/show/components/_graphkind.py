"""What the graph kinds (concept, route, flow, lanes) share: schema parts, the cached layout, drawing with the point
named, the checks every graph needs, and the random text of their samples.

A kind builds `(nodes, edges, options)` from its data; `laid` lays them out once per data (`check`, `scene` and the
spec's own collision check all ask for it) and `draw` draws the layout with the items the point names outlined.
"""

from __future__ import annotations

import json
import random
from dataclasses import replace
from functools import lru_cache

from .. import graph as gr
from .. import scene as sc
from ..problem import Problem

WIDE = ["W", "M", "WM", "MW", "WWM", "MMW", "WMWM"]
BANK = (
    "run model case judge page record source check cost time budget review trial option flow agent reader task "
    "component canvas value comment spec server log writes reads picks draws checks places holds sends"
).split()


def ident(limit: int = 40) -> dict:
    return {"type": "string", "minLength": 1, "maxLength": limit}


def text(limit: int) -> dict:
    return {"type": "string", "minLength": 1, "maxLength": limit}


def node_schema(limits: dict, extra: dict | None = None, required: tuple = (), note: bool = True) -> dict:
    """An item with an id, a label and an optional note, and the kind's own fields."""
    props = {
        "id": ident(),
        "label": text(limits["label"]),
        "note": {"type": "string", "minLength": 1, "maxLength": 80},
    }
    if not note:
        del props["note"]
    props.update(extra or {})
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["id", "label", *required],
        "properties": props,
    }


def link_schema(limits: dict, label_required: bool) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["from", "to", *(["label"] if label_required else [])],
        "properties": {"from": ident(), "to": ident(), "label": text(limits["label"])},
    }


def listed(names) -> str:
    names = list(dict.fromkeys(names))
    return ", ".join(names[:12]) + (", ..." if len(names) > 12 else "")


# ---------- checks ----------


def duplicates(items: list, field: str, where: str, what: str, hint: str) -> list[Problem]:
    found, seen = [], {}
    for i, item in enumerate(items):
        value = item.get(field)
        if value in seen:
            found.append(
                Problem(
                    f"{where}[{i}].{field}", f"duplicate {what} {value!r} (the same as {where}[{seen[value]}])", hint
                )
            )
        seen.setdefault(value, i)
    return found


def references(links: list, ids: list[str], where: str, what: str) -> list[Problem]:
    found = []
    for i, link in enumerate(links):
        for end in ("from", "to"):
            if link.get(end) not in ids:
                found.append(Problem(f"{where}[{i}].{end}", f"no {what} {link.get(end)!r}", f"{what}s: {listed(ids)}"))
        if link.get("from") == link.get("to") and link.get("from") in ids:
            found.append(Problem(f"{where}[{i}]", f"links {link['from']!r} to itself", "link two different items"))
    return found


def drawable(module, data: dict) -> list[Problem]:
    """What the layout and the drawing say about data that passed the other checks: the first problem, and what to
    change. Run last, since it needs data whose references hold."""
    try:
        found = sc.problems(module.scene(data, sc.Box(0, 0, *module.SIZE), []))
    except ValueError as err:
        return [Problem("", f"cannot be laid out: {err}", "fewer or other links")]
    if found:
        return [
            Problem("", f"cannot be drawn without a collision: {found[0]}", "fewer links, or shorter labels and notes")
        ]
    return []


# ---------- layout and drawing ----------


@lru_cache(maxsize=64)
def _laid(builder, key: str):
    nodes, edges, options = builder(json.loads(key))
    return gr.layout(nodes, edges, **options), nodes, edges, options


def laid(builder, data: dict):
    """`(layout, nodes, edges, options)` of the data; the same answer for the same data."""
    return _laid(builder, json.dumps(data, sort_keys=True))


def named(point) -> set[str]:
    return set(point or ())


def draw(lay: gr.Layout, frame: sc.Box, point) -> sc.Scene:
    """The layout drawn, with each node the point names (by id or by label) outlined in terracotta. The frame is as
    wide as the frame given or the drawing, and as high as the drawing."""
    names = named(point)
    specs = {i: replace(n, point=n.point or n.id in names or n.label in names) for i, n in lay.specs.items()}
    return gr.draw(replace(lay, specs=specs), sc.Box(0, 0, frame.w, 0))


def offset(lay: gr.Layout, scene: sc.Scene) -> tuple[float, float]:
    """Where the layout's origin lies in the drawn scene (the drawing is centred in a wider frame)."""
    return (scene.frame.w - lay.w) / 2, (scene.frame.h - lay.h) / 2


# ---------- samples ----------


def words(rng: random.Random, low: int, high: int, cap: int, wide: bool | None = None) -> str:
    """Random words, `low` to `high` of them, at most `cap` characters, never empty; about one text in four is made of
    wide letters (W and M), the widest the font draws."""
    if wide is None:
        wide = rng.random() < 0.25
    out = " ".join(rng.choice(WIDE if wide else BANK) for _ in range(rng.randint(low, high)))
    return (out[:cap].rstrip() or "a")[:cap]


def plain(rng: random.Random, cap: int) -> str:
    """Ordinary words filling exactly `cap` characters."""
    out = ""
    while len(out) < cap:
        out += rng.choice(BANK) + " "
    return out[:cap].rstrip().ljust(cap, "e")


def longest(rng: random.Random, cap: int) -> str:
    """A text of exactly `cap` characters: runs of wide letters, or (one in three) ordinary words."""
    if rng.random() < 0.33:
        return plain(rng, cap)
    if rng.random() < 0.5:
        return ("WM" * cap)[:cap]
    out = ""
    while len(out) < cap:
        out += rng.choice(WIDE) + " "
    out = out[:cap]
    return out[:-1] + "W" if out.endswith(" ") else out


def label(rng: random.Random, cap: int, full: bool, taken=()) -> str:
    """A label of varied length (exactly `cap` wide characters when `full`), different from each in `taken`."""
    for _ in range(40):
        out = longest(rng, cap) if full else words(rng, 1, 4, rng.choice([8, 16, 28, cap]))
        if out not in taken:
            return out
    return f"{out[: cap - 3]} {len(taken)}"[:cap]


def labels(rng: random.Random, n: int, cap: int, full: bool, unique: bool = True) -> list[str]:
    out: list[str] = []
    for i in range(n):
        if unique:
            suffix = f" {i + 1}"
            out.append((longest(rng, cap - len(suffix)) if full else label(rng, cap - len(suffix), False)) + suffix)
        else:
            out.append(label(rng, cap, full))
    return out


def note(rng: random.Random, cap: int, full: bool) -> str:
    n = cap if full else rng.randint(1, cap)
    return " ".join(rng.choice(WIDE if full else BANK) for _ in range(n))
