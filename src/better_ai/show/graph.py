"""The layered layout the graph kinds share: concept, route, flow, lanes, tree, structure and decision.

`layout(nodes, edges, direction, lanes)` places nodes in ranks along the direction (down or right), orders each rank
to reduce crossings, and routes every edge with square connectors through the gaps between ranks and between nodes:

- every edge runs forward, from its source's far side to its target's near side; an edge marked `loop`, or one that
  closes a cycle, runs back in an outer channel beyond every node and is drawn with role "loop";
- an edge spanning several ranks passes between the nodes of the ranks it crosses, never through them;
- each edge leaves and enters a node at its own port, and each horizontal run between ranks has its own track, so no
  two edges share a stretch of line and nothing touches an arrowhead;
- the last run before each arrowhead is at least `scene.MIN_LAST_RUN`;
- when any edge has a label, a thin label rank sits between node ranks, and each label sits beside its edge's run in
  it, in space kept for it, so it touches no other text or line;
- lanes, when given, split the cross axis into bands, one per lane, named at their start: columns when the direction
  is down, rows when it is right.

The result is plain geometry (`Layout`); `draw(layout, frame)` adds it to a `Scene` with the direction set. The layout
works in abstract coordinates: `u` across the ranks, `v` along the direction; `right` swaps them at the end.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import scene as sc

DIRECTIONS = ("down", "right")

LABEL_SIZE = 18  # a node's label, bold
NOTE_SIZE = 14  # a node's second line
EDGE_SIZE = 15  # an edge's label
LANE_SIZE = 18  # a lane's name, bold
LINE_GAP = 6  # between a node's label and its note

PAD = 16  # a node's label keeps this far from its sides
NODE_H = 56  # the least height of a node (66 with a note)
PORT_SEP = 16  # ports on one side of a node keep this far apart
PORT_INSET = 14  # the outer ports keep this far from the node's corners
SEP = 40  # a node keeps this far from its neighbours in a rank
GAP_TOP = 16  # the first track below a rank
TRACK_SEP = 14  # between tracks in a gap
GAP_BOTTOM = sc.MIN_LAST_RUN + 8  # the last track above the next rank: the last run before an arrowhead
LABEL_OFF = 8  # a label keeps this far from its run
LOOP_GAP = 32  # the first loop channel keeps this far from the nodes
LOOP_SEP = 16  # loop channels keep this far apart
LANE_PAD = 20  # a lane's nodes keep this far from its sides
HEADER_PAD = 12  # around a lane's name
MARGIN = 12  # the drawing keeps this far from the frame


@dataclass(frozen=True)
class Node:
    id: str
    label: str
    note: str | None = None  # a second, smaller line
    lane: str | None = None
    point: bool = False  # drawn with a terracotta outline
    w: float | None = None  # the least width and height; the label sets them otherwise
    h: float | None = None


@dataclass(frozen=True)
class Edge:
    src: str
    dst: str
    label: str | None = None
    loop: bool = False  # runs back on purpose, such as a flow's repeat
    point: bool = False  # drawn in terracotta


@dataclass
class Route:
    points: list  # the square path, from the source's border to the target's
    label: str | None
    label_box: sc.Box | None  # where the label's text goes
    loop: bool  # routed in the outer channel, drawn with role "loop"
    point: bool


@dataclass
class Lane:
    name: str
    box: sc.Box  # the whole band, its name included
    title: tuple  # (x, y, anchor) of the name's baseline


@dataclass
class Layout:
    direction: str
    w: float
    h: float
    nodes: dict  # node id -> Box
    routes: list  # one Route per edge, in the edges' order
    lanes: list  # Lane, in order
    turned: list  # indexes of edges not marked loop that close a cycle, drawn as loops
    specs: dict = field(default_factory=dict)  # node id -> Node, for draw


# ---------- abstract items ----------


@dataclass
class _Item:
    rank: int
    lane: int
    cu: float  # size across ranks
    cv: float  # size along the direction
    node: str | None = None  # None: a dummy, the run of an edge through this rank
    edge: int | None = None  # a dummy's edge
    label: tuple | None = None  # a label dummy's (cu, cv) of its text
    left: float = 0.0
    top: list = field(default_factory=list)  # (key, offset) of the ports on the near side, in order
    bottom: list = field(default_factory=list)


def _even(x):
    return 2 * math.ceil(x / 2)


def _text_dims(text, size, weight, direction):
    """The (cu, cv) of a text in abstract coordinates."""
    w, h = math.ceil(sc.text_width(text, size, weight)), size
    return (w, h) if direction == "down" else (h, w)


def _node_dims(n, direction):
    w = sc.text_width(n.label, LABEL_SIZE, 700)
    if n.note:
        w = max(w, sc.text_width(n.note, NOTE_SIZE))
    w = max(w + 2 * PAD, n.w or 0)
    h = max(NODE_H if not n.note else LABEL_SIZE + LINE_GAP + NOTE_SIZE + 2 * 14, n.h or 0)
    w, h = _even(w), _even(h)
    return (w, h) if direction == "down" else (h, w)


def _sep(a, b):
    """The room between two neighbours in a rank: runs of edges may lie closer together than nodes."""
    if a is None:
        return 0
    return SEP if a.node is not None or b.node is not None else PORT_SEP


def _packed(members):
    return sum(it.cu for it in members) + sum(_sep(a, b) for a, b in zip(members, members[1:], strict=False))


def _check(nodes, edges, direction, lanes):
    if direction not in DIRECTIONS:
        raise ValueError(f"direction: unknown direction {direction!r}; allowed: {', '.join(DIRECTIONS)}")
    if not nodes:
        raise ValueError("a graph needs one node or more: no nodes")
    seen = set()
    for n in nodes:
        if n.id in seen:
            raise ValueError(f"node {n.id!r} is named twice")
        seen.add(n.id)
    for i, e in enumerate(edges):
        for end in (e.src, e.dst):
            if end not in seen:
                raise ValueError(f"edge {i}: unknown node {end!r}")
        if e.src == e.dst:
            raise ValueError(f"edge {i}: links node {e.src!r} to itself")
    named = [n.lane for n in nodes if n.lane is not None]
    if lanes is None and not named:
        return []
    if lanes is None:
        lanes = list(dict.fromkeys(named))
    for n in nodes:
        if n.lane is None:
            raise ValueError(f"node {n.id!r} has no lane; every node needs one when the graph has lanes")
        if n.lane not in lanes:
            raise ValueError(f"node {n.id!r}: unknown lane {n.lane!r}; allowed: {', '.join(lanes)}")
    return list(lanes)


# ---------- ranks ----------


def _back_edges(ids, edges, candidates):
    """The edges among `candidates` that close a cycle, found by a depth-first search in the nodes' order."""
    out = {i: [] for i in ids}
    for k in candidates:
        out[edges[k].src].append(k)
    state = dict.fromkeys(ids, 0)  # 0 new, 1 on the stack, 2 done
    back = set()
    for root in ids:
        if state[root]:
            continue
        stack = [(root, 0)]
        state[root] = 1
        while stack:
            v, i = stack[-1]
            if i == len(out[v]):
                state[v] = 2
                stack.pop()
                continue
            stack[-1] = (v, i + 1)
            k = out[v][i]
            w = edges[k].dst
            if state[w] == 1:
                back.add(k)
            elif state[w] == 0:
                state[w] = 1
                stack.append((w, 0))
    return back


def _ranks(ids, edges, forward):
    """The longest-path rank of each node over the forward edges."""
    ins = {i: 0 for i in ids}
    outs = {i: [] for i in ids}
    for k in forward:
        ins[edges[k].dst] += 1
        outs[edges[k].src].append(edges[k].dst)
    rank = dict.fromkeys(ids, 0)
    ready = [i for i in ids if ins[i] == 0]
    while ready:
        v = ready.pop(0)
        for w in outs[v]:
            rank[w] = max(rank[w], rank[v] + 1)
            ins[w] -= 1
            if ins[w] == 0:
                ready.append(w)
    return rank


# ---------- ordering ----------


def _crossings(layers, ups):
    total = 0
    for r in range(1, len(layers)):
        index = {id(it): i for i, it in enumerate(layers[r - 1])}
        segs = [(index[id(u)], j) for j, it in enumerate(layers[r]) for u in ups[id(it)]]
        for a in range(len(segs)):
            for b in range(a + 1, len(segs)):
                if (segs[a][0] - segs[b][0]) * (segs[a][1] - segs[b][1]) < 0:
                    total += 1
    return total


def _order(layers, ups, downs):
    """Barycentre sweeps, keeping the order with the fewest crossings; lanes stay in their order."""
    best, best_count = [list(layer) for layer in layers], _crossings(layers, ups)
    for sweep in range(12):
        down = sweep % 2 == 0
        ranks = range(1, len(layers)) if down else range(len(layers) - 2, -1, -1)
        for r in ranks:
            near = layers[r - 1] if down else layers[r + 1]
            index = {id(it): i for i, it in enumerate(near)}
            links = ups if down else downs

            def key(pair, index=index, links=links):
                i, it = pair
                ns = [index[id(n)] for n in links[id(it)]]
                return (it.lane, sum(ns) / len(ns) if ns else i, i)

            layers[r] = [it for _, it in sorted(enumerate(layers[r]), key=key)]
        count = _crossings(layers, ups)
        if count < best_count:
            best, best_count = [list(layer) for layer in layers], count
    return best


# ---------- tracks ----------


def _tracks(nets):
    """Track indexes for the nets of one gap: each net is (tops, bottoms), pins in u. A pin of one net inside another's
    span decides which runs above, so that its vertical does not cross the other's horizontal; nets whose spans meet
    never share a track."""
    spans = [(min(t + b), max(t + b)) for t, b in nets]
    above = {i: set() for i in range(len(nets))}  # i -> nets that must run above i
    hard = {i: set() for i in range(len(nets))}  # the part of `above` that keeps two verticals apart
    for i, (lo, hi) in enumerate(spans):
        for j, (tops, bottoms) in enumerate(nets):
            if i == j:
                continue
            if any(lo - 0.5 <= x <= hi + 0.5 for x in tops):
                above[i].add(j)
            if any(lo - 0.5 <= x <= hi + 0.5 for x in bottoms):
                above[j].add(i)
            if any(abs(a - b) < PORT_SEP for a in nets[i][0] for b in bottoms):
                above[j].add(i)  # i's vertical comes down where j's goes on down: i must run above, or they overlap
                hard[j].add(i)
    order, left = [], set(range(len(nets)))
    while left:
        free = [i for i in sorted(left) if not (above[i] & left)]
        if not free:  # a cycle: give way on a crossing, never on an overlap
            free = sorted((i for i in left if not (hard[i] & left)), key=lambda i: (len(above[i] & left), i))
        pick = free[0] if free else min(sorted(left), key=lambda i: len(above[i] & left))
        order.append(pick)
        left.discard(pick)
    track = {}
    for i in order:
        t = max((track[j] + 1 for j in above[i] if j in track), default=0)
        lo, hi = spans[i]
        while any(track[j] == t and spans[j][0] - PORT_SEP < hi and lo < spans[j][1] + PORT_SEP for j in track):
            t += 1
        track[i] = t
    return [track[i] for i in range(len(nets))]


# ---------- the layout ----------


def layout(nodes, edges, direction="down", lanes=None):
    """Place `nodes` and route `edges` (see the module's docstring). Raises ValueError on a graph it cannot draw."""
    nodes, edges = list(nodes), list(edges)
    lane_names = _check(nodes, edges, direction, lanes)
    lane_of = {n.id: (lane_names.index(n.lane) if lane_names else 0) for n in nodes}
    ids = [n.id for n in nodes]
    specs = {n.id: n for n in nodes}

    candidates = [k for k, e in enumerate(edges) if not e.loop]
    back = _back_edges(ids, edges, candidates)
    rank = _ranks(ids, edges, [k for k in candidates if k not in back])
    turned = sorted(back)
    loops = [k for k, e in enumerate(edges) if (e.loop or k in back) and rank[e.dst] <= rank[e.src]]
    forward = [k for k in range(len(edges)) if k not in loops]
    step = 2 if any(edges[k].label for k in forward) else 1
    rank = {i: r * step for i, r in rank.items()}
    count = max(rank.values()) + 1

    # Items: the nodes, and for each forward edge a dummy in each rank it crosses.
    items = {i: _Item(rank[i], lane_of[i], *_node_dims(specs[i], direction), node=i) for i in ids}
    layers = [[] for _ in range(count)]
    for i in ids:
        layers[rank[i]].append(items[i])
    chains = {}
    for k in forward:
        e = edges[k]
        chain = [items[e.src]]
        for r in range(rank[e.src] + 1, rank[e.dst]):
            if r == rank[e.src] + 1 and e.label:
                dims = _text_dims(e.label, EDGE_SIZE, 400, direction)
                d = _Item(r, lane_of[e.dst], LABEL_OFF + dims[0], dims[1], edge=k, label=dims)
            else:
                d = _Item(r, lane_of[e.dst], 0, 0, edge=k)
            layers[r].append(d)
            chain.append(d)
        chain.append(items[e.dst])
        chains[k] = chain
    ups = {id(it): [] for layer in layers for it in layer}
    downs = {id(it): [] for layer in layers for it in layer}
    for chain in chains.values():
        for a, b in zip(chain, chain[1:], strict=False):
            downs[id(a)].append(b)
            ups[id(b)].append(a)
    layers = _order(layers, ups, downs)
    pos = {id(it): i for layer in layers for i, it in enumerate(layer)}

    # Loop channels: the shorter loops nearer the nodes.
    loops.sort(key=lambda k: (rank[edges[k].src] - rank[edges[k].dst], rank[edges[k].src], k))
    channel_of = {k: c for c, k in enumerate(loops)}

    # Ports: forward edges in the order of the item at their other end, then loops, the outermost first.
    for k, chain in chains.items():
        for a, b in zip(chain, chain[1:], strict=False):
            a.bottom.append(((0, pos[id(b)], k), ("f", k, b.rank)))
            b.top.append(((0, pos[id(a)], k), ("f", k, b.rank)))
    for k in loops:
        e = edges[k]
        items[e.src].bottom.append(((1, -channel_of[k], k), ("out", k)))
        items[e.dst].top.append(((1, -channel_of[k], k), ("in", k)))
    for layer in layers:
        for it in layer:
            it.top = [key for _, key in sorted(it.top)]
            it.bottom = [key for _, key in sorted(it.bottom)]
            if it.node is not None:
                most = max(len(it.top), len(it.bottom))
                it.cu = max(it.cu, _even((most - 1) * PORT_SEP + 2 * PORT_INSET))

    def offsets(it, side):
        if it.node is None:
            return {key: 0 for key in side}
        k = len(side)
        return {key: it.cu / 2 + (i - (k - 1) / 2) * PORT_SEP for i, key in enumerate(side)}

    top_off = {id(it): offsets(it, it.top) for layer in layers for it in layer}
    bottom_off = {id(it): offsets(it, it.bottom) for layer in layers for it in layer}

    # Positions across the ranks.
    lane_boxes = []
    local = {}  # with lanes: each item's place inside its lane band, from the band's inner edge

    def place_lanes():
        """The lane bands from their members' local places, and every item's place from its band's."""
        lane_boxes.clear()
        start = 0
        for li, name in enumerate(lane_names):
            head = _text_dims(name, LANE_SIZE, 700, direction)[0] + 2 * HEADER_PAD
            members = [it for layer in layers for it in layer if it.lane == li]
            packed = max((local[id(it)] + it.cu for it in members), default=0)
            size = _even(max(packed + 2 * LANE_PAD, head))
            pad = (size - packed) // 2
            for it in members:
                it.left = start + pad + local[id(it)]
            lane_boxes.append((start, size))
            start += size
        return start

    if lane_names:
        widths = {}
        for r, layer in enumerate(layers):
            for li in range(len(lane_names)):
                members = [it for it in layer if it.lane == li]
                widths[(r, li)] = _packed(members)
        for li in range(len(lane_names)):
            most = max(w for (_, lj), w in widths.items() if lj == li)
            for r, layer in enumerate(layers):
                members = [it for it in layer if it.lane == li]
                u = round((most - widths[(r, li)]) / 2)
                for prev, it in zip([None, *members], members, strict=False):
                    u += _sep(prev, it)
                    local[id(it)] = u
                    u += it.cu
        place_lanes()
    else:
        for layer in layers:
            u = 0
            for prev, it in zip([None, *layer], layer, strict=False):
                u += _sep(prev, it)
                it.left = u
                u += it.cu

        def place(layer, wanted):
            n = len(layer)
            a = [0.0] * n
            for i, it in enumerate(layer):
                a[i] = wanted[i] if i == 0 else max(wanted[i], a[i - 1] + layer[i - 1].cu + _sep(layer[i - 1], it))
            b = [0.0] * n
            for i in range(n - 1, -1, -1):
                b[i] = (
                    wanted[i] if i == n - 1 else min(wanted[i], b[i + 1] - _sep(layer[i], layer[i + 1]) - layer[i].cu)
                )
            prev = None
            for i, it in enumerate(layer):
                u = round((a[i] + b[i]) / 2)
                if prev is not None:
                    u = max(u, prev.left + prev.cu + _sep(prev, it))
                it.left = u
                prev = it

        def wanted(it, near_side):
            if near_side == "up":
                vals = [
                    a.left + bottom_off[id(a)][key] - top_off[id(it)][key]
                    for key in it.top if key[0] == "f"
                    for a in ups[id(it)] if key in bottom_off[id(a)]
                ]  # fmt: skip
            else:
                vals = [
                    b.left + top_off[id(b)][key] - bottom_off[id(it)][key]
                    for key in it.bottom if key[0] == "f"
                    for b in downs[id(it)] if key in top_off[id(b)]
                ]  # fmt: skip
            if not vals:
                return it.left
            vals.sort()
            mid = len(vals) // 2
            return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2

        for sweep in range(8):
            if sweep % 2 == 0:
                for r in range(1, count):
                    place(layers[r], [wanted(it, "up") for it in layers[r]])
            else:
                for r in range(count - 2, -1, -1):
                    place(layers[r], [wanted(it, "down") for it in layers[r]])
        low = min(it.left for layer in layers for it in layer)
        for layer in layers:
            for it in layer:
                it.left -= low

    def port(it, side, key):
        return it.left + (top_off if side == "top" else bottom_off)[id(it)][key]

    def forward_nets(g):
        """The forward runs through gap g that turn: (top pin, bottom pin, upper item, lower item, port key)."""
        out = []
        for it in layers[g]:
            for key in it.bottom:
                if key[0] == "f":
                    nxt = next(b for b in downs[id(it)] if key in top_off[id(b)])
                    s, t = port(it, "bottom", key), port(nxt, "top", key)
                    if s != t:
                        out.append((s, t, it, nxt, key))
        return out

    def overlap_cycle(g):
        """The lower item of one link in a cycle of runs in gap g that must each run above the next, or None: a run
        whose vertical comes down within PORT_SEP of where another's goes on down must run above it, or they overlap."""
        nets = [([(s, it)], [(t, nxt)]) for s, t, it, nxt, _ in forward_nets(g)]
        for k in loops:
            e = edges[k]
            if rank[e.src] == g:
                nets.append(([(port(items[e.src], "bottom", ("out", k)), items[e.src])], []))
            if rank[e.dst] - 1 == g:
                nets.append(([], [(port(items[e.dst], "top", ("in", k)), items[e.dst])]))
        below = {i: [] for i in range(len(nets))}  # i -> (j, j's lower item): i must run above j
        for i, (tops, _) in enumerate(nets):
            for j, (_, bottoms) in enumerate(nets):
                for a, _ in tops:
                    for b, lower in bottoms:
                        if i != j and abs(a - b) < PORT_SEP:
                            below[i].append((j, lower))
        state = dict.fromkeys(below, 0)

        def visit(i):
            state[i] = 1
            for j, lower in below[i]:
                if state[j] == 1:
                    return lower
                if state[j] == 0 and (found := visit(j)) is not None:
                    return found
            state[i] = 2
            return None

        for i in below:
            if state[i] == 0 and (found := visit(i)) is not None:
                return found
        return None

    # Runs that must each run above the next, in a cycle, would overlap whatever their tracks: move the right part of
    # the lower rank (of its lane, with lanes) over until no cycle is left.
    for g in range(count - 1):
        for _ in range(4 * len(layers[g + 1]) + 4):
            lower = overlap_cycle(g)
            if lower is None:
                break
            layer = layers[g + 1]
            for it in layer[layer.index(lower) :]:
                if it.lane != lower.lane:
                    continue
                if lane_names:
                    local[id(it)] += 2 * PORT_SEP
                else:
                    it.left += 2 * PORT_SEP
            if lane_names:
                place_lanes()
    extent = place_lanes() if lane_names else max(it.left + it.cu for layer in layers for it in layer)

    # Loop channels and their labels, beyond the nodes.
    channel_u, loop_label = {}, {}
    u = extent + LOOP_GAP
    for k in loops:
        channel_u[k] = u
        u += LOOP_SEP
        if edges[k].label:
            dims = _text_dims(edges[k].label, EDGE_SIZE, 400, direction)
            loop_label[k] = dims
            u += LABEL_OFF + dims[0]
    cross = u - LOOP_SEP if loops else extent

    # Sizes along the direction: the header, the ranks and the gaps between them.
    band = [max((it.cv for it in layer), default=0) for layer in layers]
    loop_band = {}
    for k in loops:
        e = edges[k]
        if k in loop_label:
            r = (rank[e.dst] + rank[e.src]) // 2
            loop_band[k] = r
            band[r] = max(band[r], loop_label[k][1] + 8)
    gaps = {}  # gap g lies after rank g; gap -1 before rank 0
    for g in range(-1, count):
        nets, keys = [], []
        if 0 <= g < count - 1:
            for s, t, _, _, key in forward_nets(g):
                nets.append(([s], [t]))
                keys.append(key)
        for k in loops:
            e = edges[k]
            if rank[e.src] == g:
                nets.append(([port(items[e.src], "bottom", ("out", k)), channel_u[k]], []))
                keys.append(("out", k))
            if rank[e.dst] - 1 == g:
                nets.append(([], [port(items[e.dst], "top", ("in", k)), channel_u[k]]))
                keys.append(("in", k))
        if not nets and not 0 <= g < count - 1:
            continue
        tracks = _tracks(nets) if nets else []
        gaps[g] = {"tracks": dict(zip(keys, tracks, strict=True)), "size": max(GAP_TOP + GAP_BOTTOM,
                   GAP_TOP + (max(tracks, default=0)) * TRACK_SEP + GAP_BOTTOM)}  # fmt: skip

    header = 0
    if lane_names:
        header = max(_text_dims(name, LANE_SIZE, 700, direction)[1] for name in lane_names) + 2 * HEADER_PAD
    v = header
    band_v, gap_v = [], {}
    if -1 in gaps:
        gap_v[-1] = v
        v += gaps[-1]["size"]
    for r in range(count):
        band_v.append(v)
        v += band[r]
        if r in gaps:
            gap_v[r] = v
            v += gaps[r]["size"]
    length = v

    def item_top(it):
        return band_v[it.rank] + (band[it.rank] - it.cv) / 2 if it.node else band_v[it.rank]

    def item_bottom(it):
        return item_top(it) + it.cv if it.node else band_v[it.rank] + band[it.rank]

    def track_v(g, key):
        return gap_v[g] + GAP_TOP + gaps[g]["tracks"][key] * TRACK_SEP

    # To real coordinates.
    def pt(u, v):
        return (u + MARGIN, v + MARGIN) if direction == "down" else (v + MARGIN, u + MARGIN)

    def box(u, v, cu, cv):
        x, y = pt(u, v)
        return sc.Box(x, y, cu, cv) if direction == "down" else sc.Box(x, y, cv, cu)

    def simplify(points):
        out = []
        for p in points:
            if out and p == out[-1]:
                continue
            if len(out) >= 2 and ((out[-2][0] == out[-1][0] == p[0]) or (out[-2][1] == out[-1][1] == p[1])):
                out[-1] = p
            else:
                out.append(p)
        return out

    routes = []
    for k, e in enumerate(edges):
        label_box = None
        if k in chains:
            chain = chains[k]
            first = chain[0]
            key0 = next(x for x in first.bottom if x[0] == "f" and x[1] == k and x[2] == chain[1].rank)
            s = port(first, "bottom", key0)
            pts = [(s, item_bottom(first))]
            for a, b in zip(chain, chain[1:], strict=False):
                keyab = ("f", k, b.rank)
                s, t = port(a, "bottom", keyab), port(b, "top", keyab)
                if keyab in gaps[a.rank]["tracks"]:
                    y = track_v(a.rank, keyab)
                    pts += [(s, y), (t, y)]
                pts.append((t, item_top(b)))
                if b.label:
                    cu, cv = b.label
                    mid = band_v[b.rank] + band[b.rank] / 2
                    label_box = box(b.left + LABEL_OFF, mid - cv / 2, cu, cv)
            points = [pt(*p) for p in simplify(pts)]
            loop = False
        else:
            src, dst = items[e.src], items[e.dst]
            p = port(src, "bottom", ("out", k))
            q = port(dst, "top", ("in", k))
            c = channel_u[k]
            y1, y2 = track_v(rank[e.src], ("out", k)), track_v(rank[e.dst] - 1, ("in", k))
            pts = [(p, item_bottom(src)), (p, y1), (c, y1), (c, y2), (q, y2), (q, item_top(dst))]
            points = [pt(*x) for x in simplify(pts)]
            if k in loop_label:
                cu, cv = loop_label[k]
                r = loop_band[k]
                mid = band_v[r] + band[r] / 2
                label_box = box(c + LABEL_OFF, mid - cv / 2, cu, cv)
            loop = True
        routes.append(Route(points, e.label or None, label_box if e.label else None, loop, e.point))

    lanes_out = []
    for name, (start, size) in zip(lane_names, lane_boxes, strict=False):
        b = box(start, 0, size, length)
        if direction == "down":
            title = (b.x + b.w / 2, MARGIN + HEADER_PAD + sc.ASCENT * LANE_SIZE, "middle")
        else:
            title = (MARGIN + HEADER_PAD, b.y + b.h / 2 + (sc.ASCENT - 0.5) * LANE_SIZE, "start")
        lanes_out.append(Lane(name, b, title))

    w, h = (cross, length) if direction == "down" else (length, cross)
    return Layout(
        direction=direction,
        w=w + 2 * MARGIN,
        h=h + 2 * MARGIN,
        nodes={i: box(items[i].left, item_top(items[i]), items[i].cu, items[i].cv) for i in ids},
        routes=routes,
        lanes=lanes_out,
        turned=[k for k in turned if k in loops],
        specs=specs,
    )


# ---------- drawing ----------


def draw(lay, frame=None):
    """A Scene of the layout, with its direction set. A larger `frame` centres the drawing in it; a smaller one is
    widened to the layout's size, since the drawing scales with its viewBox."""
    if frame is None:
        frame = sc.Box(0, 0, lay.w, lay.h)
    frame = sc.Box(frame.x, frame.y, max(frame.w, lay.w), max(frame.h, lay.h))
    dx, dy = frame.x + (frame.w - lay.w) / 2, frame.y + (frame.h - lay.h) / 2
    s = sc.Scene(frame, direction=lay.direction)

    for i, lane in enumerate(lay.lanes):
        b = lane.box
        x0, y0, x1, y1 = b.x + dx, b.y + dy, b.x + b.w + dx, b.y + b.h + dy
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        s.add(sc.Path(corners, stroke="line", width=1, fill="linen" if i % 2 else "cream", role="lane"))
        x, y, anchor = lane.title
        s.add(sc.Text(x + dx, y + dy, lane.name, LANE_SIZE, 700, fill="heading", anchor=anchor))

    for r in lay.routes:
        pts = [(x + dx, y + dy) for x, y in r.points]
        s.add(sc.Path(pts, stroke="terracotta" if r.point else "ink", width=3 if r.point else 1.5, arrow=True,
                      role="loop" if r.loop else None))  # fmt: skip
        if r.label_box is not None:
            b = r.label_box
            s.add(sc.Text(b.x + dx, b.y + dy + sc.ASCENT * EDGE_SIZE, r.label, EDGE_SIZE, fill="muted"))

    for nid, b in lay.nodes.items():
        n = lay.specs[nid]
        x, y = b.x + dx, b.y + dy
        s.add(sc.Rect(x, y, b.w, b.h, fill="cream", stroke="terracotta" if n.point else "sand",
                      width=2 if n.point else 1))  # fmt: skip
        cx, cy = x + b.w / 2, y + b.h / 2
        if n.note:
            top = cy - (LABEL_SIZE + LINE_GAP + NOTE_SIZE) / 2
            s.add(sc.Text(cx, top + sc.ASCENT * LABEL_SIZE, n.label, LABEL_SIZE, 700, fill="heading", anchor="middle"))
            note_top = top + LABEL_SIZE + LINE_GAP
            s.add(sc.Text(cx, note_top + sc.ASCENT * NOTE_SIZE, n.note, NOTE_SIZE, anchor="middle"))
        else:
            s.add(sc.Text(cx, cy + (sc.ASCENT - 0.5) * LABEL_SIZE, n.label, LABEL_SIZE, 700, fill="heading",
                          anchor="middle"))  # fmt: skip
    return s
