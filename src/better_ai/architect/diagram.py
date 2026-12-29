"""Render and validate architecture diagrams from a design JSON.

`layout` and `svg_containers`/`svg_flow` draw a design; `validate` says what stops one from being drawn; `register`
builds the page of box kinds. A design can carry findings as a mapping from node IDs, edge:<id>, and
<view>:step:<id> (or step:<id> for a design-wide unique step ID) to lists of [badge ID, tooltip, perspective] entries. One finding
can be attached to multiple parts by listing it under each target.
"""

from __future__ import annotations

import functools
import html
import json
import re
from collections import Counter
from itertools import pairwise
from string import Template
from urllib.parse import quote

from .. import resources, schema
from ..page import theme
from ..page.widths import own_width
from .checks import design_problems, is_logic

KINDS = {kind["name"]: kind for kind in json.loads(resources.read_text("architect/kinds.json"))}
ICONS = json.loads(resources.read_text("architect/icons.json"))


class _Colours:
    """The colours a view is drawn with, by the names this module uses, read from the active theme (page/theme.py)
    when the view is drawn: n14n's values unless a brand theme applies."""

    ROLES = {
        "INK": "ink",
        "HEAD": "heading",
        "SEC": "muted",
        "LINEN": "surface",
        "CREAM": "background",
        "SAND": "border",
        "TERRA": "highlight-text",
        "STRIP": "highlight",
        "UMBER": "primary",
        "ON": "on-primary",
    }

    def __getattr__(self, name):
        if name not in self.ROLES:
            raise AttributeError(name)
        return theme.active().colours[self.ROLES[name]]


C = _Colours()


def sans() -> str:
    """The font of a view: the brand theme's sans, or n14n's."""
    active = theme.active()
    return active.css_family("sans") if "sans" in active.fonts else "'Space Grotesk', -apple-system, sans-serif"


COLW, GAP, VGAP = 206, 236, 44
LABEL = 12.5
DASH = ' stroke-dasharray="6 4"'
ITALIC = ' font-style="italic"'
# The groupings the Containers view is drawn in: its systems (boundary groups), then each other kind a design uses.
OVERLAYS = {"systems": ("boundary", "Systems"), "trust": ("trust", "Trust"), "runs": ("runs", "Where it runs")}
ARROWS = {
    "request": ("Request", "M1 1 L9 5 L1 9 Z", 11, True, ""),
    "response": ("Response", "M1 1 L9 5 L1 9", 8, False, DASH),
    "async": ("Async message", "M0 0 L9 5", 12, False, ""),
}


def flow_parts(flow: dict) -> list[dict]:
    """The parts of a flow a part key `step:<flow id>/<id>` can name: a sequence flow's steps, or a logic flow's nodes
    and edges."""
    if is_logic(flow):
        return [*flow.get("nodes", []), *flow.get("edges", [])]
    return flow.get("steps", [])


def group_kind(group: dict) -> str:
    return group.get("kind") or "boundary"


def overlays(design: dict) -> list[tuple[str, str]]:
    """The groupings other than Systems that a design draws, as (id, name): Trust and Where it runs, each only when one
    of its groups has a member."""
    groups = (design.get("containers") or {}).get("groups") or []
    used = {group_kind(group) for group in groups if group.get("members")}
    return [(key, name) for key, (kind, name) in OVERLAYS.items() if key != "systems" and kind in used]


def without_nulls(value):
    """A copy with every null dropped from the objects in it: the schemas let an optional field be null, which means
    the same as leaving it out."""
    if isinstance(value, dict):
        return {key: without_nulls(item) for key, item in value.items() if item is not None}
    if isinstance(value, list):
        return [without_nulls(item) for item in value]
    return value


@functools.lru_cache(maxsize=1)
def _docs() -> dict:
    return schema.docs_for("architect")


def shape_problems(design: dict) -> list[str]:
    """What is wrong with the shape of a design, by design.schema.json; the fields the page adds (`findings`), a `title` and the
    base fields a design.json carries are not part of what the drawing is given."""
    candidate = {"type": "design", "at": "2026-01-01T00:00:00Z", "by": "diagram", "flows": []}
    candidate.update({key: value for key, value in design.items() if key not in ("findings", "flow", "title")})
    found = schema.validate_instance(candidate, _docs()["design.schema.json"], _docs())
    return [f"{p.field}: {p.message}" for p in dict.fromkeys(found)]


def validate(design: dict) -> list[str]:
    """Report what stops a design from being laid out. The shape is design.schema.json's, and the references inside a
    well-shaped design, and its box kinds, are `checks.design_problems`; this keeps the one check that needs
    the layout: a finding that names no part of it."""
    if not isinstance(design, dict):
        return ["design: expected an object"]
    design = without_nulls(design)
    errors = shape_problems(design)
    if errors:
        return errors
    errors = [message for _, message in design_problems(design)]
    if "flow" in design:
        errors.append("Use a flows list instead of flow")
    targets = {node["id"] for node in design["containers"]["nodes"]}
    targets |= {f"edge:{edge['id']}" for edge in design["containers"].get("edges", [])}
    step_counts = Counter()
    for i, flow in enumerate(design.get("flows", []), 1):
        step_ids = [step["id"] for step in flow_parts(flow)]
        step_counts.update(step_ids)
        targets.update(f"flow{i}:step:{ident}" for ident in step_ids)
    targets.update(f"step:{ident}" for ident, count in step_counts.items() if count == 1)
    for target in design.get("findings", {}):
        if target not in targets:
            errors.append(f"Finding target {target!r}: missing or ambiguous diagram part")
    return errors


def versions(design: dict) -> list[tuple[str, str]]:
    """The versions a design draws, as (id, name): Before; then each alternative, or one After; or Before alone while
    no part differs between Before and After, as when the design maps the system as it is."""
    design = without_nulls(design)
    alternatives = design.get("alternatives") or []
    if alternatives:
        return [("before", "Before"), *((alt["id"], alt["name"]) for alt in alternatives)]
    containers = design.get("containers") or {}
    items = [item for key in ("nodes", "edges", "groups") for item in containers.get(key) or []]
    for flow in design.get("flows") or []:
        items += [flow, *flow.get("participants", []), *flow_parts(flow)]
    if any(exists(item, "before") != exists(item, "after") for item in items):
        return [("before", "Before"), ("after", "After")]
    return [("before", "Before")]


def exists(item, state):
    """Whether a part exists in a version: `in` lists them, `after` standing for every version after the change; a
    part without `in` exists in all."""
    where = item.get("in")
    if where is None:
        return True
    return state in where or (state != "before" and "after" in where)


def visible(item, state):
    """Before draws what exists before the change; a version after it draws what exists in it, and what it removed as
    removed."""
    return exists(item, state) or (state != "before" and exists(item, "before"))


def appearance(item, state):
    if state == "before":
        return "current"
    old, new = exists(item, "before"), exists(item, state)
    if old and not new:
        return "removed"
    if new and not old:
        return "new"
    return "current"


def removable(item):
    """Whether some version after the change removes the part, so its drawing keeps room for the removal tag."""
    where = item.get("in")
    return where is not None and "before" in where and "after" not in where


def width(text, size, bold=False):
    own = [w for w in map(own_width, text) if w is not None]
    return (len(text) - len(own)) * size * (0.6 if bold else 0.56) + sum(own) * size


# Where a word too long for a line breaks: after a separator of an identifier or an address, or before a capital.
_BREAKS = re.compile(r"(?<=[_/.:;,?&=@#+|\\-])|(?<=[a-z0-9])(?=[A-Z])")


def _pieces(word, size, limit):
    """`word` in the pieces a line may end after: the whole word when it fits a line, else its parts, and the characters
    of a part that is still too long. Text written without spaces may break beside each full-width character."""
    runs = []
    for char in word:
        wide = own_width(char) != 0 and runs and 1 in (own_width(runs[-1][-1]), own_width(char))
        if runs and not wide:
            runs[-1] += char
        else:
            runs.append(char)
    most = max(1, int(limit / width("x", size)))
    pieces = []
    for run in runs:
        for part in _BREAKS.split(run) if width(run, size) > limit else [run]:
            if width(part, size) > limit:
                pieces += [part[at : at + most] for at in range(0, len(part), most)]
            elif part:
                pieces.append(part)
    return pieces


def wrap(text, size, limit):
    """`text` in lines of at most `limit`, between its words, and inside a word that is longer than a line."""
    lines = [""]
    for word in text.split():
        for at, piece in enumerate(_pieces(word, size, limit)):
            longer = lines[-1] + (" " if lines[-1] and not at else "") + piece
            if lines[-1] and width(longer, size) > limit:
                lines.append(piece)
            else:
                lines[-1] = longer
    return lines


def esc(value):
    return html.escape(str(value), quote=True)


def part_id(prefix, kind, ident):
    return f"{prefix}-{kind}-{quote(ident, safe='')}"


def glyph(kind, color=None):
    icon = ICONS[KINDS[kind]["icon"]]
    color = color or C.INK
    return (
        f'<g fill="none" stroke="{color}" stroke-width="1.3" stroke-linejoin="round" stroke-linecap="round">{icon}</g>'
    )


def layers(nodes, edges, people=frozenset()):
    """Layer the forward graph; cycle-closing edges get return routes. The boxes in `people` stay in the first column:
    their arrows out are laid first, and an arrow to one of them is drawn as a return."""
    forward = {node: [] for node in nodes}
    for edge in sorted(edges, key=lambda edge: edge["from"] not in people):
        source, target = edge["from"], edge["to"]
        if target in people:
            continue
        visited, pending = set(), [target]
        while pending and source not in visited:
            node = pending.pop()
            if node not in visited:
                visited.add(node)
                pending.extend(forward[node])
        if source not in visited:
            forward[source].append(target)

    level = dict.fromkeys(nodes, 0)
    for _ in nodes:
        changed = False
        for source, targets in forward.items():
            for target in targets:
                if level[target] <= level[source]:
                    level[target] = level[source] + 1
                    changed = True
        if not changed:
            break
    return level


def layout(design: dict) -> dict:
    """Compute positions once for the union of Before and After."""
    design = without_nulls(design)
    errors = validate(design)
    if errors:
        raise ValueError("\n".join(errors))
    containers = design["containers"]
    nodes = {node["id"]: node for node in containers["nodes"]}
    edges = containers.get("edges", [])
    groups = containers.get("groups", [])
    level = layers(nodes, edges, frozenset(i for i, node in nodes.items() if node["kind"] == "person"))
    slots = [[] for _ in range(max(level.values(), default=0) + 1)]
    for node, column in level.items():
        slots[column].append(node)

    chains, neighbors = {}, {}
    incoming = {node: [] for node in nodes}
    outgoing = {node: [] for node in nodes}
    labels = {}
    for edge in edges:
        ident, source, target = edge["id"], edge["from"], edge["to"]
        waypoints = [(ident, column) for column in range(level[source] + 1, level[target])]
        for point in waypoints:
            slots[point[1]].append(point)
        chain = chains[ident] = [source, *waypoints, target]
        for a, b in pairwise(chain):
            neighbors.setdefault(a, []).append(b)
            neighbors.setdefault(b, []).append(a)
        incoming[target].append(edge)
        outgoing[source].append(edge)
        raw = edge.get("label", "")
        # Reserve the same label space in both views, including the removal tag.
        labels[ident] = wrap(raw, LABEL, GAP - 70) + (["REMOVED"] if removable(edge) else [])

    for sweep in range(8):
        forward = sweep % 2 == 0
        columns = range(1, len(slots)) if forward else range(len(slots) - 2, -1, -1)
        for column in columns:
            reference = {item: i for i, item in enumerate(slots[column - 1 if forward else column + 1])}
            here = {item: i for i, item in enumerate(slots[column])}

            def barycenter(item, reference=reference, here=here):
                linked = [reference[n] for n in neighbors.get(item, []) if n in reference]
                return sum(linked) / len(linked) if linked else here[item]

            slots[column].sort(key=barycenter)

    # A flow box holds its own text; a container box also makes room for the labels of the arrows that reach it.
    box_heights = {ident: 59 + 15 * len(wrap(node.get("detail", ""), 12.5, COLW - 28)) for ident, node in nodes.items()}
    heights = {
        ident: max(box_heights[ident], sum(15 * len(labels[edge["id"]]) + 14 for edge in incoming[ident]) + 16)
        for ident in nodes
    }
    column = {item: at for at, slot in enumerate(slots) for item in slot}
    kinds = {key: kind for key, (kind, _) in OVERLAYS.items() if key == "systems" or key in dict(overlays(design))}

    def place(lefts, clear):
        """Each grouping with its columns at `lefts`: where its boxes, outlines, lines and labels are. With `clear`,
        the lines run down left of the labels in each gap."""
        x = {item: lefts[at] for item, at in column.items()}
        for key, kind in kinds.items():
            y, bands, total = place_bands(slots, heights, [g for g in groups if group_kind(g) == kind], chains, x)
            routed = route_edges(edges, chains, incoming, outgoing, labels, x, y, heights, total, clear)
            yield key, x, y, bands, total, routed, place_labels(edges, routed[0], labels, x)

    # Each grouping keeps every box in its column and stacks the rows by its own groups. Where a line runs through a
    # label, the lines move left of the labels, and a gap is as wide as the grouping with most lines in it needs.
    lefts = [at * (COLW + GAP) for at in range(len(slots))]
    placed = list(place(lefts, False))
    if any(crossed for *_, (_, crossed) in placed):
        needs = [routed[2] for *_, routed, _ in place(lefts, True)]
        gaps = [0, *(max(GAP, *(need.get(left, 0) for need in needs)) for left in lefts[1:])]
        lefts = [at * COLW + sum(gaps[: at + 1]) for at in range(len(slots))]
        placed = list(place(lefts, True))
    width = lefts[-1] + COLW
    drawn = {}
    for key, x, y, bands, total, (routes, extra, _), (label_at, _) in placed:
        # Return lanes may sit outside the outer columns, and the outline of a group holding another further out than
        # the 16 the drawing's margin already holds; the drawing spans them all.
        xs = [point[0] for points in routes.values() for point in points]
        xs += [edge for _, band_left, _, band_w, _ in bands for edge in (band_left + 16, band_left + band_w - 16)]
        left, right = min([0, *xs]), max([width, *xs])
        drawn[key] = {
            "x": x,
            "y": y,
            "groups": bands,
            "routes": routes,
            "label_at": label_at,
            "left": left,
            "width": right - left,
            "height": total + extra,
        }
    positions = {
        **drawn["systems"],
        "overlays": drawn,
        "nodes": nodes,
        "edges": edges,
        "heights": heights,
        "box_heights": box_heights,
        "labels": labels,
        "findings": design.get("findings", {}),
        "step_counts": Counter(step["id"] for flow in design.get("flows", []) for step in flow_parts(flow)),
        "before_alone": len(versions(design)) == 1,
    }
    # Each logic flow by the name of its drawing: one layout for every version, and the check's proof that it has one.
    positions["logic"] = {
        f"flow{i}": logic_layout(flow, positions) for i, flow in enumerate(design.get("flows", []), 1) if is_logic(flow)
    }
    return positions


def marks_findings(layout, state):
    """Whether a version's drawings carry the marks of the findings: each version after the change, or Before when it is
    the only one. The findings are on the design after the change, so beside it Before has none."""
    return state != "before" or layout["before_alone"]


def place_bands(slots, heights, groups, chains, x, above=None):
    """Separate grouped boxes vertically, allowing ungrouped-only columns to center. A group `within` another is drawn
    inside it: its band follows the outer group's own members, and the outer outline spans both. `above` gives the
    room an item needs between its top and the item over it, where that is more than the usual gap."""
    above = above or {}
    known = {group["id"] for group in groups}
    children, roots = {}, []
    for group in groups:
        within = group.get("within")
        (children.setdefault(within, []) if within in known and within != group["id"] else roots).append(group)

    def under(group, seen=()):
        found = list(group["members"])
        for child in children.get(group["id"], []):
            if child["id"] not in seen:
                found += under(child, (*seen, group["id"]))
        return found

    def depth(group, seen=()):
        inner = [c for c in children.get(group["id"], []) if c["id"] not in seen]
        return 1 + max(depth(c, (*seen, group["id"])) for c in inner) if inner else 0

    membership = {member: group["id"] for group in groups for member in group["members"]}
    for chain in chains.values():
        for point in chain[1:-1]:
            membership[point] = membership.get(chain[0])

    def place(column, top):
        y, gap = top, None
        for item in column:
            if gap is not None and above.get(item, 0) > gap:
                y += above[item] - gap
            positions[item] = y
            gap = VGAP if item in heights else 26
            y += heights.get(item, 0) + gap
        return y - (VGAP if column and column[-1] in heights else 0)

    positions, bands = {}, []
    # A group's outline spans every column from its leftmost box to its rightmost one, so a column between them is
    # stacked below the groups with the rest of the ungrouped boxes, never centred where an outline would hold it (#190).
    spans = [(min(x[n] for n in under(g)), max(x[n] for n in under(g))) for g in groups if under(g)]

    def free_column(slot):
        if any(membership.get(item) is not None for item in slot):
            return False
        return not any(low <= x[item] <= high for item in slot for low, high in spans)

    free = [slot for slot in slots if free_column(slot)]
    held = [slot for slot in slots if slot not in free]

    def place_group(group, top, seen=()):
        """Place a group's members, then its inner groups, from `top`; return the bottom of what it holds (its outline
        ends 12 below), or None if it holds no box."""
        start = top + 30
        columns = [[item for item in slot if membership.get(item) == group["id"]] for slot in held]
        end = max((place(column, start) for column in columns), default=start)
        bottom = end if end > start else None
        inner_top = end + 30 if bottom is not None else start
        for child in children.get(group["id"], []):
            if child["id"] in seen:
                continue
            child_bottom = place_group(child, inner_top, (*seen, group["id"]))
            if child_bottom is not None:
                bottom = child_bottom + 12
                inner_top = bottom + 30
        if bottom is None:
            return None
        pad = 10 * depth(group)
        bottom += pad
        inside = under(group)
        left = min(x[n] for n in inside) - 16 - pad
        right = max(x[n] for n in inside) + COLW + 16 + pad
        bands.append((group, left, top - 4, right - left, bottom - top + 16))
        return bottom

    top, bottom = 0, 0
    for group in roots:
        end = place_group(group, top)
        if end is None:
            continue
        bottom = end
        top = end + 56
    columns = [[item for item in slot if membership.get(item) is None] for slot in held]
    end = max((place(column, top) for column in columns), default=top)
    if end != top:
        bottom = end

    heights_free = [place(slot, 0) for slot in free]
    total = max(bottom, *heights_free) if heights_free else bottom
    offset = (total - bottom) / 2
    for item in positions:
        positions[item] += offset
    bands = [(group, left, top + offset, w, h) for group, left, top, w, h in bands]
    for slot, extent in zip(free, heights_free, strict=True):
        place(slot, (total - extent) / 2)
    return positions, bands, total + 16


def place_labels(edges, routes, labels, x):
    """Where the last line of each edge's label ends, and whether a line of another edge runs through a label. A label
    ends before its edge's target; for a return edge, which enters its target from the left, it is on the lower leg of
    the line, so that it stays inside the view even in the first column: at the leg's right end, or below the source's
    column, where no line runs down, when another line runs through that place."""
    segments = {ident: list(pairwise(points)) for ident, points in routes.items()}
    label_at = {}

    def crossed(ident, right, baseline):
        if not any(labels[ident]):
            return False
        box = _label_box(right - max(width(line, LABEL) for line in labels[ident]), baseline, labels[ident])
        return any(_segment_through(s, box) for other, parts in segments.items() if other != ident for s in parts)

    for edge in edges:
        ident, points = edge["id"], routes[edge["id"]]
        end, line = points[-1] if x[edge["from"]] < x[edge["to"]] else points[2]
        if x[edge["from"]] >= x[edge["to"]] and crossed(ident, end - 12, line - 6):
            end = x[edge["from"]] + COLW
        label_at[ident] = (end - 12, line - 6)
    return label_at, any(crossed(ident, *at) for ident, at in label_at.items())


def route_edges(edges, chains, incoming, outgoing, labels, x, y, heights, total, clear=False):
    """Use shared ports and gap tracks for both states. With `clear`, the lines that run down a gap keep left of the
    labels beside the next column. Returns each edge's points, the room the return edges take below `total`, and, by
    the left edge of each column, how wide the gap before it must be for that."""
    ports_in, ports_out = {}, {}
    for node, edges_in in incoming.items():
        port = y[node] + 8
        for edge in sorted(edges_in, key=lambda e: y[chains[e["id"]][-2]]):
            ident = edge["id"]
            port += len(labels[ident]) * 15 + 6
            ports_in[ident] = port
            port += 8
        edges_out = sorted(outgoing[node], key=lambda e: y[chains[e["id"]][1]])
        for i, edge in enumerate(edges_out, 1):
            ports_out[edge["id"]] = y[node] + heights[node] * i / (len(edges_out) + 1)

    lefts = sorted(set(x.values()))
    gap_before = {left: before + COLW for before, left in pairwise([lefts[0] - GAP - COLW, *lefts])} if lefts else {}
    beside = {}  # by gap, how wide the labels its lines keep clear of are
    for edge in edges if clear else ():
        if x[edge["from"]] < x[edge["to"]]:
            gap = gap_before[x[edge["to"]]]
            beside[gap] = max(beside.get(gap, 0), *(width(line, LABEL) for line in labels[edge["id"]]))
    routes, gaps, returns, return_space = {}, {}, [], 0
    for edge in edges:
        ident = edge["id"]
        chain = chains[ident]
        source, target = chain[0], chain[-1]
        start, end = ports_out[ident], ports_in[ident]
        if x[source] >= x[target]:
            return_space += 15 * len(labels[ident]) + 14
            returns.append((ident, source, target, start, end, total + return_space))
            continue
        if len(chain) == 2 and abs(end - start) < 16 and y[source] + 10 <= end <= y[source] + heights[source] - 10:
            start = end
        routes[ident] = [(x[source] + COLW, start)]
        for i, (a, b) in enumerate(pairwise(chain)):
            finish = end if b == target else y[b]
            gaps.setdefault(x[a] + COLW, []).append((ident, start, finish, x[b], i == len(chain) - 2))
            start = finish

    # Every vertical segment in a gap is a lane: (key, top, bottom, side). Forward runs and the lane a return edge
    # leaves its source by take tracks from the gap's left side; the lane a return edge enters its target by takes
    # them from the right side, left of the labels there with `clear`. Two lanes share a track only when their spans keep
    # apart, so no two edges read as one.
    # A lane runs in from the gap's left at `enter` and out to its right at `leave` (None where it does not). Where one
    # lane enters at the height another leaves, the first takes a track left of the second, or their two horizontal
    # pieces lie on one line between the tracks (#191). Every left-side track is left of every right-side one.
    lanes = {}
    for gap, runs in gaps.items():
        up = sorted((run for run in runs if run[2] < run[1]), key=lambda run: run[2])
        down = sorted((run for run in runs if run[2] > run[1]), key=lambda run: -run[2])
        for run in up + down:
            lanes.setdefault(gap, []).append((run, min(run[1], run[2]), max(run[1], run[2]), 1, run[1], run[2]))
    for ident, source, target, start, end, lower in returns:
        lanes.setdefault(x[source] + COLW, []).append(((ident, "out"), start, lower, 1, start, None))
        lanes.setdefault(gap_before[x[target]], []).append(((ident, "in"), end, lower, -1, None, None))
    tracks, needs = {}, {}
    after = {gap: left for left, gap in gap_before.items()}
    for gap, entries in lanes.items():
        left_of = {
            entry[0]: [
                other[0]
                for other in entries
                if other is not entry and other[3] == 1 and entry[5] is not None and abs(other[4] - entry[5]) < 1
            ]
            for entry in entries
            if entry[3] == 1
        }
        # Lay a lane after the lanes that must be left of it, keeping the order above where it can.
        pending, ordered, placed = list(entries), [], set()
        while pending:
            ready = next((e for e in pending if all(k in placed for k in left_of.get(e[0], []))), pending[0])
            pending.remove(ready)
            ordered.append(ready)
            placed.add(ready[0])
        taken, chosen = {}, {}
        for key, top, bottom, side, _, _ in ordered:
            lefts = [chosen[k][1] for k in left_of.get(key, []) if k in chosen]
            index = max(lefts) + 1 if lefts else 0
            while any(top < b + 8 and t < bottom + 8 for t, b in taken.get((side, index), [])):
                index += 1
            taken.setdefault((side, index), []).append((top, bottom))
            chosen[key] = side, index
        end = after.get(gap, gap + GAP)  # the last column's lanes run beside no other column
        step = min(14, (end - gap - 44) / len(taken))
        labels_end = 22 + beside[gap] if beside.get(gap) else 18  # 12 between a label and its box, 10 before it
        needs[end] = 18 + 14 * (len(taken) - 1) + labels_end if beside.get(gap) else 0
        for key, (side, index) in chosen.items():
            tracks[key] = gap + 18 + step * index if side == 1 else end - labels_end - step * index

    for ident, source, target, start, end, lower in returns:
        right, left = tracks[(ident, "out")], tracks[(ident, "in")]
        routes[ident] = [
            (x[source] + COLW, start),
            (right, start),
            (right, lower),
            (left, lower),
            (left, end),
            (x[target], end),
        ]
    for _gap, runs in sorted(gaps.items()):
        for run in runs:
            ident, start, end, destination, last = run
            if run in tracks:
                track = tracks[run]
                routes[ident].extend(((track, start), (track, end)))
            routes[ident].append((destination, end))
            if not last:
                routes[ident].append((destination + COLW, end))
    return routes, return_space, needs


def start_svg(viewbox, title, width, height, x=0, y=0):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}" role="img" '
        f'aria-label="{esc(title)}" font-family="{sans()}">',
        f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{C.CREAM}"/>',
    ]


def finish_svg(out, marks):
    if marks:
        out.append("<style>.mark[hidden] { display: none; }</style>")
        out.extend(marks)
    return "\n".join(out + ["</svg>"])


def marker_id(prefix, kind, status):
    return f"{prefix}-marker-{kind}-{status}"


def markers(prefix, kinds):
    out = ["<defs>"]
    for kind in kinds:
        _, path, size, filled, _ = ARROWS[kind]
        for status in ("current", "new", "removed"):
            color = part_color(status)
            out.append(
                f'<marker id="{marker_id(prefix, kind, status)}" viewBox="0 0 10 10" refX="9" refY="5" '
                f'markerWidth="{size}" markerHeight="{size}" markerUnits="userSpaceOnUse" orient="auto">'
                f'<path d="{path}" fill="{color if filled else "none"}" stroke="{color}" '
                f'stroke-width="{1 if filled else 1.7}" stroke-linejoin="round" stroke-linecap="round"/></marker>'
            )
    return out + ["</defs>"]


def part_color(status):
    return {"current": C.INK, "new": C.TERRA, "removed": C.SEC}[status]


def badges(findings, target, right, center):
    out = []
    for label, tooltip, perspective in findings.get(target, []):
        w = max(26, width(label, 11, True) + 10)
        out.append(
            f'<g class="mark" data-p="{esc(perspective)}" hidden="hidden">'
            f"<title>{esc(tooltip)}</title>"
            f'<rect x="{right - w}" y="{center - 9}" width="{w}" height="18" fill="{C.UMBER}"/>'
            f'<text x="{right - w / 2}" y="{center + 4}" text-anchor="middle" font-size="11" '
            f'font-weight="700" fill="{C.ON}">{esc(label)}</text></g>'
        )
        right -= w + 4
    return out


def draw_box(node, ident, x, y, height, prefix, status):
    """Draw the same container box in the container and sequence diagrams."""
    removed = status == "removed"
    stroke, fill, weight = (C.SEC, C.CREAM, 1.2) if removed else (C.INK, C.LINEN, 1.5)
    dash = DASH if removed or node["kind"] == "person" else ""
    italic = ITALIC if removed else ""
    out = [
        f'<g id="{part_id(prefix, "box", ident)}" data-id="{esc(node["id"])}">',
        f'<rect x="{x}" y="{y}" width="{COLW}" height="{height}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="{weight}"{dash}/>',
    ]
    if status == "new":
        out.append(f'<rect x="{x}" y="{y}" width="7" height="{height}" fill="{C.STRIP}"/>')
    icon = glyph(node["kind"], stroke)
    out.append(f'<g transform="translate({x + 14} {y + 12})">{icon}</g>')
    tag = {"new": "NEW", "removed": "REMOVED"}.get(status, "")
    kind_width = COLW - 46 - (width(tag, 10.5, True) + 8 if tag else 0)
    kind_label = KINDS[node["kind"]]["label"].upper()
    fit = (
        f' textLength="{kind_width:.1f}" lengthAdjust="spacingAndGlyphs"'
        if width(kind_label, 10.5, True) + len(kind_label) * 0.84 > kind_width
        else ""
    )
    out.append(
        f'<text x="{x + 34}" y="{y + 22}" font-size="10.5" letter-spacing="0.08em" fill="{C.SEC}"{fit}>'
        f"{esc(kind_label)}</text>"
    )
    if tag:
        out.append(
            f'<text x="{x + COLW - 12}" y="{y + 22}" text-anchor="end" font-size="10.5" font-weight="700" '
            f'letter-spacing="0.08em" fill="{part_color(status)}">{tag}</text>'
        )
    label = node["label"]
    fit = f' textLength="{COLW - 28}" lengthAdjust="spacingAndGlyphs"' if width(label, 16, True) > COLW - 28 else ""
    out.append(
        f'<text x="{x + 14}" y="{y + 42}" font-size="16" font-weight="600" '
        f'fill="{C.SEC if removed else C.HEAD}"{italic}{fit}>{esc(label)}</text>'
    )
    for i, line in enumerate(wrap(node.get("detail", ""), 12.5, COLW - 28)):
        out.append(
            f'<text x="{x + 14}" y="{y + 60 + 15 * i}" font-size="12.5" fill="{C.SEC}"{italic}>{esc(line)}</text>'
        )
    return out + ["</g>"]


def draw_group(group, x, y, w, h, prefix, status):
    color = C.SAND if status == "current" else part_color(status)
    label_color = C.SEC if status == "removed" else C.HEAD
    dash = DASH if status == "removed" else ""
    italic = ITALIC if status == "removed" else ""
    tab = min(w - 86, width(group["label"], LABEL, True) + 24)
    fit = (
        f' textLength="{tab - 24:.1f}" lengthAdjust="spacingAndGlyphs"'
        if width(group["label"], LABEL, True) + 24 > tab
        else ""
    )
    out = [
        f'<g id="{part_id(prefix, "group", group["id"])}">',
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="{color}" stroke-width="1.5"{dash}/>',
        f'<rect x="{x}" y="{y}" width="{tab}" height="26" fill="{C.LINEN}" stroke="{color}" stroke-width="1.5"{dash}/>',
        f'<text x="{x + 12}" y="{y + 18}" font-size="{LABEL}" font-weight="700" '
        f'fill="{label_color}"{italic}{fit}>{esc(group["label"])}</text>',
    ]
    if status != "current":
        tag = "NEW" if status == "new" else "REMOVED"
        out.append(
            f'<text x="{x + w - 12}" y="{y + 20}" text-anchor="end" font-size="10.5" '
            f'font-weight="700" letter-spacing="0.08em" fill="{color}">{tag}</text>'
        )
    return out + ["</g>"]


def container_prefix(state: str, overlay: str = "systems") -> str:
    """The start of the element ids of one Containers drawing: c-<state>- for Systems, c<overlay>-<state>- for another
    grouping."""
    return f"c-{state}" if overlay == "systems" else f"c{overlay}-{state}"


def crossing_mark(points):
    """Two short ticks across an arrow just after it leaves its source: the arrow crosses a trust boundary."""
    (x, y) = points[0]
    ticks = "".join(
        f'<line x1="{x + dx:.1f}" y1="{y - 6:.1f}" x2="{x + dx:.1f}" y2="{y + 6:.1f}" stroke="{C.INK}" stroke-width="1.6"/>'
        for dx in (10, 15)
    )
    return f'<g class="crossing">{ticks}</g>'


def svg_containers(layout: dict, state: str, overlay: str = "systems") -> str:
    """Render one state from the shared layout, in one grouping (see OVERLAYS). IDs start with
    `container_prefix(state, overlay)`."""
    prefix = container_prefix(state, overlay)
    geometry = layout["overlays"][overlay]
    pad = 24
    trust = overlay == "trust"
    key_height = 36 if trust else 0
    left = geometry["left"] - pad
    w, h = geometry["width"] + 2 * pad, geometry["height"] + 2 * pad + key_height
    out = start_svg(f"{left} {-pad} {w} {h}", "Containers", w, h, left, -pad)
    out.extend(markers(prefix, ("response",)))
    box_marks, edge_marks = [], []
    zone = {}
    for group, x, y, gw, gh in geometry["groups"]:
        if exists(group, state):  # a removed trust group no longer decides what crosses a boundary
            zone.update(dict.fromkeys(group["members"], group["id"]))
        if visible(group, state):
            out.extend(draw_group(group, x, y, gw, gh, prefix, appearance(group, state)))
    layout = {**layout, **geometry}
    nodes = layout["nodes"]
    for edge in layout["edges"]:
        if not all(visible(item, state) for item in (edge, nodes[edge["from"]], nodes[edge["to"]])):
            continue
        ident = edge["id"]
        status = appearance(edge, state)
        color = part_color(status)
        dash, italic = (DASH, ITALIC) if status == "removed" else ("", "")
        points = layout["routes"][ident]
        path = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in points)
        out.append(
            f'<g id="{part_id(prefix, "edge", ident)}" data-id="{esc(ident)}">'
            f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{2.2 if status == "new" else 1.6}" '
            f'stroke-linejoin="round"{dash} marker-end="url(#{marker_id(prefix, "response", status)})"/>'
        )
        if trust and zone.get(edge["from"]) != zone.get(edge["to"]):
            out.append(crossing_mark(points))
        x, y = layout["label_at"][ident]
        lines = layout["labels"][ident]
        if removable(edge) and status != "removed":
            lines = lines[:-1]  # the removal tag the layout reserved room for
        for i, line in enumerate(lines):
            yy = y - 15 * (len(lines) - 1 - i)
            out.append(
                f'<text x="{x:.1f}" y="{yy:.1f}" text-anchor="end" font-size="{LABEL}" fill="{color}"{italic} '
                f'paint-order="stroke" stroke="{C.CREAM}" stroke-width="4">{esc(line)}</text>'
            )
        out.append("</g>")
        if marks_findings(layout, state):
            edge_marks.extend(
                badges(
                    layout["findings"],
                    f"edge:{ident}",
                    x - 8 - max(width(line, LABEL) for line in lines),
                    y - 4 - 15 * (len(lines) - 1),
                )
            )
    for ident, node in nodes.items():
        if visible(node, state):
            x, y = layout["x"][ident], layout["y"][ident]
            out.extend(draw_box(node, ident, x, y, layout["heights"][ident], prefix, appearance(node, state)))
            if marks_findings(layout, state):
                box_marks.extend(badges(layout["findings"], ident, x + COLW - 6, y - 9))
    if trust:
        ky = geometry["height"] + pad + 4
        kx = geometry["left"]
        out.append(
            f'<g>{crossing_mark([(kx, ky)])}<line x1="{kx}" y1="{ky}" x2="{kx + 40}" y2="{ky}" stroke="{C.INK}" '
            f'stroke-width="1.6"/><text x="{kx + 52}" y="{ky + 4}" font-size="13" fill="{C.INK}">'
            "Crosses a trust boundary</text></g>"
        )
    return finish_svg(out, box_marks + edge_marks)


def drawn_steps(flow, state, nodes):
    """Whether one version draws each step of a sequence flow: it has the step, and the participant and the box at each
    end."""
    ends = {
        p["id"]: visible(p, state) and visible(nodes[p["box"]], state)
        for p in flow["participants"]
        if p["box"] in nodes
    }
    return [visible(step, state) and ends.get(step["from"]) and ends.get(step["to"]) for step in flow["steps"]]


def step_numbers(flow, state, nodes):
    """The number of each step in one version: steps Before does not draw take a letter after the step before them, and
    a step the version does not draw has none ("")."""
    steps = flow["steps"]
    drawn = drawn_steps(flow, state, nodes)
    new = [now and not earlier for now, earlier in zip(drawn, drawn_steps(flow, "before", nodes), strict=True)]
    if appearance(flow, state) == "new" or all(n for n, d in zip(new, drawn, strict=True) if d):
        count = iter(range(1, len(steps) + 1))
        return [str(next(count)) if d else "" for d in drawn]
    base, suffix = 0, 0
    numbers = []
    for is_drawn, is_new in zip(drawn, new, strict=True):
        if not is_drawn:
            numbers.append("")
        elif is_new:
            suffix += 1
            index, letters = suffix, ""
            while index:
                index, digit = divmod(index - 1, 26)
                letters = chr(ord("a") + digit) + letters
            numbers.append(f"{base}{letters}")
        else:
            base, suffix = base + 1, 0
            numbers.append(str(base))
    return numbers


def flow_status(item, related, state):
    states = [appearance(part, state) for part in (item, related)]
    return next((status for status in ("removed", "new") if status in states), "current")


def draw_step(step, y, x1, x2, number, prefix, status):
    color = part_color(status)
    kind = step.get("kind", "request")
    dash = DASH if status == "removed" else ARROWS[kind][4]
    italic = ITALIC if status == "removed" else ""
    direction = 1 if x2 > x1 else -1
    attrs = (
        f'fill="none" stroke="{color}" stroke-width="{2.2 if status == "new" else 1.6}"{dash} '
        f'marker-end="url(#{marker_id(prefix, kind, status)})"'
    )
    if x1 == x2:
        arrow = f'<path d="M{x1 + 4} {y - 12} h40 v12 H{x1 + 4}" {attrs}/>'
    else:
        arrow = f'<line x1="{x1 + 4 * direction}" y1="{y}" x2="{x2 - 4 * direction}" y2="{y}" {attrs}/>'
    label = step.get("label", "")
    limited = max(80, abs(x2 - x1) - 16) if x1 != x2 else COLW - 16
    fit = f' textLength="{limited}" lengthAdjust="spacingAndGlyphs"' if width(label, 13) > limited else ""
    ident = step["id"]
    out = [
        f'<g id="{part_id(prefix, "step", ident)}" data-id="{esc(ident)}">{arrow}',
        f'<text x="{(x1 + x2) / 2}" y="{y - (18 if x1 == x2 else 8)}" text-anchor="middle" '
        f'font-size="13" fill="{color}"{italic}{fit} paint-order="stroke" stroke="{C.CREAM}" stroke-width="4">{esc(label)}</text>',
        f'<text x="10" y="{y + 4}" font-size="13" font-weight="700" fill="{color}">{number}</text>',
    ]
    if status == "removed":
        out.append(
            f'<text x="{max(34, 16 + width(number, 13, True))}" y="{y + 4}" font-size="9.5" font-weight="700" '
            f'fill="{color}" letter-spacing="0.06em">REMOVED</text>'
        )
    return out + ["</g>"]


def svg_flow(flow: dict, state: str, layout: dict, view: str) -> str:
    """Render a flow. Pass a distinct view name such as flow1 for each flow on a page."""
    if is_logic(flow):
        return svg_logic(flow, state, layout, view)
    prefix = f"{quote(view, safe='')}-{state}"
    nodes, heights = layout["nodes"], layout["box_heights"]
    # The user's lane comes first; the other participants keep their order.
    participants = sorted(flow["participants"], key=lambda p: nodes[p["box"]]["kind"] != "person")
    steps = flow["steps"]
    column = COLW + 30
    centers = {p["id"]: 100 + column / 2 + i * column for i, p in enumerate(participants)}
    top = 16 + max((heights[p["box"]] for p in participants), default=0)
    w = max(600, 120 + column * len(participants))
    h = top + 106 + 50 * len(steps)
    out = start_svg(f"0 0 {w} {h}", flow["name"], w, h)
    if not visible(flow, state):
        return "\n".join(out + ["</svg>"])
    out.extend(markers(prefix, ARROWS))
    marks = []
    for participant in participants:
        box = participant["box"]
        node = nodes[box]
        if not visible(participant, state) or not visible(node, state):
            continue
        ident = participant["id"]
        status = appearance(node, state)
        center = centers[ident]
        hbox = heights[box]
        out.append(
            f'<line x1="{center}" y1="{top}" x2="{center}" y2="{h - 70}" stroke="{C.SAND}" '
            f'stroke-width="1.5" stroke-dasharray="4 4"/>'
        )
        out.extend(draw_box(node, ident, center - COLW / 2, top - hbox, hbox, prefix, status))
        if appearance(participant, state) == "removed" and status != "removed":
            out.append(
                f'<text x="{center + 8}" y="{top + 16}" font-size="9.5" font-weight="700" '
                f'fill="{C.SEC}"{ITALIC}>REMOVED</text>'
            )
        if marks_findings(layout, state):
            marks.extend(badges(layout["findings"], box, center + COLW / 2 - 6, top - hbox - 9))
    for i, (step, number) in enumerate(zip(steps, step_numbers(flow, state, nodes), strict=True)):
        if not number:
            continue
        source, target = step["from"], step["to"]
        status = flow_status(step, flow, state)
        y = top + 44 + 50 * i
        out.extend(draw_step(step, y, centers[source], centers[target], number, prefix, status))
        if marks_findings(layout, state):
            target = f"step:{step['id']}"
            scoped_target = f"{view}:{target}"
            findings = layout["findings"]
            if scoped_target in findings or layout["step_counts"][step["id"]] > 1:
                target = scoped_target
            marks.extend(badges(findings, target, 148, y))
    ky, kx = h - 30, 100
    for kind, (label, _, _, _, dash) in ARROWS.items():
        out.append(
            f'<line x1="{kx}" y1="{ky}" x2="{kx + 56}" y2="{ky}" stroke="{C.INK}" stroke-width="1.6"{dash} '
            f'marker-end="url(#{marker_id(prefix, kind, "current")})"/>'
            f'<text x="{kx + 68}" y="{ky + 4}" font-size="13" fill="{C.INK}">{label}</text>'
        )
        kx += 68 + width(label, 13) + 48
    return finish_svg(out, marks)


LOGIC_KINDS = {"step": "STEP", "decision": "DECISION", "state": "STATE"}
EXIT_WORDS = {"positive": "POSITIVE END", "negative": "NEGATIVE END"}
START = 18  # the diameter of a start node
LANE = 26  # the distance between two arcs above a logic flow

# What sits on the top of a logic node: connectors and loops on its own corner. Heights count up from the node's top
# edge. `_connector_end`, `_self_loop` and `_label_box` turn these into geometry, for the room a node reserves
# (`_plan_tops`) and for what is drawn (`_place_logic`) alike.
LINE = 15  # from one line of a label to the next
CLEAR = 2  # the least distance between a label and what it is lifted over
CIRCLE = 9  # the radius of a connector's circle
STEM = 13  # the line from the node's top to a connector's circle
CONNECTOR_LABEL_X, CONNECTOR_LABEL_Y = 14, 18  # a connector's label: right of its circle's centre, and up
CONNECTOR_STEP = 26  # from one connector to the next, when the first has no label
LOOP = 12  # the distance between two nested loops, sideways
LOOP_RISE, LOOP_STEP = 14, 16  # how high the innermost loop runs, and how much higher the next one at least
LOOP_OUT = 14  # how far right of the node the innermost loop comes down
LOOP_BACK, LOOP_BACK_STEP = 8, 8  # how far below the node's top the innermost loop comes back, and each next one
LOOP_SPAN = 36  # the width a node's loops keep on its top, besides LOOP for each
WHOLE_WORD = 84  # a word of a label up to this width, about 12 letters, is never broken
LOOP_LABEL_X, LOOP_LABEL_Y = 6, 4  # a loop's label: right of the outermost loop, and up from its own loop's top


def logic_label_lines(node):
    return wrap(node.get("label", ""), 16, COLW - 28)


def logic_box_height(node, boxes):
    """The height of a logic node's box: its kind line, its label, and the box that does it."""
    if node["type"] == "start":
        return START
    actor = node.get("by") in boxes
    return 52 + 19 * (len(logic_label_lines(node)) - 1) + (22 if actor else 0) + 8


def back_edges(flow):
    """The edges that go back to an earlier node, found by a depth-first walk from the start in the order the edges are
    listed, and the edges from a node to itself."""
    nodes = [node["id"] for node in flow["nodes"]]
    outgoing = {node: [] for node in nodes}
    for edge in flow["edges"]:
        outgoing[edge["from"]].append(edge)
    starts = [node["id"] for node in flow["nodes"] if node["type"] == "start"]
    back, visited, on_path = set(), set(), set()
    for first in [*starts, *nodes]:
        if first in visited:
            continue
        # The path of the walk, each node with its edges still to follow: a list, so that a long flow can be walked.
        path = [(first, iter(outgoing[first]))]
        visited.add(first)
        on_path.add(first)
        while path:
            node, edges = path[-1]
            edge = next(edges, None)
            if edge is None:
                path.pop()
                on_path.discard(node)
            elif edge["to"] in on_path:
                back.add(edge["id"])
            elif edge["to"] not in visited:
                visited.add(edge["to"])
                on_path.add(edge["to"])
                path.append((edge["to"], iter(outgoing[edge["to"]])))
    return back


def logic_layout(flow: dict, layout: dict) -> dict:
    """Lay out a logic flow from left to right, once for every version: the start in the first column, each node in the
    column after the longest forward path to it, the edges passing through a column and then the exits below its
    nodes; forward edges by the containers' routing, and each edge back to an earlier node apart from them, as an arc
    above the drawing, a pair of numbered connectors, or a loop on its own node. A forward edge that would cross another
    is drawn as connectors too, the longest first. `boxes`, `routes`, `loops` and `label_boxes` give the geometry."""
    nodes = {node["id"]: node for node in flow["nodes"]}
    back = back_edges(flow)
    forward = [edge for edge in flow["edges"] if edge["id"] not in back]
    level = dict.fromkeys(nodes, 0)
    for _ in nodes:
        changed = False
        for edge in forward:
            if level[edge["to"]] <= level[edge["from"]]:
                level[edge["to"]] = level[edge["from"]] + 1
                changed = True
        if not changed:
            break
    span = {edge["id"]: abs(level[edge["to"]] - level[edge["from"]]) for edge in flow["edges"]}
    jumps, no_arc = set(), set()
    for _ in range(len(flow["edges"]) + 1):
        shape = _place_logic(flow, nodes, back, forward, level, jumps, no_arc, layout["nodes"])
        crossing = _logic_crossings(shape)
        if not crossing:
            break
        routed = [ident for pair in crossing for ident in pair if ident in shape["routes"]]
        if routed:
            jumps.add(max(routed, key=lambda ident: (span[ident], ident)))
            continue
        arcs = [ident for pair in crossing for ident in pair if shape["loops"].get(ident, {}).get("kind") == "arc"]
        if not arcs:
            break
        no_arc.add(max(arcs, key=lambda ident: (span[ident], ident)))
    return shape


def _logic_crossings(shape):
    """The pairs of edges where one crosses the other, runs along it, or runs through its connector or its label."""
    apart = {**shape["loops"], **shape["jumps"]}
    lines = {ident: list(pairwise(points)) for ident, points in shape["routes"].items()}
    for ident, loop in apart.items():
        lines[ident] = [segment for points in loop["paths"] for segment in pairwise(points)]
    obstacles = [(ident, box) for ident, box in shape["label_boxes"].items()]
    obstacles += [
        (ident, (cx - 9, cy - 9, 18, 18)) for ident, loop in apart.items() for cx, cy in loop.get("circles", [])
    ]
    found = []
    idents = list(lines)
    for i, a in enumerate(idents):
        for b in idents[i + 1 :]:
            if any(_segments_cross(s, t) for s in lines[a] for t in lines[b]):
                found.append((a, b))
    for ident, segments in lines.items():
        for other, box in obstacles:
            if other != ident and any(_segment_through(s, box) for s in segments):
                found.append((ident, other))
    return found


def _segments_cross(s, t):
    """Whether two axis-parallel segments meet inside both, or run along one another."""
    (a, b), (c, d) = s, t
    if a == b or c == d:
        return False
    if a[0] == b[0] and c[1] == d[1]:
        return min(c[0], d[0]) < a[0] < max(c[0], d[0]) and min(a[1], b[1]) < c[1] < max(a[1], b[1])
    if a[1] == b[1] and c[0] == d[0]:
        return _segments_cross(t, s)
    if a[0] == b[0] == c[0] == d[0]:
        return min(a[1], b[1]) < max(c[1], d[1]) and min(c[1], d[1]) < max(a[1], b[1])
    if a[1] == b[1] == c[1] == d[1]:
        return min(a[0], b[0]) < max(c[0], d[0]) and min(c[0], d[0]) < max(a[0], b[0])
    return False


def _boxes_meet(r, s):
    return r[0] < s[0] + s[2] and s[0] < r[0] + r[2] and r[1] < s[1] + s[3] and s[1] < r[1] + r[3]


def _segment_through(segment, box):
    (a, b), (x, y, w, h) = segment, box
    if a[0] == b[0]:
        return x + 1 < a[0] < x + w - 1 and min(a[1], b[1]) < y + h - 1 and max(a[1], b[1]) > y + 1
    return y + 1 < a[1] < y + h - 1 and min(a[0], b[0]) < x + w - 1 and max(a[0], b[0]) > x + 1


def _label_lines(edge, limit=GAP - 70):
    return wrap(edge.get("label", ""), LABEL, limit) + (["REMOVED"] if removable(edge) else [])


def _labelled(edge):
    return bool(edge.get("label") or removable(edge))


def _label_box(x, y, lines):
    """The box of a label's lines, the last on the baseline `y`, from its left edge `x`."""
    return (x, y - LINE * len(lines) + 3, max(width(line, LABEL) for line in lines), LINE * (len(lines) - 1) + 13)


def _connector_end(x, y, lift, lines):
    """One end of a pair of connectors at `x` on a node's top `y`: its circle on a stem, its label's place, and how
    high it reaches above the node with the label's `lines` ([] for none)."""
    circle = (x, y - lift - STEM - CIRCLE)
    label_at = (x + CONNECTOR_LABEL_X, y - lift - CONNECTOR_LABEL_Y)
    tops = [circle[1] - CIRCLE] + ([_label_box(*label_at, lines)[1]] if lines else [])
    return {"circle": circle, "stem": [(x, y), (x, y - lift - STEM)], "label_at": label_at, "height": y - min(tops)}


def _self_loop(k, count, start, right, y, rise, lines):
    """The loop `k` of `count` on the right corner of a node whose top is `y` and right edge `right`: the innermost is
    0 and runs `rise` above the node. Its path, its label's place, how high it reaches with the label's `lines` ([] for
    none), and the rise of the next loop."""
    left, out, back = start + LOOP * (count - 1 - k), right + LOOP_OUT + LOOP * k, y + LOOP_BACK + LOOP_BACK_STEP * k
    label_at = (right + _loop_label_x(count), y - rise - LOOP_LABEL_Y)
    tops = [y - rise - CLEAR] + ([_label_box(*label_at, lines)[1]] if lines else [])
    return {
        "path": [(left, y), (left, y - rise), (out, y - rise), (out, back), (right, back)],
        "label_at": label_at,
        "height": y - min(tops),
        "next": rise + max(LOOP_STEP, LINE * len(lines) + 3),
    }


def _loop_label_x(count):
    """How far right of its node the labels of its `count` loops start."""
    return LOOP_OUT + LOOP * (count - 1) + LOOP_LABEL_X


def _plan_tops(flow, nodes, edges, slots, x, back, jumps, no_arc, routed):
    """What sits on top of each node of a logic flow, from the columns alone, before the nodes are placed: each edge
    back or forward edge drawn apart as an arc (both ends the top of their column, and no earlier arc ends at either
    or spans only part of it) or a pair of connectors; where each one meets each node's top; how labels wrap; how far
    a connector is lifted; where the loops on a node's corner start and how high they rise; and how much room each
    node's top needs above it.

    A connector's label runs right from its circle, so a connector whose label would reach over the connectors to its
    right is lifted above them, and its label ends before an arc to its right, which it cannot be lifted over. Loops
    on a node's own corner take its right end: the other attachments share the rest, from the left end, each one after
    the label before it when they all fit, and the labels end before the loops start. Several loops nest: each next
    one starts further left, rises higher above the label of the one inside it, reaches further out and comes back
    lower; their labels stand in a column right of the outermost one, each just above its own loop's top.

    The labels that reach right of a column share the gap after it with the labels of the routed edges that enter the
    next column, which end 12 before it: when the widest of each would not fit side by side, each side wraps to its
    share, and `route_wrap` gives the routed edges' wraps where a placement finds them meeting. A self-loop's planned
    wrap is the narrow one it falls back to: it is drawn at full width where that meets nothing."""
    top_items = {slot[0] for slot in slots if slot}
    apart = [edge for edge in flow["edges"] if edge["id"] in back | jumps and edge["from"] != edge["to"]]
    apart.sort(key=lambda e: abs(x[e["from"]] - x[e["to"]]))
    plans, arcs, used = {}, [], set()
    for edge in apart:
        source, target = edge["from"], edge["to"]
        low, high = sorted((x[source], x[target]))
        partial = any(a < low < b < high or low < a < high < b for a, b, _ in arcs)
        arc = (
            edge["id"] in back
            and edge["id"] not in no_arc
            and source in top_items
            and target in top_items
            and not partial
            and not {source, target} & used
        )
        if arc:
            inside = [lane for a, b, lane in arcs if low <= a and b <= high]
            lane = 1 + max(inside, default=0)
            arcs.append((low, high, lane))
            used |= {source, target}
            plans[edge["id"]] = ("arc", lane)
        else:
            plans[edge["id"]] = ("connector", None)
    on_top, selfs = {}, {}
    for edge in flow["edges"]:
        if edge["id"] in plans:
            for end in (edge["from"], edge["to"]):
                on_top.setdefault(end, []).append(edge["id"])
        if edge["from"] == edge["to"]:
            selfs.setdefault(edge["from"], []).append(edge)

    def word(edge):
        """The width a label's words need: a long one may break (see `wrap`) rather than run into another label."""
        return min(WHOLE_WORD, max((width(w, LABEL) for w in edge.get("label", "").split()), default=0))

    def column(node):
        return round(x[node] / (COLW + GAP))

    share = GAP - 18  # the gap less the 12 before the next column and 6 between two labels
    entering = {}
    for edge in routed:
        if _labelled(edge):
            widest = max(width(line, LABEL) for line in _label_lines(edge))
            entering[column(edge["to"])] = max(entering.get(column(edge["to"]), 0), widest)
    reach = {}  # how far the labels of a column reach into the gap after it

    def gap_limit(node, offset):
        """The widest a label that starts `offset` right of the node's column may be."""
        if column(node) + 1 not in entering:
            return share - offset
        return max(share / 2, share - entering[column(node) + 1]) - offset

    def fit(edge, limit):
        return min(GAP - 70, max(word(edge) + 1, limit))  # + 1: a word that needs no break stays whole

    spot, lift, wraps, need, loops, above = {}, {}, {}, {}, {}, {}
    for node in nodes:
        is_start = nodes[node]["type"] == "start"
        bx, bw = (x[node] + COLW - START, START) if is_start else (x[node], COLW)
        right, column_end = bx + bw, x[node] + COLW
        spots, own = on_top.get(node, []), selfs.get(node, [])
        here = [edges[e]["from"] == node and plans[e][0] == "connector" and _labelled(edges[e]) for e in spots]
        room = bw - LOOP_SPAN - LOOP * len(own)
        steps = [
            CONNECTOR_LABEL_X + max(width(line, LABEL) for line in _label_lines(edges[e])) + LINE
            if h
            else CONNECTOR_STEP
            for e, h in zip(spots, here, strict=True)
        ]
        if is_start:
            xs = [bx + bw / 2] * len(spots)
        elif not own:
            xs = [bx + bw * (i + 1) / (len(spots) + 1) for i in range(len(spots))]
        elif 16 + sum(steps[:-1]) <= room:
            xs = [bx + 16 + sum(steps[:i]) for i in range(len(spots))]
        else:
            xs = [bx + 16 + (room - 16) * i / len(spots) for i in range(len(spots))]
        spot.update(((node, e), sx) for e, sx in zip(spots, xs, strict=True))
        lines, ends = {}, {}  # of each connector with a label here: the label's lines, and where it ends
        for i, e in enumerate(spots):
            if here[i]:
                label_x = xs[i] + CONNECTOR_LABEL_X
                limit = right - LOOP * len(own) - LOOP_LABEL_X - label_x if own and not is_start else GAP - 70
                wraps[e] = fit(edges[e], min(limit, gap_limit(node, label_x - column_end)))
                lines[i] = _label_lines(edges[e], wraps[e])
                ends[i] = label_x + max(width(line, LABEL) for line in lines[i])
                reach[column(node)] = max(reach.get(column(node), 0), ends[i] - column_end)
        first, heights = None, [0]
        if own:
            first = max([right - LOOP_SPAN - LOOP * (len(own) - 1), *(end + LOOP_LABEL_X for end in ends.values())])
            first = loops[node] = min(first, right - LOOP * len(own))
            offset = right + _loop_label_x(len(own)) - column_end
            rise = LOOP_RISE
            for k, edge in enumerate(own):
                wraps[edge["id"]] = fit(edge, gap_limit(node, offset))
                own_lines = _label_lines(edge, wraps[edge["id"]]) if _labelled(edge) else []
                loop = _self_loop(k, len(own), first, right, 0, rise, own_lines)
                heights.append(loop["height"])
                rise = loop["next"]
                if own_lines:
                    end = offset + max(width(line, LABEL) for line in own_lines)
                    reach[column(node)] = max(reach.get(column(node), 0), end)
        # A label that a long word still keeps over the loops' start is lifted above the loops and their labels. On
        # the start, every spot is its centre: nothing is lifted.
        over_loops = max(heights)
        tops = [0] * len(spots)
        for i in reversed(range(len(spots))):
            e = spots[i]
            if plans[e][0] == "arc":
                continue
            if i in lines and not is_start:
                over = [
                    tops[j]
                    for j in range(i + 1, len(spots))
                    if plans[spots[j]][0] != "arc" and xs[j] - CIRCLE < ends[i] + CLEAR
                ]
                over += [over_loops] if own and ends[i] + CLEAR > first else []
                lift[e] = max([0] + [t + CLEAR + 1 - CONNECTOR_LABEL_Y for t in over])
            up = lift.get(e, 0) if edges[e]["from"] == node else 0
            tops[i] = _connector_end(xs[i], 0, up, lines.get(i, []))["height"]
        need[node] = max([*heights, *tops])
        if need[node] > STEM + 2 * CIRCLE:  # more than one connector with a one-line label needs
            above[node] = need[node] + CLEAR
    route_wrap = {}
    for edge in routed:
        before = column(edge["to"]) - 1
        if before in reach and _labelled(edge):
            limit = share - reach[before]
            if max(width(line, LABEL) for line in _label_lines(edge)) > limit:
                route_wrap[edge["id"]] = fit(edge, limit)
    return {
        "plans": plans,
        "selfs": selfs,
        "route_wrap": route_wrap,
        "spot": spot,
        "lift": lift,
        "wrap": wraps,
        "need": need,
        "loops": loops,
        "above": above,
    }


def _place_logic(flow, nodes, back, forward, level, jumps, no_arc, boxes_of, narrowed=frozenset()):
    """One placement of a logic flow, with the forward edges in `jumps` drawn as connectors and the edges back in
    `no_arc` never as arcs. The labels of the routed edges in `narrowed` wrap to their share of the gap before their
    target's column; a routed label that meets a label reaching into that gap is added to them and the flow is placed
    again."""
    routed = [edge for edge in forward if edge["id"] not in jumps]
    slots = [[] for _ in range(max(level.values(), default=0) + 1)]
    for node in nodes:
        slots[level[node]].append(node)

    chains, neighbors, labels = {}, {}, {}
    incoming = {node: [] for node in nodes}
    outgoing = {node: [] for node in nodes}
    for edge in routed:
        ident, source, target = edge["id"], edge["from"], edge["to"]
        waypoints = [(ident, column) for column in range(level[source] + 1, level[target])]
        for point in waypoints:
            slots[point[1]].append(point)
        chain = chains[ident] = [source, *waypoints, target]
        for a, b in pairwise(chain):
            neighbors.setdefault(a, []).append(b)
            neighbors.setdefault(b, []).append(a)
        incoming[target].append(edge)
        outgoing[source].append(edge)
        labels[ident] = _label_lines(edge)

    def last(item):
        """Where an item sits in its column: nodes first, then the edges passing through it, then exits."""
        if not isinstance(item, str):
            return 1
        return 2 if nodes[item]["type"] == "exit" else 0

    for sweep in range(8):
        ahead = sweep % 2 == 0
        columns = range(1, len(slots)) if ahead else range(len(slots) - 2, -1, -1)
        for column in columns:
            reference = {item: i for i, item in enumerate(slots[column - 1 if ahead else column + 1])}
            here = {item: i for i, item in enumerate(slots[column])}

            def barycenter(item, reference=reference, here=here):
                linked = [reference[n] for n in neighbors.get(item, []) if n in reference]
                return (last(item), sum(linked) / len(linked) if linked else here[item])

            slots[column].sort(key=barycenter)
    for slot in slots:
        slot.sort(key=last)  # edges passing through, then exits, sit below the nodes of their column

    x = {item: column * (COLW + GAP) for column, slot in enumerate(slots) for item in slot}
    edges = {edge["id"]: edge for edge in flow["edges"]}
    top = _plan_tops(flow, nodes, edges, slots, x, back, jumps, no_arc, routed)
    for ident in narrowed:
        labels[ident] = _label_lines(edges[ident], top["route_wrap"][ident])
    box_heights = {ident: logic_box_height(node, boxes_of) for ident, node in nodes.items()}
    heights = {
        ident: max(box_heights[ident], sum(15 * len(labels[e["id"]]) + 14 for e in incoming[ident]) + 16)
        if nodes[ident]["type"] != "start"
        else START
        for ident in nodes
    }
    y, _, total = place_bands(slots, heights, [], chains, x, top["above"])
    for ident, node in nodes.items():
        # The start lines up with the arrow it sends, which enters its target below that target's other labels.
        if node["type"] == "start" and len(outgoing[ident]) == 1 and len(chains[outgoing[ident][0]["id"]]) == 2:
            edge = outgoing[ident][0]
            target = edge["to"]
            ahead_of = sorted(incoming[target], key=lambda e: y[chains[e["id"]][-2]])
            port = y[target] + 8
            for other in ahead_of:
                port += len(labels[other["id"]]) * 15 + 6
                if other is edge:
                    break
                port += 8
            y[ident] = port - START / 2
    routes, *_ = route_edges(routed, chains, incoming, outgoing, labels, x, y, heights, total)
    boxes = {
        ident: (x[ident] + COLW - START, y[ident], START, START)
        if nodes[ident]["type"] == "start"
        else (x[ident], y[ident], COLW, heights[ident])
        for ident in nodes
    }

    label_boxes = {}
    for edge in routed:
        lines = labels[edge["id"]]
        if not _labelled(edge):
            continue
        ex, ey = routes[edge["id"]][-1]
        w = max(width(line, LABEL) for line in lines)
        label_boxes[edge["id"]] = _label_box(ex - 12 - w, ey - 6, lines)

    # Edges back, and forward edges drawn apart: an arc above the drawing, or a pair of numbered connectors on top of
    # their ends (see `_plan_tops`). An edge to its own node loops on that node's corner.
    plans, spot, lift, selfs = top["plans"], top["spot"], top["lift"], top["selfs"]
    loops, number = {}, 0

    def place_label(ident, anchor_start, limit=None):
        """The lines of an edge drawn apart, wrapped to its room, and its label's box."""
        loop, edge = loops[ident], edges[ident]
        loop["lines"] = lines = _label_lines(edge, limit or top["wrap"].get(ident, GAP - 70))
        if not _labelled(edge):
            return
        lx, ly = loop["label_at"]
        label_boxes[ident] = _label_box(
            lx if anchor_start else lx - max(width(line, LABEL) for line in lines) / 2, ly, lines
        )

    for edge in flow["edges"]:
        ident, source, target = edge["id"], edge["from"], edge["to"]
        if ident not in plans or plans[ident][0] == "arc":
            continue
        number += 1
        near = _connector_end(spot[source, ident], boxes[source][1], lift.get(ident, 0), [])
        far = _connector_end(spot[target, ident], boxes[target][1], 0, [])
        loops[ident] = {
            "kind": "connector",
            "number": number,
            "circles": [near["circle"], far["circle"]],
            "paths": [near["stem"], far["stem"][::-1]],
            "label_at": near["label_at"],
        }
        place_label(ident, True)
    route_lines = [segment for points in routes.values() for segment in pairwise(points)]
    for node, own in selfs.items():
        bx, by_, bw, _ = boxes[node]
        right, rise = bx + bw, LOOP_RISE
        for k, edge in enumerate(own):
            loop = _self_loop(k, len(own), top["loops"][node], right, by_, rise, [])
            loops[edge["id"]] = {"kind": "self", "paths": [loop["path"]], "label_at": loop["label_at"]}
            # Its label is planned narrow enough to share the gap after the column with the labels entering the
            # next one; it takes its full width where that meets no other label and no line. It is never taller.
            place_label(edge["id"], True, min(GAP - 70, GAP - 18 - _loop_label_x(len(own))))
            box = label_boxes.get(edge["id"])
            others = [other for ident, other in label_boxes.items() if ident != edge["id"]] + list(boxes.values())
            if box and (
                any(_boxes_meet(box, other) for other in others) or any(_segment_through(t, box) for t in route_lines)
            ):
                place_label(edge["id"], True)
            lines = loops[edge["id"]]["lines"] if box else []
            rise = _self_loop(k, len(own), top["loops"][node], right, by_, rise, lines)["next"]

    # Arcs run 40 above the highest node, and higher still when what sits on a node's top reaches higher.
    tops = [y for loop in loops.values() for points in loop["paths"] for _, y in points]
    tops += [cy - 9 for loop in loops.values() for _, cy in loop.get("circles", [])]
    tops += [box[1] for box in label_boxes.values()]
    ceiling = min([box[1] for box in boxes.values()] + [y + 38 for y in tops], default=0)
    for edge in flow["edges"]:
        ident, source, target = edge["id"], edge["from"], edge["to"]
        if ident not in plans or plans[ident][0] != "arc":
            continue
        sx, tx = spot[source, ident], spot[target, ident]
        sy, ty = boxes[source][1], boxes[target][1]
        lane_y = ceiling - 40 - LANE * (plans[ident][1] - 1)
        loops[ident] = {
            "kind": "arc",
            "paths": [[(sx, sy), (sx, lane_y), (tx, lane_y), (tx, ty)]],
            "label_at": ((sx + tx) / 2, lane_y - 6),
        }
        place_label(ident, False)

    gap_labels = [
        box for ident, box in label_boxes.items() if loops.get(ident, {}).get("kind") in ("self", "connector")
    ]
    meeting = {
        ident
        for ident in top["route_wrap"]
        if ident not in narrowed
        and ident in label_boxes
        and any(_boxes_meet(label_boxes[ident], box) for box in gap_labels)
    }
    if meeting:
        return _place_logic(flow, nodes, back, forward, level, jumps, no_arc, boxes_of, narrowed | meeting)
    apart_forward = {ident: loops.pop(ident) for ident in list(loops) if ident in jumps}
    points = [point for path in routes.values() for point in path]
    points += [point for loop in [*loops.values(), *apart_forward.values()] for path in loop["paths"] for point in path]
    points += [(bx + dx, by_ + dy) for bx, by_, bw, bh in boxes.values() for dx, dy in ((0, 0), (bw, bh))]
    points += [(lx + dx, ly + dy) for lx, ly, lw, lh in label_boxes.values() for dx, dy in ((0, 0), (lw, lh))]
    points += [
        (cx + d, cy + d)
        for loop in [*loops.values(), *apart_forward.values()]
        for cx, cy in loop.get("circles", [])
        for d in (-10, 10)
    ]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return {
        "nodes": nodes,
        "edges": edges,
        "boxes": boxes,
        "heights": heights,
        "routes": routes,
        "labels": labels,
        "loops": loops,
        "jumps": apart_forward,
        "label_boxes": label_boxes,
        "tops": top["need"],
        "bounds": (min(xs, default=0), min(ys, default=0), max(xs, default=0), max(ys, default=0)),
    }


def draw_logic_node(node, box, prefix, status, actor):
    """A logic node: the start as a filled circle; any other as a box with its kind line, its label and, for a step
    with `by`, the icon and name of the box that does it; an exit with a double outline and its outcome's words."""
    ident = node["id"]
    x, y, w, h = box
    removed = status == "removed"
    stroke = C.SEC if removed else C.INK
    out = [f'<g id="{part_id(prefix, "step", ident)}" data-id="{esc(ident)}">']
    if node["type"] == "start":
        fill = C.SEC if removed else (C.TERRA if status == "new" else C.INK)
        out.append(f'<circle cx="{x + w / 2}" cy="{y + h / 2}" r="{w / 2}" fill="{fill}"/>')
        out.append(f"<title>{'Start (removed)' if removed else 'Start'}</title>")
        return out + ["</g>"]
    dash = DASH if removed else ""
    italic = ITALIC if removed else ""
    out.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{C.CREAM if removed else C.LINEN}" stroke="{stroke}" '
        f'stroke-width="1.5"{dash}/>'
    )
    if node["type"] == "exit":
        out.append(
            f'<rect x="{x + 4}" y="{y + 4}" width="{w - 8}" height="{h - 8}" fill="none" stroke="{stroke}" '
            f'stroke-width="1"{dash}/>'
        )
    if status == "new":
        out.append(f'<rect x="{x}" y="{y}" width="7" height="{h}" fill="{C.STRIP}"/>')
    kind = EXIT_WORDS[node["outcome"]] if node["type"] == "exit" else LOGIC_KINDS[node["type"]]
    out.append(
        f'<text x="{x + 14}" y="{y + 22}" font-size="10.5" letter-spacing="0.08em" fill="{C.SEC}">{esc(kind)}</text>'
    )
    tag = {"new": "NEW", "removed": "REMOVED"}.get(status, "")
    if tag:
        out.append(
            f'<text x="{x + w - 12}" y="{y + 22}" text-anchor="end" font-size="10.5" font-weight="700" '
            f'letter-spacing="0.08em" fill="{part_color(status)}">{tag}</text>'
        )
    for i, line in enumerate(logic_label_lines(node)):
        out.append(
            f'<text x="{x + 14}" y="{y + 42 + 19 * i}" font-size="16" font-weight="600" '
            f'fill="{C.SEC if removed else C.HEAD}"{italic}>{esc(line)}</text>'
        )
    if actor is not None:
        ay = y + 42 + 19 * (len(logic_label_lines(node)) - 1) + 12
        out.append(f'<g transform="translate({x + 14} {ay})">{glyph(actor["kind"], stroke)}</g>')
        room = w - 48  # from the name, right of its icon, to the box's right padding
        fit = f' textLength="{room}" lengthAdjust="spacingAndGlyphs"' if width(actor["label"], 12.5) > room else ""
        out.append(
            f'<text x="{x + 34}" y="{ay + 11}" font-size="12.5" fill="{C.SEC}"{italic}{fit}>{esc(actor["label"])}</text>'
        )
    return out + ["</g>"]


def logic_label(lines, x, y, color, italic, anchor="end"):
    return [
        f'<text x="{x:.1f}" y="{y - 15 * (len(lines) - 1 - i):.1f}" text-anchor="{anchor}" font-size="{LABEL}" '
        f'fill="{color}"{italic} paint-order="stroke" stroke="{C.CREAM}" stroke-width="4">{esc(line)}</text>'
        for i, line in enumerate(lines)
    ]


def svg_logic(flow: dict, state: str, layout: dict, view: str) -> str:
    """Render a logic flow from its layout (see `logic_layout`), the same in every version: what a version does not
    have is left out, what it removes is drawn removed and what it adds is drawn new."""
    prefix = f"{quote(view, safe='')}-{state}"
    shape = layout["logic"][view] if view in layout["logic"] else logic_layout(flow, layout)
    left, top, right, bottom = shape["bounds"]
    pad = 24
    w, h = right - left + 2 * pad, bottom - top + 2 * pad
    out = start_svg(f"{left - pad:.1f} {top - pad:.1f} {w:.1f} {h:.1f}", flow["name"], w, h, left - pad, top - pad)
    if not visible(flow, state):
        return "\n".join(out + ["</svg>"])
    out.extend(markers(prefix, ("response",)))
    nodes, marks = shape["nodes"], []
    findings = layout["findings"]

    def target(ident):
        scoped = f"{view}:step:{ident}"
        return scoped if scoped in findings or layout["step_counts"][ident] > 1 else f"step:{ident}"

    for edge in flow["edges"]:
        ident = edge["id"]
        if not all(visible(item, state) for item in (edge, nodes[edge["from"]], nodes[edge["to"]])):
            continue
        status = flow_status(edge, flow, state)
        color = part_color(status)
        dash, italic = (DASH, ITALIC) if status == "removed" else ("", "")
        stroke = (
            f'fill="none" stroke="{color}" stroke-width="{2.2 if status == "new" else 1.6}" stroke-linejoin="round"'
        )
        arrow = f' marker-end="url(#{marker_id(prefix, "response", status)})"'
        out.append(f'<g id="{part_id(prefix, "step", ident)}" data-id="{esc(ident)}">')
        apart = shape["loops"].get(ident) or shape["jumps"].get(ident)
        lines = shape["labels"].get(ident) or (apart or {}).get("lines", [])
        if removable(edge) and status != "removed":
            lines = lines[:-1]
        if ident in shape["routes"]:
            points = shape["routes"][ident]
            path = "M" + " L".join(f"{px:.1f} {py:.1f}" for px, py in points)
            out.append(f'<path d="{path}" {stroke}{dash}{arrow}/>')
            lx, ly = points[-1]
            out.extend(logic_label(lines, lx - 12, ly - 6, color, italic))
        else:
            loop = apart
            for i, points in enumerate(loop["paths"]):
                path = "M" + " L".join(f"{px:.1f} {py:.1f}" for px, py in points)
                end = arrow if i == len(loop["paths"]) - 1 else ""
                out.append(f'<path d="{path}" {stroke}{dash}{end}/>')
            for cx, cy in loop.get("circles", []):
                out.append(
                    f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="9" fill="{C.CREAM}" stroke="{color}" stroke-width="1.5"/>'
                    f'<text x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle" font-size="11" font-weight="700" '
                    f'fill="{color}">{loop["number"]}</text>'
                )
            lx, ly = loop["label_at"]
            anchor = "middle" if loop["kind"] == "arc" else "start"
            out.extend(logic_label(lines, lx, ly, color, italic, anchor))
        out.append("</g>")
        if marks_findings(layout, state) and ident in shape["label_boxes"]:
            bx, by_, _, _ = shape["label_boxes"][ident]
            marks.extend(badges(findings, target(ident), bx - 4, by_ + 6))
    boxes_of = layout["nodes"]
    for ident, node in nodes.items():
        if not visible(node, state):
            continue
        actor = boxes_of.get(node.get("by"))
        box = shape["boxes"][ident]
        out.extend(draw_logic_node(node, box, prefix, flow_status(node, flow, state), actor))
        if marks_findings(layout, state):
            marks.extend(badges(findings, target(ident), box[0] + box[2] - 6, box[1] - 9))
    return finish_svg(out, marks)


def register() -> str:
    """Build the register from the same kind and icon data used in both diagrams."""
    template = Template(resources.read_text("architect/register.html"))
    section = Template(resources.read_text("architect/register-section.html"))
    card = Template(resources.read_text("architect/register-card.html"))
    grouped = {}
    for name, kind in KINDS.items():
        grouped.setdefault(kind["group"], []).append(
            card.substitute(name=esc(name), label=esc(kind["label"]), use=esc(kind["use"]), icon=glyph(name))
        )
    sections = "".join(section.substitute(title=esc(title), cards="".join(cards)) for title, cards in grouped.items())
    css = resources.read_text("architect/register.css") + theme.css(theme.active(), served=False)
    active = theme.active()
    fonts = theme.link_tags(active, served=False) if active.path else ""  # n14n's register links no font
    return template.substitute(css=css, fonts=fonts, sections=sections)


def drawings(design: dict) -> dict[str, str]:
    """The SVGs of each version of a design (see `versions`): `containers-<version>.svg`, `containers-<grouping>-<version>.svg`
    for each other grouping it uses (see `overlays`), and `flow<N>-<version>.svg` for each flow."""
    design = without_nulls(design)
    positions = layout(design)
    files = {}
    for state, _ in versions(design):
        files[f"containers-{state}.svg"] = svg_containers(positions, state)
        for overlay, _ in overlays(design):
            files[f"containers-{overlay}-{state}.svg"] = svg_containers(positions, state, overlay)
        for i, flow in enumerate(design.get("flows", []), 1):
            view = f"flow{i}"
            files[f"{view}-{state}.svg"] = svg_flow(flow, state, positions, view)
    return files
