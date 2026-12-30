"""Swimlanes: actors as lanes, steps in order each in its actor's lane, handoffs between the lanes.

Lanes are rows when the direction is right (the default) and columns when it is down. Step n links to step n + 1; a
link that crosses lanes is a handoff. The steps the point names are outlined in terracotta.
"""

from __future__ import annotations

import random
import sys

from ..problem import Problem
from . import _graphkind as gk
from ._common import name_list

KIND = "lanes"
NAME = "Swimlanes"
TASK = "who does each step"
SIZE = (920, 440)
ORDER = 220  # the kind's place in the library
LIMITS = {"actors": 6, "steps": 16, "label": 40, "note": 6}
# What each field of the data means, by its path.
MEANINGS = {
    "actors": "who acts, one lane each",
    "actors.id": "the name the steps give it",
    "actors.label": "the actor",
    "steps": "the steps, in order; each leads to the next",
    "steps.id": "a short name a highlight can use",
    "steps.label": "the step",
    "steps.note": "a few words under it",
    "steps.actor": "the `id` of the actor who does it",
    "direction": "the way the steps run, `right` (the default, lanes as rows) or `down` (lanes as columns)",
}


def _schema():
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["actors", "steps"],
        "properties": {
            "actors": {
                "type": "array",
                "minItems": 2,
                "maxItems": LIMITS["actors"],
                "items": gk.node_schema(LIMITS, note=False),
            },
            "steps": {
                "type": "array",
                "minItems": 1,
                "maxItems": LIMITS["steps"],
                "items": gk.node_schema(LIMITS, {"actor": gk.ident()}, required=("actor",)),
            },
            "direction": {"enum": ["down", "right"]},
        },
    }


SCHEMA = _schema()


def _build(data: dict):
    lane = {a["id"]: a["label"] for a in data["actors"]}
    steps = data["steps"]
    nodes = [gk.gr.Node(s["id"], s["label"], s.get("note"), lane=lane[s["actor"]]) for s in steps]
    edges = [gk.gr.Edge(a["id"], b["id"]) for a, b in zip(steps, steps[1:], strict=False)]
    return nodes, edges, {"direction": data.get("direction", "right"), "lanes": [a["label"] for a in data["actors"]]}


def laid(data: dict):
    return gk.laid(_build, data)


def check(data: dict, where: str = "data") -> list[Problem]:
    actors, steps = data.get("actors", []), data.get("steps", [])
    ids = [a.get("id") for a in actors]
    found = gk.duplicates(actors, "id", "actors", "id", "give each actor its own id")
    found += gk.duplicates(actors, "label", "actors", "actor", "one lane per actor")
    found += gk.duplicates(steps, "id", "steps", "id", "give each step its own id")
    for i, step in enumerate(steps):
        if step.get("actor") not in ids:
            found.append(Problem(f"steps[{i}].actor", f"no actor {step.get('actor')!r}", f"actors: {gk.listed(ids)}"))
    return found or gk.drawable(sys.modules[__name__], data)


def scene(data: dict, frame, point: list[str]):
    names = gk.named(point)
    for actor in data["actors"]:  # naming an actor names all its steps
        if actor["id"] in names or actor["label"] in names:
            names |= {s["id"] for s in data["steps"] if s["actor"] == actor["id"]}
    return gk.draw(laid(data)[0], frame, names)


def text(data: dict, width: int, markdown: bool) -> list[str]:
    who = {a["id"]: a["label"] for a in data["actors"]}
    steps = data["steps"]
    lines = [
        f"{i + 1}. {s['label']}: {who[s['actor']]}" + (f" ({s['note']})" if s.get("note") else "")
        for i, s in enumerate(steps)
    ]
    bullet = "- " if markdown else ""
    for i, (a, b) in enumerate(zip(steps, steps[1:], strict=False)):
        if a["actor"] != b["actor"]:
            lines.append(f"{bullet}Handoff after step {i + 1}: {who[a['actor']]} to {who[b['actor']]}.")
    return lines


def sample(rng: random.Random) -> dict:
    """Random data: small processes, and (one in three) the most actors and steps with every label at its limit."""
    full = rng.random() < 0.34
    k = LIMITS["actors"] if full else rng.randint(2, rng.choice([3, 4, LIMITS["actors"]]))
    n = LIMITS["steps"] if full else rng.randint(1, rng.choice([4, 8, LIMITS["steps"]]))
    names = gk.labels(rng, k, LIMITS["label"], full)
    actors = [{"id": f"a{i}", "label": names[i]} for i in range(k)]
    steps = [
        {"id": f"s{i}", "label": gk.label(rng, LIMITS["label"], full), "actor": f"a{rng.randrange(k)}"}
        for i in range(n)
    ]
    for s in steps:
        if rng.random() < (0.3 if full else 0.1):
            s["note"] = gk.note(rng, LIMITS["note"], full)
    data = {"actors": actors, "steps": steps}
    if rng.random() < 0.3:
        data["direction"] = rng.choice(["down", "right"])
    return data


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a step, by its id or label, or an actor, by its id or label, which names
    all of its steps."""
    acting = {s["actor"] for s in data["steps"]}  # an actor with no step has nothing to outline
    actors = [a for a in data["actors"] if a["id"] in acting]
    return name_list((it.get("id"), it["label"]) for it in [*data["steps"], *actors])
