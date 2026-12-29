"""Node-link diagram: nodes, links with optional labels, and one highlighted path drawn in terracotta.

`path.nodes` lists node ids in order; each hop must be a link of the data, from the earlier node to the next. The hops
are drawn thick in terracotta, and a key line under the drawing (a short terracotta line) gives the hop count. The nodes
the point names are outlined in terracotta too.
"""

from __future__ import annotations

import random
import sys

from .. import scene as sc
from ..problem import Problem
from . import _graphkind as gk
from ._common import name_list

KIND = "route"
NAME = "Node-link diagram"
TASK = "a route"
SIZE = (700, 380)
ORDER = 160  # the kind's place in the library
LIMITS = {"nodes": 16, "links": 24, "label": 40, "note": 6}
# What each field of the data means, by its path.
MEANINGS = {
    "nodes": "the nodes",
    "nodes.id": "the name links and the path give it",
    "nodes.label": "the node",
    "nodes.note": "a few words under it",
    "links": "the links between nodes",
    "links.from": "the `id` of a node",
    "links.to": "the `id` of a node",
    "links.label": "what the link is",
    "path": "the route the reader traces, drawn in terracotta",
    "path.label": "what the route is",
    "path.nodes": "the `id` of each node on the route, in order, each linked to the next",
    "direction": "the way the drawing runs, `right` (the default) or `down`",
}

KEY_SIZE = 17
KEY_GAP = 10  # between the drawing and the key line


def _schema():
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["nodes", "links", "path"],
        "properties": {
            "nodes": {"type": "array", "minItems": 2, "maxItems": LIMITS["nodes"], "items": gk.node_schema(LIMITS)},
            "links": {
                "type": "array",
                "minItems": 1,
                "maxItems": LIMITS["links"],
                "items": gk.link_schema(LIMITS, label_required=False),
            },
            "path": {
                "type": "object",
                "additionalProperties": False,
                "required": ["nodes"],
                "properties": {
                    "label": gk.text(LIMITS["label"]),
                    "nodes": {"type": "array", "minItems": 2, "maxItems": LIMITS["nodes"], "items": gk.ident()},
                },
            },
            "direction": {"enum": ["down", "right"]},
        },
    }


SCHEMA = _schema()


def _hops(data: dict) -> set[tuple[str, str]]:
    ids = data["path"]["nodes"]
    return set(zip(ids, ids[1:], strict=False))


def _build(data: dict):
    hops = _hops(data)
    # The path's nodes come first, in path order, and its hops first among the edges: the layout's depth-first search
    # then walks the path, so no hop is an edge it turns into a loop.
    path = data["path"]["nodes"]
    rank = {nid: i for i, nid in enumerate(path)}
    ordered = sorted(data["nodes"], key=lambda n: rank.get(n["id"], len(path)))
    nodes = [gk.gr.Node(n["id"], n["label"], n.get("note")) for n in ordered]
    edges = [
        gk.gr.Edge(link["from"], link["to"], link.get("label"), point=(link["from"], link["to"]) in hops)
        for link in data["links"]
    ]
    edges.sort(key=lambda e: rank[e.src] if e.point else len(path))
    return nodes, edges, {"direction": data.get("direction", "right")}


def laid(data: dict):
    return gk.laid(_build, data)


def check(data: dict, where: str = "data") -> list[Problem]:
    nodes, links = data.get("nodes", []), data.get("links", [])
    ids = [n.get("id") for n in nodes]
    found = gk.duplicates(nodes, "id", "nodes", "id", "give each node its own id")
    found += gk.duplicates(nodes, "label", "nodes", "node", "one node per name")
    found += gk.references(links, ids, "links", "node")
    path = data.get("path", {}).get("nodes", [])
    joined = {(link.get("from"), link.get("to")) for link in links}
    for i, nid in enumerate(path):
        if nid not in ids:
            found.append(Problem(f"path.nodes[{i}]", f"no node {nid!r}", f"nodes: {gk.listed(ids)}"))
        elif nid in path[:i]:
            found.append(Problem(f"path.nodes[{i}]", f"the path visits {nid!r} twice", "a path visits each node once"))
        elif i and path[i - 1] in ids and (path[i - 1], nid) not in joined:
            found.append(
                Problem(
                    f"path.nodes[{i}]",
                    f"no link from {path[i - 1]!r} to {nid!r}",
                    "add that link, or choose a path along the links, each from the earlier node to the next",
                )
            )
    return found or gk.drawable(sys.modules[__name__], data)


def scene(data: dict, frame, point: list[str]):
    lay = laid(data)[0]
    hops = len(data["path"]["nodes"]) - 1
    words = f"{hops} hop" + ("" if hops == 1 else "s")
    name = data["path"].get("label")
    key = f"{name}: {words}" if name else f"the path: {words}"
    x = gk.gr.MARGIN  # the key line starts where the drawing's margin does
    need = x + 50 + sc.text_width(key, KEY_SIZE, 700) + gk.gr.MARGIN
    out = gk.draw(lay, sc.Box(0, 0, max(frame.w, need), 0), point)  # the frame holds the key too
    y = lay.h + KEY_GAP + KEY_SIZE / 2
    out.add(sc.Line(x, y, x + 40, y, stroke="highlight", width=3))
    out.add(
        sc.Text(
            x + 50,
            y + (sc.ASCENT - 0.5) * KEY_SIZE,
            key,
            KEY_SIZE,
            700,
            fill="heading",
            role="value",
            attrs={"data-value": key},
        )
    )
    out.frame = sc.Box(0, 0, out.frame.w, lay.h + KEY_GAP + KEY_SIZE + gk.gr.MARGIN)
    return out


def text(data: dict, width: int, markdown: bool) -> list[str]:
    label = {n["id"]: n["label"] for n in data["nodes"]}
    bullet = "- " if markdown else ""
    lines = []
    for link in data["links"]:
        said = f" ({link['label']})" if link.get("label") else ""
        lines.append(f"{bullet}{label[link['from']]} to {label[link['to']]}{said}")
    linked = {x for link in data["links"] for x in (link["from"], link["to"])}
    lines += [f"{bullet}{n['label']} (no links)" for n in data["nodes"] if n["id"] not in linked]
    ids = data["path"]["nodes"]
    hops = len(ids) - 1
    name = data["path"].get("label") or "The path"
    lines.append(f"{bullet}{name}: {hops} hop{'' if hops == 1 else 's'}, {', '.join(label[i] for i in ids)}.")
    return lines


def sample(rng: random.Random) -> dict:
    """Random data: small routes, and (one in three) the most nodes and links with every label at its limit."""
    full = rng.random() < 0.34
    n = LIMITS["nodes"] if full else rng.randint(2, rng.choice([4, 8, 12, LIMITS["nodes"]]))
    names = gk.labels(rng, n, LIMITS["label"], full)
    nodes = [{"id": f"n{i}", "label": names[i]} for i in range(n)]
    for node in nodes:
        if rng.random() < (0.4 if full else 0.1):
            node["note"] = gk.note(rng, LIMITS["note"], full)
    order = list(range(n))
    rng.shuffle(order)
    length = n if full else rng.randint(2, n)
    route = order[:length]
    links = [
        {
            "from": f"n{a}",
            "to": f"n{b}",
            **({"label": gk.label(rng, LIMITS["label"], full)} if full or rng.random() < 0.4 else {}),
        }
        for a, b in zip(route, route[1:], strict=False)
    ]
    have = {(link["from"], link["to"]) for link in links}
    for _ in range(LIMITS["links"] - len(links) if full else rng.randint(0, 2 * n)):
        if len(links) >= LIMITS["links"] or n < 2:
            break
        a, b = rng.sample(range(n), 2)
        if (f"n{a}", f"n{b}") in have:
            continue
        have.add((f"n{a}", f"n{b}"))
        links.append(
            {
                "from": f"n{a}",
                "to": f"n{b}",
                **({"label": gk.label(rng, LIMITS["label"], full)} if full or rng.random() < 0.4 else {}),
            }
        )
    path = {"nodes": [f"n{i}" for i in route]}
    if rng.random() < 0.6:
        path["label"] = gk.label(rng, LIMITS["label"], full)
    data = {"nodes": nodes, "links": links, "path": path}
    if rng.random() < 0.3:
        data["direction"] = rng.choice(["down", "right"])
    return data


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a node, by its id or label; the path is always drawn in terracotta."""
    return name_list((it.get("id"), it["label"]) for it in data["nodes"])
