"""Flow with a loop: numbered steps in order, an optional loop back to an earlier step, an optional stop box.

Steps run down in the order given, each in a box with its number in a round label. `loop` runs from a step back to an
earlier one in the outer channel, with its label (why the process repeats). `stop` is a box reached from a step by a
labelled exit (when the process ends); it is drawn on linen, and in a terracotta outline when the point names it
(`stop`, or its label).
"""

from __future__ import annotations

import random
import sys

from .. import scene as sc
from ..problem import Problem
from . import _graphkind as gk
from ._common import name_list

KIND = "flow"
NAME = "Flow with a loop"
TASK = "a repeated process"
SIZE = (560, 560)
ORDER = 210  # the kind's place in the library
LIMITS = {"steps": 12, "label": 40, "note": 6}
# What each field of the data means, by its path.
MEANINGS = {
    "steps": "the steps, in order",
    "steps.id": "the name the loop and the stop give it",
    "steps.label": "the step",
    "steps.note": "a few words under it",
    "loop": "a return to an earlier step",
    "loop.from": "the `id` of the step it leaves",
    "loop.to": "the `id` of the earlier step it returns to",
    "loop.label": "why the process repeats",
    "stop": "where the process ends",
    "stop.from": "the `id` of the step it is reached from",
    "stop.exit": "the condition that ends the process, written on the arrow to the stop",
    "stop.label": "what the stop is",
    "stop.note": "a few words under it",
}

STOP = "~stop"  # the id of the stop box inside the layout; a step cannot take it


def _schema():
    label = gk.text(LIMITS["label"])
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["steps"],
        "properties": {
            "steps": {"type": "array", "minItems": 1, "maxItems": LIMITS["steps"], "items": gk.node_schema(LIMITS)},
            "loop": {
                "type": "object",
                "additionalProperties": False,
                "required": ["from", "to", "label"],
                "properties": {"from": gk.ident(), "to": gk.ident(), "label": label},
            },
            "stop": {
                "type": "object",
                "additionalProperties": False,
                "required": ["from", "exit", "label"],
                "properties": {
                    "from": gk.ident(),
                    "exit": label,
                    "label": label,
                    "note": {"type": "string", "minLength": 1, "maxLength": 80},
                },
            },
        },
    }


SCHEMA = _schema()


def _build(data: dict):
    steps = data["steps"]
    nodes = [gk.gr.Node(s["id"], s["label"], s.get("note"), badge=str(i + 1)) for i, s in enumerate(steps)]
    edges = [gk.gr.Edge(a["id"], b["id"]) for a, b in zip(steps, steps[1:], strict=False)]
    if "loop" in data:
        loop = data["loop"]
        edges.append(gk.gr.Edge(loop["from"], loop["to"], loop["label"], loop=True))
    if "stop" in data:
        stop = data["stop"]
        nodes.append(gk.gr.Node(STOP, stop["label"], stop.get("note")))
        edges.append(gk.gr.Edge(stop["from"], STOP, stop["exit"]))
    return nodes, edges, {"direction": "down"}


def laid(data: dict):
    return gk.laid(_build, data)


def check(data: dict, where: str = "data") -> list[Problem]:
    steps = data.get("steps", [])
    ids = [s.get("id") for s in steps]
    found = gk.duplicates(steps, "id", "steps", "id", "give each step its own id")
    for i, sid in enumerate(ids):
        if sid == STOP:
            found.append(Problem(f"steps[{i}].id", f"{sid!r} is taken by the stop box", "use another id"))
    loop, stop = data.get("loop"), data.get("stop")
    if loop:
        for end in ("from", "to"):
            if loop.get(end) not in ids:
                found.append(Problem(f"loop.{end}", f"no step {loop.get(end)!r}", f"steps: {gk.listed(ids)}"))
        if loop.get("from") in ids and loop.get("to") in ids and ids.index(loop["to"]) >= ids.index(loop["from"]):
            found.append(
                Problem(
                    "loop.to", f"{loop['to']!r} is not before {loop['from']!r}", "a loop runs back to an earlier step"
                )
            )
    if stop and stop.get("from") not in ids:
        found.append(Problem("stop.from", f"no step {stop.get('from')!r}", f"steps: {gk.listed(ids)}"))
    return found or gk.drawable(sys.modules[__name__], data)


def scene(data: dict, frame, point: list[str]):
    lay = laid(data)[0]
    names = gk.named(point)
    # the stop box and the steps the point names are outlined by `draw`; the stop is named by "stop" as well
    if "stop" in names and "stop" in data:
        names = names | {STOP}
    stop = data.get("stop")
    if stop and stop["label"] in names:
        names = names | {STOP}
    out = gk.draw(lay, frame, names)
    dx, dy = gk.offset(lay, out)
    if STOP in lay.nodes:
        b = lay.nodes[STOP]
        for r in out.shapes:
            if isinstance(r, sc.Rect) and (r.x, r.y, r.w, r.h) == (b.x + dx, b.y + dy, b.w, b.h):
                r.fill = "surface"
    return out


def text(data: dict, width: int, markdown: bool) -> list[str]:
    steps = data["steps"]
    label = {s["id"]: s["label"] for s in steps}
    lines = [f"{i + 1}. {s['label']}" + (f" ({s['note']})" if s.get("note") else "") for i, s in enumerate(steps)]
    number = {s["id"]: i + 1 for i, s in enumerate(steps)}
    bullet = "- " if markdown else ""
    if "loop" in data:
        loop = data["loop"]
        lines.append(
            f"{bullet}After step {number[loop['from']]} ({label[loop['from']]}): {loop['label']}, back to step {number[loop['to']]} ({label[loop['to']]})."
        )
    if "stop" in data:
        stop = data["stop"]
        note = f" ({stop['note']})" if stop.get("note") else ""
        lines.append(
            f"{bullet}After step {number[stop['from']]} ({label[stop['from']]}): {stop['exit']}, stop: {stop['label']}{note}."
        )
    return lines


def sample(rng: random.Random) -> dict:
    """Random data: short flows, and (one in three) the most steps with every label at its limit."""
    full = rng.random() < 0.34
    n = LIMITS["steps"] if full else rng.randint(1, rng.choice([3, 5, 8, LIMITS["steps"]]))
    names = gk.labels(rng, n, LIMITS["label"], full, unique=False)
    steps = [{"id": f"s{i}", "label": names[i]} for i in range(n)]
    for s in steps:
        if rng.random() < (0.4 if full else 0.1):
            s["note"] = gk.note(rng, LIMITS["note"], full)
    data = {"steps": steps}
    if n > 1 and (full or rng.random() < 0.6):
        a = rng.randrange(1, n) if not full else n - 1
        data["loop"] = {"from": f"s{a}", "to": f"s{rng.randrange(0, a)}", "label": gk.label(rng, LIMITS["label"], full)}
    if full or rng.random() < 0.6:
        stop = {
            "from": f"s{rng.randrange(n) if not full else n - 1}",
            "exit": gk.label(rng, LIMITS["label"], full),
            "label": gk.label(rng, LIMITS["label"], full),
        }
        if full or rng.random() < 0.4:
            stop["note"] = gk.note(rng, LIMITS["note"], full)
        data["stop"] = stop
    return data


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a step, by its id or label, or the stop, as `stop` or by its label."""
    stop = data.get("stop")
    steps = [(s.get("id"), s["label"]) for s in data["steps"]]
    return name_list([*steps, *([("stop", stop["label"])] if stop else [])])
