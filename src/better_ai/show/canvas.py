"""The canvas: placement of groups and components, link routing, the user's moves and boxes, the page data of `/data`,
and the standalone file of `render` and `/export`.

Placement (D4). Each component is a cell: its kind's drawing at the frame its scene returns, with the kind label above,
the point under it and the source line at the bottom, as the page draws them (show.css). A group is a dashed outline
around its cells, packed in rows; the groups run left to right in spec order and wrap into rows. What the user placed
stays where they put it (D6): a moved component at its latest move, whatever its size, and a component that fills a
live box in the box's place and size; a live box no component fills is drawn as it is. The computed groups go around
all of these, so no computed cell overlaps them.

Links run as square connectors through the gaps between cells and groups, found on a grid of the gaps' edges: each
leaves its source and enters its target square to a side, so its last run before the arrowhead is longer than twice
the arrowhead, and its label sits beside one of its runs, clear of every cell, link and other label.

The page data is the shape of interfaces.md; `standalone` writes it into the page template with the styles and script.
"""

from __future__ import annotations

import functools
import heapq
import html
import json
import math
import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from typing import Any

from .. import resources
from ..page import banner, theme
from . import registry
from . import scene as sc
from . import spec as specs

MARGIN = 40  # the canvas's edge to the first group
GAP = 80  # between cells of a group, across and down
GROUP_GAP = 80  # between group outlines, and between a group and what the user placed
PAD = 40  # inside a group outline, on the sides and at the bottom
PAD_TOP = 56  # inside a group outline, at the top: the title sits on the line
PER_ROW = 4  # the most cells in a row of a group
ASPECT = 1.6  # the width of the canvas over its height, which the groups wrap to
CLEAR = 36  # a link keeps this far from a cell it does not start or end at
STUB = 38  # the first and the last run of a link: square to the side, longer than 2 arrowheads
BEND = 40  # what one bend costs a route, in units of length
SPREAD = 30  # links sharing a side of a cell leave or enter this far apart
LABEL_SIZE = 14  # the page writes a link's label in font-message (14px)
LABEL_GAP = 6  # between a link's run and its label
TITLE_SIZE = 15  # a group's title, font-body-strong, on the outline
TITLE_LEFT = 24  # from the outline's left to the title's text (16px left, 8px padding)
TITLE_RAISE = 3  # the title's baseline, below the outline's top line
EDGE_MIN = 10  # no route runs closer than this to the canvas's top or left
KEEP_IN = 12  # a move or a box is kept this far from the canvas's top and left, past the frame margin

# The cell's parts, as show.css draws them: padding and border, the kind label, the point, the drawing, the source.
CELL_EDGE = 21  # 20px padding and the 1px border
KIND = (11, 700, "sans", 14.3, 0.88, 4)  # size, weight, font, line height, letter spacing per character, margin
POINT = (20, 700, "serif", 24.0, 0.0, 12)
SOURCE = (14, 400, "sans", 20.3, 0.0, 0)
BODY_MARGIN = 12
SOURCE_RULE = 5  # the rule above the source line and its padding

DIRS = ((1, 0), (0, 1), (-1, 0), (0, -1))  # right, down, left, up
SIDES = ("right", "bottom", "left", "top")  # the side a direction leaves a cell from


@dataclass
class Cell:
    """A component placed on the canvas."""

    id: str
    group: str
    component: dict
    module: Any
    scene: sc.Scene
    x: float = 0
    y: float = 0
    w: float = 0
    h: float = 0
    moved: bool = False
    fixed: bool = False  # placed by the user: moved, or filling a box

    def box(self) -> sc.Box:
        return sc.Box(self.x, self.y, self.w, self.h)


@dataclass
class Placed:
    """The canvas before its links are routed: cells, group outlines and the live boxes no component fills."""

    cells: list[Cell]
    groups: list[dict]
    boxes: list[dict]
    titles: list[sc.Text] = field(default_factory=list)


# ---------------------------------------------------------------- text and cell sizes


@functools.lru_cache(maxsize=4096)
def _width(text: str, part: tuple) -> float:
    size, weight, font, _, spacing, _ = part
    return sc.text_width(text, size, weight, font) + spacing * len(text)


def _lines(text: str, width: float, part: tuple) -> int:
    """How many lines the text wraps to in `width`, word by word, as the browser wraps it."""
    count, line = 1, ""
    for word in str(text).split():
        trial = f"{line} {word}" if line else word
        if line and _width(trial, part) > width:
            count, line = count + 1, word
        else:
            line = trial
    return count


def _block(text: str, width: float, part: tuple) -> float:
    return _lines(text, width, part) * part[3] + part[5]


def _name(module) -> str:
    return f"{module.NAME}, for {module.TASK}"


def _source(component: dict, document: dict | None) -> dict:
    """The source as the page reads it: text, section, quote and url, each null when the spec has none. A section with
    no url links to the section of the document's address."""
    source = component.get("source")
    if not isinstance(source, dict):
        return {"text": str(source or ""), "section": None, "quote": None, "url": None}
    section, url = source.get("section"), source.get("url")
    address = (document or {}).get("address")
    if not url and address and section not in (None, ""):
        url = f"{str(address).split('#')[0]}#{specs._slug(section)}"
    return {"text": str(source.get("text") or ""), "section": section, "quote": source.get("quote"), "url": url}


def _source_line(source: dict) -> str:
    return "Source: " + source["text"] + (f", {source['section']}" if source["section"] not in (None, "") else "")


def _chrome(inner: float, component: dict, module, document: dict | None) -> float:
    """The height of a cell's parts other than the drawing, for a drawing `inner` units wide."""
    return (
        2 * CELL_EDGE
        + _block(_name(module).upper(), inner, KIND)
        + _block(component.get("point", ""), inner, POINT)
        + BODY_MARGIN
        + SOURCE_RULE
        + _block(_source_line(_source(component, document)), inner, SOURCE)
    )


# ---------------------------------------------------------------- what the log holds


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _boxes(events: list | None) -> dict[str, dict]:
    """The live boxes whose place and size are numbers, kept KEEP_IN from the canvas's top and left or further in."""
    found = {}
    for key, b in specs.live_boxes(events).items():
        if not all(_number(b.get(k)) for k in ("x", "y", "w", "h")) or b["w"] <= 0 or b["h"] <= 0:
            continue
        found[key] = {
            "id": key,
            "x": max(KEEP_IN, b["x"]),
            "y": max(KEEP_IN, b["y"]),
            "w": b["w"],
            "h": b["h"],
            "note": str(b.get("note") or ""),
        }
    return found


def _moves(events: list | None) -> dict[str, tuple[float, float]]:
    return {
        key: (max(KEEP_IN, x), max(KEEP_IN, y))
        for key, (x, y) in specs.latest_moves(events).items()
        if _number(x) and _number(y)
    }


# ---------------------------------------------------------------- placement


def _overlap(a: sc.Box, b: sc.Box, gap: float = 0.0) -> bool:
    return a.x < b.x + b.w + gap and b.x < a.x + a.w + gap and a.y < b.y + b.h + gap and b.y < a.y + a.h + gap


def frame_for(component: dict, module, boxes: dict) -> sc.Box:
    """The frame a component's scene is drawn in: the box it fills, less the cell's kind label, point and source line,
    but never narrower than the kind's preferred width (D21), when `boxes` (the live boxes, by id) holds that box with a
    size; otherwise the kind's preferred size. `check` draws
    the component at the same frame, so data that collides only in a small box is refused."""
    box = boxes.get(component.get("fills")) if component.get("fills") is not None else None
    if box is None or not all(_number(box.get(k)) for k in ("w", "h")) or box["w"] <= 0 or box["h"] <= 0:
        return sc.Box(0, 0, *module.SIZE)
    inner = max(float(module.SIZE[0]), box["w"] - 2 * CELL_EDGE)  # never narrower than the kind prefers (D21)
    return sc.Box(0, 0, inner, max(1.0, box["h"] - _chrome(inner, component, module, None)))


def narrow(module, box: dict) -> float | None:
    """The width a box needs, when it is narrower than the kind's preferred drawing and its cell; else None."""
    needed = module.SIZE[0] + 2 * CELL_EDGE
    return needed if _number(box.get("w")) and box["w"] < needed else None


def box_min() -> dict:
    """The smallest box every registered kind's documented example fits (D24): the widest frame any example needs (at
    least the kind's preferred width) plus the cell's edges; and the tallest frame any example needs at that width, plus
    the cell's kind label, a one-line point and a one-line source. The page draws a new box at least this size."""
    return dict(_box_min(tuple(sorted((name, id(m)) for name, m in registry.KINDS.items()))))


@functools.cache
def _box_min(key: tuple) -> tuple:
    from . import docs  # docs reads the kinds through spec, which imports this module

    kinds = [registry.KINDS[name] for name, _ in key]
    if not kinds:
        return (("w", 0), ("h", 0))
    examples = [(m, docs.example(m)) for m in kinds]
    inner = max(max(float(m.SIZE[0]), m.scene(data, sc.Box(0, 0, *m.SIZE), []).frame.w) for m, data in examples)
    one_line = {"point": "x", "source": "x"}
    h = 0.0
    for m, data in examples:
        tall = float(m.SIZE[1])
        for _ in range(4):  # a drawing given more height may ask for more: draw again at what it asked
            drawn = m.scene(data, sc.Box(0, 0, inner, tall), []).frame
            if drawn.h <= tall + 0.5:
                break
            tall = drawn.h
        h = max(h, tall + _chrome(inner, one_line, m, None))
    return (("w", math.ceil(inner + 2 * CELL_EDGE)), ("h", math.ceil(h)))


def _cells(record: dict, events: list | None) -> tuple[list[Cell], dict[str, dict]]:
    """Each component as a cell, sized from its scene's frame, at the place the user gave it if any; and the live boxes
    no component fills."""
    boxes, moves = _boxes(events), _moves(events)
    document = record.get("document")
    cells, taken = [], set()
    for c in record.get("components") or []:
        module = registry.KINDS[c["kind"]]
        highlight = list(c.get("highlight") or [])
        fills = c.get("fills")
        box = boxes.get(fills) if fills not in taken else None
        if box is not None:
            taken.add(fills)
            drawn = module.scene(c.get("data"), frame_for(c, module, boxes), highlight)
            cell = Cell(c["id"], c["group"], c, module, drawn, box["x"], box["y"], box["w"], box["h"], fixed=True)
        else:
            drawn = module.scene(c.get("data"), sc.Box(0, 0, *module.SIZE), highlight)
            w = drawn.frame.w
            h = drawn.frame.h + _chrome(w, c, module, document)
            cell = Cell(c["id"], c["group"], c, module, drawn, w=math.ceil(w + 2 * CELL_EDGE), h=math.ceil(h))
        if c["id"] in moves:
            cell.x, cell.y = moves[c["id"]]
            cell.moved = cell.fixed = True
        cells.append(cell)
    return cells, {k: b for k, b in boxes.items() if k not in taken}


def _title(group: dict, x: float, y: float) -> sc.Text:
    return sc.Text(x + TITLE_LEFT, y + TITLE_RAISE, str(group.get("title") or ""), TITLE_SIZE, 700)


def _rows(blocks: list, width: float) -> tuple[float, float]:
    """The width and height of the groups wrapped into rows no wider than `width`."""
    x, y, row_h, right = 0.0, 0.0, 0.0, 0.0
    for _, w, h, _ in blocks:
        if x > 0 and x + w > width:
            x, y, row_h = 0.0, y + row_h + GROUP_GAP, 0.0
        right = max(right, x + w)
        x, row_h = x + w + GROUP_GAP, max(row_h, h)
    return right, y + row_h


def _row_width(blocks: list) -> float:
    """The width the groups wrap at: of the first k groups in a row, for each k, the one whose canvas is closest to
    the shape of a window (ASPECT); the wider one on a tie."""
    best, chosen, width = math.inf, 0.0, 0.0
    for _, w, _, _ in blocks:
        width = width + (GROUP_GAP if width else 0) + w
        right, bottom = _rows(blocks, width)
        miss = abs(math.log(max(right, 1) / max(bottom, 1) / ASPECT))
        if miss <= best:
            best, chosen = miss, width
    return chosen


def _in_link_order(members: list, links: list) -> list:
    """The cells of a group, each link's target after its source where the links allow it (a cycle keeps the spec's
    order), so arrows inside a group run with the reading order."""
    ids = {c.id for c in members}
    before = {
        c.id: {k["from"] for k in links if k["to"] == c.id and k["from"] in ids and k["from"] != c.id} for c in members
    }
    done, out, left = set(), [], list(members)
    while left:
        ready = next((c for c in left if before[c.id] <= done), left[0])
        out.append(ready)
        done.add(ready.id)
        left.remove(ready)
    return out


def _gap_between(cell, after, links: list) -> float:
    """The room between two cells side by side: GAP, or more when a link between them carries a label that needs it
    beside its run, clear of both cells."""
    labels = [k["label"] for k in links if {k["from"], k["to"]} == {cell.id, after.id}]
    need = max((_label_width(label) for label in labels), default=0.0)
    return max(GAP, math.ceil(need + 2 * (8 + LABEL_GAP)))


def place(record: dict, events: list | None = None) -> Placed:
    """Cells, group outlines and the boxes left, without the links."""
    cells, boxes = _cells(record, events)
    links = list(record.get("links") or [])
    fixed = [c.box() for c in cells if c.fixed] + [sc.Box(b["x"], b["y"], b["w"], b["h"]) for b in boxes.values()]
    blocks = []  # (group, width, height, [(cell, dx, dy)])
    for g in record.get("groups") or []:
        members = [c for c in cells if c.group == g["id"] and not c.fixed]
        title = _title(g, 0, 0)
        title_w = sc.shape_box(title).x + sc.shape_box(title).w + 2 * TITLE_LEFT
        if not members:  # every component placed by the user: the outline keeps its title, around no cell
            blocks.append((g, math.ceil(title_w), PAD_TOP + PAD, []))
            continue
        members = _in_link_order(members, links)
        per_row = min(PER_ROW, math.ceil(math.sqrt(len(members))))
        offsets, y, width = [], PAD_TOP, 0.0
        for start in range(0, len(members), per_row):
            row = members[start : start + per_row]
            x = PAD
            for cell, after in zip(row, row[1:] + [None], strict=True):
                offsets.append((cell, x, y))
                x += cell.w + (_gap_between(cell, after, links) if after else GAP)
            width = max(width, x - GAP)
            y += max(cell.h for cell in row) + GAP
        w = max(width + PAD, title_w)
        blocks.append((g, math.ceil(w), math.ceil(y - GAP + PAD), offsets))
    target = _row_width(blocks)
    groups, titles = [], []
    x, y, row_h = MARGIN, MARGIN, 0.0
    for g, w, h, offsets in blocks:
        while True:
            if x > MARGIN and x - MARGIN + w > target:
                x, y, row_h = MARGIN, y + row_h + GROUP_GAP, 0.0
            spot = sc.Box(x, y, w, h)
            hit = next((f for f in fixed if _overlap(spot, f, GROUP_GAP)), None)
            if hit is None:
                break
            x = math.ceil(hit.x + hit.w + GROUP_GAP)
        for cell, dx, dy in offsets:
            cell.x, cell.y = x + dx, y + dy
        groups.append({"id": g["id"], "title": g.get("title", ""), "x": x, "y": y, "w": w, "h": h})
        titles.append(_title(g, x, y))
        x, row_h = x + w + GROUP_GAP, max(row_h, h)
    return Placed(cells, groups, list(boxes.values()), titles)


def overlaps(record: dict, events: list | None = None) -> list[str]:
    """What the check digest says of a moved component that lies over another component or a box, once per pair."""
    placed = place(record, events)
    out = []
    cells = placed.cells
    for i, a in enumerate(cells):
        for b in cells[i + 1 :]:
            if (a.moved or b.moved) and _overlap(a.box(), b.box()):
                mover, other = (b, a) if b.moved else (a, b)
                out.append(f"move puts {mover.id!r} over {other.id!r}")
        if a.moved:
            for box in placed.boxes:
                if _overlap(a.box(), sc.Box(box["x"], box["y"], box["w"], box["h"])):
                    out.append(f"move puts {a.id!r} over box {box['id']}")
    return out


# ---------------------------------------------------------------- routing


def _grow(box: sc.Box, by: float) -> tuple[float, float, float, float]:
    return box.x - by, box.y - by, box.x + box.w + by, box.y + box.h + by


def _cuts(p, q, o) -> bool:
    """Does the square segment p-q go into the open rectangle o = (x0, y0, x1, y1)?"""
    x0, y0, x1, y1 = o
    if p[1] == q[1]:
        lo, hi = sorted((p[0], q[0]))
        return y0 < p[1] < y1 and lo < x1 and hi > x0
    lo, hi = sorted((p[1], q[1]))
    return x0 < p[0] < x1 and lo < y1 and hi > y0


def _ports(box: sc.Box, used: dict, key: str):
    """Where a link may leave or enter each side of a cell: (side index, the point on the edge, the stub point out)."""
    out = []
    for d, (dx, dy) in enumerate(DIRS):
        n = used.get((key, d), 0)
        shift = ((n + 1) // 2) * SPREAD * (1 if n % 2 else -1)
        if dx:
            half = box.h / 2
            shift = max(-half + 10, min(half - 10, shift)) if half > 10 else 0
            ex = box.x + box.w if dx > 0 else box.x
            edge = (ex, box.y + half + shift)
        else:
            half = box.w / 2
            shift = max(-half + 10, min(half - 10, shift)) if half > 10 else 0
            ey = box.y + box.h if dy > 0 else box.y
            edge = (box.x + half + shift, ey)
        out.append((d, edge, (edge[0] + dx * STUB, edge[1] + dy * STUB)))
    return out


def _simplify(points: list) -> list:
    out = []
    for p in points:
        if out and out[-1] == p:
            continue
        if len(out) >= 2 and (out[-2][0] == out[-1][0] == p[0] or out[-2][1] == out[-1][1] == p[1]):
            out[-1] = p
            continue
        out.append(p)
    return out


class Grid:
    """The grid of a route: the edges of every obstacle and the stub points, with the nodes and steps inside an
    obstacle blocked."""

    def __init__(self, obstacles: list, points: list):
        xs = {x for o in obstacles for x in (o[0], o[2])} | {p[0] for p in points}
        ys = {y for o in obstacles for y in (o[1], o[3])} | {p[1] for p in points}
        self.xs = sorted(x for x in xs if x >= EDGE_MIN)
        self.ys = sorted(y for y in ys if y >= EDGE_MIN)
        nx, ny = len(self.xs), len(self.ys)
        self.node = bytearray(nx * ny)
        self.step_x = bytearray(nx * ny)  # from (i, j) to (i + 1, j)
        self.step_y = bytearray(nx * ny)  # from (i, j) to (i, j + 1)
        xs, ys = self.xs, self.ys
        for x0, y0, x1, y1 in obstacles:
            ia, ib = bisect_right(xs, x0), bisect_left(xs, x1)
            ja, jb = bisect_right(ys, y0), bisect_left(ys, y1)
            ea, eb = bisect_left(xs, x0), bisect_right(xs, x1) - 1
            fa, fb = bisect_left(ys, y0), bisect_right(ys, y1) - 1
            for j in range(ja, jb):
                row = j * nx
                for i in range(ia, ib):
                    self.node[row + i] = 1
                for i in range(ea, eb):
                    self.step_x[row + i] = 1
            for i in range(ia, ib):
                for j in range(fa, fb):
                    self.step_y[j * nx + i] = 1

    def at(self, p) -> tuple[int, int] | None:
        i, j = bisect_left(self.xs, p[0]), bisect_left(self.ys, p[1])
        if i < len(self.xs) and j < len(self.ys) and self.xs[i] == p[0] and self.ys[j] == p[1]:
            return i, j
        return None

    def open(self, i: int, j: int) -> bool:
        return not self.node[j * len(self.xs) + i]

    def step(self, i: int, j: int, d: int) -> tuple[int, int] | None:
        nx, ny = len(self.xs), len(self.ys)
        dx, dy = DIRS[d]
        ni, nj = i + dx, j + dy
        if not (0 <= ni < nx and 0 <= nj < ny) or self.node[nj * nx + ni]:
            return None
        if dx and self.step_x[j * nx + min(i, ni)]:
            return None
        if dy and self.step_y[min(j, nj) * nx + i]:
            return None
        return ni, nj


def _search(grid: Grid, starts: list, goals: list):
    """The cheapest square route on the grid, by length and bends: from a start (node, direction out) to a goal
    (node, direction in). Returns the grid nodes of the route, or None."""
    xs, ys = grid.xs, grid.ys
    goal_at: dict[tuple[int, int], list[int]] = {}
    for node, d in goals:
        goal_at.setdefault(node, []).append(d)
    targets = [(xs[n[0]], ys[n[1]]) for n, _ in goals]

    def guess(i, j):
        x, y = xs[i], ys[j]
        return min(abs(x - tx) + abs(y - ty) for tx, ty in targets)

    heap, best, parent, count = [], {}, {}, 0
    for (i, j), d in starts:
        state = (i, j, d)
        best[state] = 0.0
        parent[state] = None
        heap.append((guess(i, j), 0.0, count, state, False))
        count += 1
    heapq.heapify(heap)
    while heap:
        _, cost, _, state, done = heapq.heappop(heap)
        if done:
            route = []
            while state is not None:
                route.append((xs[state[0]], ys[state[1]]))
                state = parent[state]
            return route[::-1]
        if cost > best.get(state, math.inf):
            continue
        i, j, d = state
        for d_in in goal_at.get((i, j), ()):
            if d != (d_in + 2) % 4:
                total = cost + (0 if d == d_in else BEND)
                heapq.heappush(heap, (total, total, count, state, True))
                count += 1
        for nd in (d, (d + 1) % 4, (d + 3) % 4):
            nxt = grid.step(i, j, nd)
            if nxt is None:
                continue
            ni, nj = nxt
            step = abs(xs[ni] - xs[i]) + abs(ys[nj] - ys[j]) + (BEND if nd != d else 0)
            new = (ni, nj, nd)
            if cost + step < best.get(new, math.inf):
                best[new] = cost + step
                parent[new] = state
                heapq.heappush(heap, (cost + step + guess(ni, nj), cost + step, count, new, False))
                count += 1
    return None


def _route(source: Cell, target: Cell, solid: list, titles: list, used: dict) -> list:
    """The square route of one link, from a side of its source to a side of its target, clear of every other cell,
    box and group title."""
    obstacles = [_grow(b, CLEAR) for b in solid] + [_grow(sc.shape_box(t), LABEL_GAP) for t in titles]
    others = [o for b, o in zip(solid, obstacles, strict=False) if b not in (source.box(), target.box())]
    others += obstacles[len(solid) :]

    def usable(edge, stub):
        return all(not _cuts(edge, stub, o) for o in others) and not any(
            o[0] < stub[0] < o[2] and o[1] < stub[1] < o[3] for o in obstacles
        )

    outs = [p for p in _ports(source.box(), used, source.id) if usable(p[1], p[2])]
    ins = [p for p in _ports(target.box(), used, target.id) if usable(p[1], p[2])]
    grid = Grid(obstacles, [p[2] for p in outs + ins])
    pairs = [(outs, ins)]
    if source is target:  # a link to itself leaves by one side and comes back by another
        pairs = [([a], [b]) for a in outs for b in ins if a[0] != b[0]]
    found = None
    for leave, enter in pairs:
        starts = [(grid.at(p[2]), p[0]) for p in leave if grid.at(p[2])]
        goals = [(grid.at(p[2]), (p[0] + 2) % 4) for p in enter if grid.at(p[2])]
        route = _search(grid, starts, goals) if starts and goals else None
        if route and (found is None or len(route) < len(found[0])):
            found = (route, leave, enter)
            if source is not target:
                break
    if found is None:  # nothing is clear: the most direct square route
        leave = _ports(source.box(), used, source.id)[0]
        enter = _ports(target.box(), used, target.id)[2]
        route = [leave[2], (enter[2][0], leave[2][1]), enter[2]]
        found = (route, [leave], [enter])
    route, leave, enter = found
    first = next(p for p in leave if p[2] == route[0])
    last = next(p for p in enter if p[2] == route[-1])
    used[(source.id, first[0])] = used.get((source.id, first[0]), 0) + 1
    used[(target.id, last[0])] = used.get((target.id, last[0]), 0) + 1
    return _simplify([first[1], *route, last[1]])


# ---------------------------------------------------------------- labels


def _label_at(box_x: float, box_y: float) -> tuple[float, float]:
    return round(box_x, 1), round(box_y + sc.ASCENT * LABEL_SIZE, 1)


@functools.lru_cache(maxsize=1024)
def _label_width(label: str) -> float:
    return sc.text_width(label, LABEL_SIZE)


def _label_box(label: str, at) -> sc.Box:
    """The box of a label written at `at` (its baseline's start), as scene.shape_box gives it, from its cached width."""
    return sc.Box(at[0], at[1] - sc.ASCENT * LABEL_SIZE, _label_width(label), (sc.ASCENT + sc.DESCENT) * LABEL_SIZE)


def _free(box: sc.Box, solid: list, texts: list, segments: list) -> bool:
    if box.x < EDGE_MIN or box.y < EDGE_MIN:
        return False
    if any(_overlap(box, b, 8) for b in solid) or any(_overlap(box, t, sc.TEXT_GAP + 2) for t in texts):
        return False
    grown = _grow(box, 3)
    return not any(_cuts(p, q, grown) for p, q in segments)


def _label(label: str, route: list, solid: list, texts: list, segments: list) -> tuple[float, float]:
    """Where the label of a link goes: beside its longest run that has room, or else at the nearest free place."""
    w, h = _label_width(label), (sc.ASCENT + sc.DESCENT) * LABEL_SIZE
    runs = sorted(zip(route, route[1:], strict=False), key=lambda s: -(abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1])))
    for p, q in runs:
        for t in (0.5, 0.3, 0.7, 0.15, 0.85):
            x, y = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
            if p[1] == q[1]:
                spots = [(x - w / 2, y - LABEL_GAP - h), (x - w / 2, y + LABEL_GAP)]
                spots += [(x + LABEL_GAP, y - LABEL_GAP - h), (x - LABEL_GAP - w, y - LABEL_GAP - h)]
            else:
                spots = [(x + LABEL_GAP, y - h / 2), (x - LABEL_GAP - w, y - h / 2)]
            for bx, by in spots:
                at = _label_at(bx, by)
                if _free(_label_box(label, at), solid, texts, segments):
                    return at
    p, q = runs[0]
    cx, cy = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    for ring in range(1, 400):
        r = ring * 20
        for k in range(-ring, ring + 1):
            for bx, by in ((cx + k * 20, cy - r), (cx + k * 20, cy + r), (cx - r, cy + k * 20), (cx + r, cy + k * 20)):
                at = _label_at(bx, by)
                if _free(_label_box(label, at), solid, texts, segments):
                    return at
    return _label_at(cx, cy)


# ---------------------------------------------------------------- the page data


def _number_out(v: float) -> float | int:
    r = round(v, 1)
    return int(r) if r == int(r) else r


def page_data(spec: dict, events: list[dict]) -> dict:
    """The data the page draws (`/data`): the placed components as SVG with their text, the groups, the links and the
    boxes. `spec` is a checked spec without nulls, `events` the lines of the log."""
    placed = place(spec, events)
    cells = {c.id: c for c in placed.cells}
    solid = [c.box() for c in placed.cells] + [sc.Box(b["x"], b["y"], b["w"], b["h"]) for b in placed.boxes]
    used: dict = {}
    links = list(spec.get("links") or [])
    routes = [_route(cells[k["from"]], cells[k["to"]], solid, placed.titles, used) for k in links]
    segments = [s for route in routes for s in zip(route, route[1:], strict=False)]
    texts = [sc.shape_box(t) for t in placed.titles]
    drawn = []
    for link, route in zip(links, routes, strict=False):
        at = _label(link["label"], route, solid, texts, segments)
        texts.append(_label_box(link["label"], at))
        drawn.append(
            {
                "from": link["from"],
                "to": link["to"],
                "label": link["label"],
                "path": [[_number_out(x), _number_out(y)] for x, y in route],
                "label_at": [at[0], at[1]],
            }
        )
    document = spec.get("document")
    components = []
    for cell in placed.cells:
        c = cell.component
        components.append(
            {
                "id": cell.id,
                "kind": c["kind"],
                "name": _name(cell.module),
                "point": c.get("point", ""),
                "x": _number_out(cell.x),
                "y": _number_out(cell.y),
                "w": _number_out(cell.w),
                "h": _number_out(cell.h),
                "moved": cell.moved,
                "svg": sc.to_svg(cell.scene, c.get("point", ""), prefix=cell.id),
                "text": "\n".join(cell.module.text(c.get("data"), 72, False)),
                "source": _source(c, document),
                "links": [{"to": k["to"], "label": k["label"]} for k in links if k["from"] == cell.id],
            }
        )
    right = [r.x + r.w for r in solid] + [g["x"] + g["w"] for g in placed.groups] + [t.x + t.w for t in texts]
    bottom = [r.y + r.h for r in solid] + [g["y"] + g["h"] for g in placed.groups] + [t.y + t.h for t in texts]
    for x, y in (p for route in routes for p in route):
        right.append(x)
        bottom.append(y)
    return {
        "title": spec.get("title", ""),
        "subtitle": spec.get("subtitle") or "",
        "lang": spec.get("lang", "en"),
        "size": {"w": math.ceil(max(right, default=0) + MARGIN), "h": math.ceil(max(bottom, default=0) + MARGIN)},
        "groups": placed.groups,
        "components": components,
        "links": drawn,
        "boxes": placed.boxes,
        "box_min": box_min(),
        "keep_in": KEEP_IN,
        "errors": None,
    }


# ---------------------------------------------------------------- the standalone file

MARK = re.compile(r"\{\{([A-Z_]+)\}\}")


def _about(event, ids: set) -> bool:
    """Whether a log line draws or deletes one of the boxes with these ids."""
    if not isinstance(event, dict):
        return False
    return (event.get("type") == "box" and event.get("id") in ids) or (
        event.get("type") == "delete" and event.get("to") in ids
    )


def _theme_css() -> str:
    """The brand theme's colours and font names, after show.css; nothing for n14n."""
    styles = theme.css(theme.active(), served=False)
    return "\n" + styles if styles else ""


def standalone(spec: dict, events: list[dict]) -> str:
    """The canvas alone as one html file, with no band or banner, with its styles, script and data inline, read-only: show/page.html with its
    marks filled in one pass, so a value that holds a mark is not filled again. A mark the template has and this does
    not fill is left empty. A box no component fills is a note to the agent: it is left out, and its room with it."""
    data = page_data(spec, events)
    empty = {b["id"] for b in data["boxes"]}
    if empty:
        kept = [e for e in events if not _about(e, empty)]
        data = page_data(spec, kept)
    values = {
        "LANG": html.escape(str(data["lang"])),
        "TITLE": html.escape(str(data["title"])),
        "ICON": banner.icon_link("show-better"),
        "FONTS": theme.link_tags(theme.active(), served=False, attributes=' media="print" onload="this.media=\'all\'"'),
        "CSS": resources.read_text("page/page.css") + "\n" + resources.read_text("show/show.css") + _theme_css(),
        "MAIN": resources.read_text("show/main.html"),
        "DATA": json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"),
        "SHOW_JS": resources.read_text("page/viewport.js") + "\n" + resources.read_text("show/show.js"),
    }
    return MARK.sub(lambda m: values.get(m[1], ""), resources.read_text("show/page.html"))
