"""Concept map: concepts and the labelled relations between them; every link reads as a true sentence.

Each link is "<source> <label> <target>" (`Reader's task picks Component`): a link without a label is refused, since a
reader cannot tell what it claims. The layout is `graph.py`'s: links run forward through their own gaps, a cycle's
last link runs back in an outer channel. The concepts the point names are outlined in terracotta.
"""

from __future__ import annotations

import random
import sys

from ..problem import Problem
from . import _graphkind as gk
from ._common import name_list

KIND = "concept"
NAME = "Concept map"
TASK = "how ideas relate"
SIZE = (470, 530)
ORDER = 150  # the kind's place in the library
LIMITS = {"concepts": 16, "links": 24, "label": 40, "note": 6}
# What each field of the data means, by its path.
MEANINGS = {
    "concepts": "the ideas",
    "concepts.id": "the name links give it",
    "concepts.label": "the idea",
    "concepts.note": "a few words under it",
    "links": "the relations; each reads as `<from> <label> <to>`",
    "links.from": "the `id` of a concept",
    "links.to": "the `id` of a concept",
    "links.label": "the relation, such as causes",
    "direction": "the way the map runs, `down` (the default) or `right`",
}


def _schema():
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["concepts", "links"],
        "properties": {
            "concepts": {
                "type": "array",
                "minItems": 2,
                "maxItems": LIMITS["concepts"],
                "items": gk.node_schema(LIMITS),
            },
            "links": {
                "type": "array",
                "minItems": 1,
                "maxItems": LIMITS["links"],
                "items": gk.link_schema(LIMITS, label_required=True),
            },
            "direction": {"enum": ["down", "right"]},
        },
    }


SCHEMA = _schema()


def _build(data: dict):
    nodes = [gk.gr.Node(c["id"], c["label"], c.get("note")) for c in data["concepts"]]
    edges = [gk.gr.Edge(link["from"], link["to"], link["label"]) for link in data["links"]]
    return nodes, edges, {"direction": data.get("direction", "down")}


def laid(data: dict):
    return gk.laid(_build, data)


def check(data: dict, where: str = "data") -> list[Problem]:
    concepts, links = data.get("concepts", []), data.get("links", [])
    found = gk.duplicates(concepts, "id", "concepts", "id", "give each concept its own id")
    found += gk.duplicates(
        concepts, "label", "concepts", "concept", "one concept per name; link to it from several places"
    )
    found += gk.references(links, [c.get("id") for c in concepts], "links", "concept")
    return found or gk.drawable(sys.modules[__name__], data)


def scene(data: dict, frame, point: list[str]):
    lay = laid(data)[0]
    return gk.draw(lay, frame, point)


def text(data: dict, width: int, markdown: bool) -> list[str]:
    label = {c["id"]: c["label"] for c in data["concepts"]}
    bullet = "- " if markdown else ""
    lines = [f"{bullet}{label[link['from']]} {link['label']} {label[link['to']]}." for link in data["links"]]
    linked = {end for link in data["links"] for end in (link["from"], link["to"])}
    alone = [c["label"] for c in data["concepts"] if c["id"] not in linked]
    if alone:
        lines.append(f"{bullet}Not linked: {', '.join(alone)}.")
    return lines


def sample(rng: random.Random) -> dict:
    """Random data: small maps, and (one in three) the most concepts and links with every label at its limit."""
    full = rng.random() < 0.34
    n = LIMITS["concepts"] if full else rng.randint(2, rng.choice([4, 8, 12, LIMITS["concepts"]]))
    m = LIMITS["links"] if full else rng.randint(1, min(LIMITS["links"], 2 * n))
    names = gk.labels(rng, n, LIMITS["label"], full)
    concepts = [{"id": f"c{i}", "label": names[i]} for i in range(n)]
    for c in concepts:
        if rng.random() < (0.5 if full else 0.15):
            c["note"] = gk.note(rng, LIMITS["note"], full)
    links = []
    for _ in range(m):
        a, b = rng.sample(range(n), 2)
        links.append({"from": f"c{a}", "to": f"c{b}", "label": gk.label(rng, LIMITS["label"], full)})
    data = {"concepts": concepts, "links": links}
    if rng.random() < 0.3:
        data["direction"] = rng.choice(["down", "right"])
    return data


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a node, by its id or label."""
    return name_list((it.get("id"), it["label"]) for it in data["concepts"])
