"""The layered layout the graph kinds share: concept, route, flow, lanes, tree, structure and decision.

`layout(nodes, edges, direction, lanes)` places nodes in ranks along the direction (down or right), orders each rank
to reduce crossings, and routes every edge with square connectors:

- a plain edge runs forward through the gaps between ranks and between nodes, from its source's far side to its
  target's near side; an edge spanning several ranks passes between the nodes of the ranks it crosses;
- a `beside` edge puts its target in its source's rank, right after it across the direction, and runs straight
  between them through the rank's middle, its label above the run;
- a `side` edge runs in its own channel beyond every node, from its source's far side across the direction to its
  target's, its label beside the channel: a relation that leaves a reading spine straight;
- an edge marked `loop`, or one the layout turns because it closes a cycle or joins nodes in one rank, runs back in a
  channel the same way and is drawn with role "loop";
- a channel edge leaves or enters through a node's far side when the node is the last of its rank, otherwise through
  its top or bottom and a track in the gap;
- each edge has its own port on each node, and each run along a gap its own track, so no two edges share a stretch of
  line and nothing touches an arrowhead; the last run before each arrowhead is at least `scene.MIN_LAST_RUN`;
- a thin label rank sits after a node rank whose plain edges carry a label, and each label sits beside its run in it;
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
STYLES = ("ink", "border")

LABEL_SIZE = 18  # a node's label, bold
NOTE_SIZE = 14  # a node's second line
EDGE_SIZE = 15  # an edge's label
LANE_SIZE = 18  # a lane's name, bold
BADGE_SIZE = 17  # the number in a node's badge, bold
LINE_GAP = 6  # between a node's label and its note

PAD = 16  # a node's label keeps this far from its sides
NODE_H = 56  # the least height of a node (66 with a note)
BADGE_R = 16  # the least radius of a badge
BADGE_GAP = 10  # between a badge and the label
PORT_SEP = 16  # ports on one side of a node keep this far apart
PORT_INSET = 14  # the outer ports keep this far from the node's corners
SEP = 40  # a node keeps this far from its neighbours in a rank
GAP_TOP = 16  # the first track below a rank
TRACK_SEP = 14  # between tracks in a gap
GAP_BOTTOM = sc.MIN_LAST_RUN + 8  # the last track above the next rank: the last run before an arrowhead
LABEL_OFF = 8  # a label keeps this far from its run
REGION_PAD = 6  # around a channel's label, in the room kept for it
LOOP_GAP = 32  # the first channel keeps this far from the nodes
LOOP_SEP = 16  # channels keep this far apart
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
    badge: str | None = None  # up to 3 characters, such as a step's number, in a circle before the label
    w: float | None = None  # the least width and height; the label sets them otherwise
    h: float | None = None


@dataclass(frozen=True)
class Edge:
    src: str
    dst: str
    label: str | None = None
    loop: bool = False  # runs back on purpose, such as a flow's repeat
    beside: bool = False  # the target sits in the source's rank, right after it
    side: bool = False  # runs in its own channel beyond the nodes, from far side to far side
    point: bool = False  # drawn in terracotta
    style: str = "ink"  # "ink" or "border"
    arrow: bool = True


@dataclass
class Route:
    points: list  # the square path, from the source's border to the target's
    label: str | None
    label_box: sc.Box | None  # where the label's text goes
    kind: str  # "forward", "beside", "side" or "loop" (a channel edge drawn with role "loop")
    point: bool
    style: str = "ink"
    arrow: bool = True
    src: str | None = None  # the edge's ends, for the value a reader can open
    dst: str | None = None

    @property
    def loop(self):
        return self.kind == "loop"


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
    # Indexes of edges not marked loop that the layout draws as loops, because they close a cycle or join two nodes
    # it puts in one rank (beside each other). A kind's check() must refuse them, or accept that they run back.
    turned: list
    specs: dict = field(default_factory=dict)  # node id -> Node, for draw


# ---------- abstract items ----------


@dataclass
class _Item:
    rank: int
    lane: int
    cu: float  # size across ranks
    cv: float  # size along the direction
    node: str | None = None  # None: a dummy, the run of an edge through this rank
    label: tuple | None = None  # a label dummy's (cu, cv) of its text
    group: str | None = None  # the first node of its beside chain
    prev: _Item | None = None  # the node it sits beside, right before it
    gap: float = 0  # the room after `prev`
    chain: int = 0  # its place in its beside chain
    last: bool = False  # it would rather be the last of its rank: it has a channel edge
    left: float = 0.0
    top: list = field(default_factory=list)  # port keys on the near side, in order
    bottom: list = field(default_factory=list)  # on the far side
    far: list = field(default_factory=list)  # on the far side across the direction


def _even(x):
    return 2 * math.ceil(x / 2)


def _text_dims(text, size, weight, direction):
    """The (cu, cv) of a text in abstract coordinates."""
    w, h = math.ceil(sc.text_width(text, size, weight)), size
    return (w, h) if direction == "down" else (h, w)


def _badge_r(n):
    return max(BADGE_R, sc.text_width(n.badge, BADGE_SIZE, 700) / 2 + 6)


def _node_dims(n, direction):
    w = sc.text_width(n.label, LABEL_SIZE, 700)
    if n.note:
        w = max(w, sc.text_width(n.note, NOTE_SIZE))
    if n.badge:
        w += 2 * _badge_r(n) + BADGE_GAP
    w = max(w + 2 * PAD, n.w or 0)
    h = max(NODE_H if not n.note else LABEL_SIZE + LINE_GAP + NOTE_SIZE + 2 * 14, n.h or 0)
    if n.badge:
        h = max(h, 2 * _badge_r(n) + 2 * 12)
    w, h = _even(w), _even(h)
    return (w, h) if direction == "down" else (h, w)


def _sep(a, b):
    """The room between two neighbours in a rank: runs of edges may lie closer together than nodes."""
    if a is None:
        return 0
    if b.prev is a:
        return b.gap
    return SEP if a.node is not None or b.node is not None else PORT_SEP


def _packed(members):
    return sum(it.cu for it in members) + sum(_sep(a, b) for a, b in zip(members, members[1:], strict=False))


def _check(nodes, edges, direction, lanes):
    if direction not in DIRECTIONS:
        raise ValueError(f"direction: unknown direction {direction!r}; allowed: {', '.join(DIRECTIONS)}")
    if not nodes:
        raise ValueError("a graph needs one node or more: no nodes")
    seen = {}
    for n in nodes:
        if n.id in seen:
            raise ValueError(f"node {n.id!r} is named twice")
        if n.badge is not None and not 1 <= len(n.badge) <= 3:
            raise ValueError(f"node {n.id!r}: a badge holds 1 to 3 characters, not {n.badge!r}")
        seen[n.id] = n
    after, before = {}, {}
    for i, e in enumerate(edges):
        for end in (e.src, e.dst):
            if end not in seen:
                raise ValueError(f"edge {i}: unknown node {end!r}")
        if e.src == e.dst:
            raise ValueError(f"edge {i}: links node {e.src!r} to itself")
        if e.style not in STYLES:
            raise ValueError(f"edge {i}: unknown style {e.style!r}; allowed: {', '.join(STYLES)}")
        if not e.beside:
            continue
        if e.side or e.loop:
            raise ValueError(f"edge {i}: a beside edge cannot also be side or loop")
        if e.src in after:
            raise ValueError(f"edge {i}: node {e.src!r} already has a node beside it")
        if e.dst in before:
            raise ValueError(f"edge {i}: node {e.dst!r} already sits beside another node")
        after[e.src], before[e.dst] = e.dst, e.src
    for start in after:
        x, chain = start, {start}
        while x in after:
            x = after[x]
            if x in chain:
                raise ValueError(f"beside edges run in a circle through node {start!r}")
            chain.add(x)
    named = [n.lane for n in nodes if n.lane is not None]
    if lanes is not None and len(set(lanes)) != len(lanes):
        raise ValueError("lanes: a lane is named twice")
    if not lanes and not named:
        return [], after
    if not lanes:
        lanes = list(dict.fromkeys(named))
    for n in nodes:
        if n.lane is None:
            raise ValueError(f"node {n.id!r} has no lane; every node needs one when the graph has lanes")
        if n.lane not in lanes:
            raise ValueError(f"node {n.id!r}: unknown lane {n.lane!r}; allowed: {', '.join(lanes)}")
    for i, e in enumerate(edges):
        if e.beside and seen[e.src].lane != seen[e.dst].lane:
            raise ValueError(f"edge {i}: beside nodes must share a lane")
    return list(lanes), after


# ---------- ranks ----------


def _back_edges(ids, links):
    """The links (k, src, dst) that close a cycle, found by a depth-first search in the order of `ids`."""
    out = {i: [] for i in ids}
    for k, a, b in links:
        out[a].append((k, b))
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
            k, w = out[v][i]
            if state[w] == 1:
                back.add(k)
            elif state[w] == 0:
                state[w] = 1
                stack.append((w, 0))
    return back


def _ranks(ids, links):
    """The longest-path rank of each id over the links (k, src, dst)."""
    ins = dict.fromkeys(ids, 0)
    outs = {i: [] for i in ids}
    for _, a, b in links:
        ins[b] += 1
        outs[a].append(b)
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


def _arrange(layer, bary):
    """The layer sorted by lane, then nodes with channel edges last, then barycentre; a beside chain stays together."""
    units, order = {}, []
    for it in layer:
        key = it.group if it.group is not None else id(it)
        if key not in units:
            units[key] = []
            order.append(key)
        units[key].append(it)

    def unit_key(pair):
        i, key = pair
        members = units[key]
        return (members[0].lane, any(m.last for m in members), sum(bary[id(m)] for m in members) / len(members), i)

    out = []
    for _, key in sorted(enumerate(order), key=unit_key):
        out += sorted(units[key], key=lambda m: m.chain)
    return out


def _order(layers, ups, downs):
    """Barycentre sweeps, keeping the order with the fewest crossings."""
    layers = [_arrange(layer, {id(it): i for i, it in enumerate(layer)}) for layer in layers]
    best, best_count = [list(layer) for layer in layers], _crossings(layers, ups)
    for sweep in range(12):
        down = sweep % 2 == 0
        ranks = range(1, len(layers)) if down else range(len(layers) - 2, -1, -1)
        for r in ranks:
            near = layers[r - 1] if down else layers[r + 1]
            index = {id(it): i for i, it in enumerate(near)}
            links = ups if down else downs
            bary = {}
            for i, it in enumerate(layers[r]):
                ns = [index[id(n)] for n in links[id(it)]]
                bary[id(it)] = sum(ns) / len(ns) if ns else i
            layers[r] = _arrange(layers[r], bary)
        count = _crossings(layers, ups)
        if count < best_count:
            best, best_count = [list(layer) for layer in layers], count
    return best


# ---------- tracks ----------


def _tracks(nets, forced=()):
    """Track indexes for the nets of one gap: each net is (tops, bottoms), pins in u. A pin of one net inside another's
    span decides which runs above, so that its vertical does not cross the other's horizontal; a vertical that comes
    down within PORT_SEP of where another goes on down must run above it, or the two overlap; nets whose spans meet
    never share a track. `forced` holds pairs (i, j): i runs above j, whatever their pins say."""
    spans = [(min(t + b), max(t + b)) for t, b in nets]
    above = {i: set() for i in range(len(nets))}  # i -> nets that must run above i
    hard = {i: set() for i in range(len(nets))}  # the part of `above` that keeps two verticals apart
    paired = {frozenset(p) for p in forced}
    for i, (lo, hi) in enumerate(spans):
        for j, (tops, bottoms) in enumerate(nets):
            if i == j or frozenset((i, j)) in paired:
                continue
            if any(lo - 0.5 <= x <= hi + 0.5 for x in tops):
                above[i].add(j)
            if any(lo - 0.5 <= x <= hi + 0.5 for x in bottoms):
                above[j].add(i)
            if any(abs(a - b) < PORT_SEP for a in nets[i][0] for b in bottoms):
                above[j].add(i)
                hard[j].add(i)
    for i, j in forced:
        above[j].add(i)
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
    lane_names, after = _check(nodes, edges, direction, lanes)
    lane_of = {n.id: (lane_names.index(n.lane) if lane_names else 0) for n in nodes}
    ids = [n.id for n in nodes]
    specs = {n.id: n for n in nodes}

    # Beside chains share a rank: rank the chains, then give each node its chain's.
    before = {b: a for a, b in after.items()}
    group, chain_at = {}, {}
    for i in ids:
        if i in before:
            continue
        x, k = i, 0
        while x is not None:
            group[x], chain_at[x] = i, k
            x, k = after.get(x), k + 1
    heads = list(dict.fromkeys(group[i] for i in ids))
    same = {k for k, e in enumerate(edges) if not e.beside and group[e.src] == group[e.dst]}
    links = [(k, group[e.src], group[e.dst]) for k, e in enumerate(edges) if not (e.beside or e.loop or k in same)]
    back = _back_edges(heads, links)
    head_rank = _ranks(heads, [x for x in links if x[0] not in back])
    base = {i: head_rank[group[i]] for i in ids}

    kind = {}
    for k, e in enumerate(edges):
        if e.beside:
            kind[k] = "beside"
        elif base[e.dst] <= base[e.src]:
            kind[k] = "loop"
        else:
            kind[k] = "side" if e.side else "forward"
    turned = sorted(k for k in back | same if kind[k] == "loop" and not edges[k].loop)

    # A label rank after each node rank whose plain edges carry a label.
    labelled = {base[e.src] for k, e in enumerate(edges) if kind[k] == "forward" and e.label}
    index, r = {}, 0
    for b in range(max(base.values()) + 1):
        index[b] = r
        r += 2 if b in labelled else 1
    count = r
    rank = {i: index[base[i]] for i in ids}
    channels = [k for k in range(len(edges)) if kind[k] in ("side", "loop")]

    # Items: the nodes, and for each plain edge a dummy in each rank it crosses.
    items = {i: _Item(rank[i], lane_of[i], *_node_dims(specs[i], direction), node=i) for i in ids}
    for i in ids:
        it = items[i]
        it.group, it.chain = group[i], chain_at[i]
        if i in before:
            it.prev = items[before[i]]
    for k in channels:
        items[edges[k].src].last = items[edges[k].dst].last = True
    for k, e in enumerate(edges):
        if kind[k] == "beside":
            gap = sc.MIN_LAST_RUN + (LABEL_OFF + _text_dims(e.label, EDGE_SIZE, 400, direction)[0] if e.label else 0)
            items[e.dst].gap = _even(max(SEP, gap))
    layers = [[] for _ in range(count)]
    for i in ids:
        layers[rank[i]].append(items[i])
    chains = {}
    for k, e in enumerate(edges):
        if kind[k] != "forward":
            continue
        chain = [items[e.src]]
        for r in range(rank[e.src] + 1, rank[e.dst]):
            if r == rank[e.src] + 1 and e.label:
                dims = _text_dims(e.label, EDGE_SIZE, 400, direction)
                d = _Item(r, lane_of[e.dst], LABEL_OFF + dims[0], dims[1], label=dims)
            else:
                d = _Item(r, lane_of[e.dst], 0, 0)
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

    # Channels, the shorter nearer the nodes; each end goes through the far side when its node ends its rank.
    channels.sort(key=lambda k: (abs(base[edges[k].dst] - base[edges[k].src]), base[edges[k].src], k))
    channel_of = {k: c for c, k in enumerate(channels)}
    last = {id(layer[-1]) for layer in layers if layer and layer[-1].node is not None}
    side_out = {k for k in channels if id(items[edges[k].src]) in last}
    side_in = {k for k in channels if id(items[edges[k].dst]) in last}

    # Ports: plain edges in the order of the item at their other end, then channel ends.
    for k, chain in chains.items():
        for a, b in zip(chain, chain[1:], strict=False):
            a.bottom.append(((0, pos[id(b)], k), ("f", k, b.rank)))
            b.top.append(((0, pos[id(a)], k), ("f", k, b.rank)))
    for k in channels:
        c, up = channel_of[k], kind[k] == "loop"
        src, dst = items[edges[k].src], items[edges[k].dst]
        # Through a gap, a channel going down takes the ports nearest the nodes' start, one going up the furthest.
        # Through the far side, the runs whose channel lies above come first, the inner channel nearer the start.
        if k in side_out:
            src.far.append(((0, c, k) if up else (1, -c, k), ("x", k)))
        else:
            src.bottom.append(((2, -c, k) if up else (1, c, k), ("x", k)))
        if k in side_in:
            dst.far.append(((1, -c, k) if up else (0, c, k), ("n", k)))
        else:
            dst.top.append(((2, -c, k) if up else (1, c, k), ("n", k)))
    for layer in layers:
        for it in layer:
            it.top = [key for _, key in sorted(it.top)]
            it.bottom = [key for _, key in sorted(it.bottom)]
            it.far = [key for _, key in sorted(it.far)]
            if it.node is not None:
                most = max(len(it.top), len(it.bottom))
                it.cu = max(it.cu, _even((most - 1) * PORT_SEP + 2 * PORT_INSET))
                it.cv = max(it.cv, _even((len(it.far) - 1) * PORT_SEP + 2 * PORT_INSET))

    def offsets(it, side, size):
        if it.node is None:
            return {key: 0 for key in side}
        k = len(side)
        return {key: size / 2 + (i - (k - 1) / 2) * PORT_SEP for i, key in enumerate(side)}

    top_off = {id(it): offsets(it, it.top, it.cu) for layer in layers for it in layer}
    bottom_off = {id(it): offsets(it, it.bottom, it.cu) for layer in layers for it in layer}
    far_off = {id(it): offsets(it, it.far, it.cv) for layer in layers for it in layer}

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
                widths[(r, li)] = _packed([it for it in layer if it.lane == li])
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
                    if it.prev is prev:
                        u = prev.left + prev.cu + it.gap  # beside: exactly its gap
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
        """The plain runs through gap g that turn: (top pin, bottom pin, upper item, lower item, port key)."""
        out = []
        for it in layers[g]:
            for key in it.bottom:
                if key[0] == "f":
                    nxt = next(b for b in downs[id(it)] if key in top_off[id(b)])
                    s, t = port(it, "bottom", key), port(nxt, "top", key)
                    if s != t:
                        out.append((s, t, it, nxt, key))
        return out

    def gap_of(k, end):
        """The gap a channel end runs through, or None when it goes through the far side."""
        e = edges[k]
        if end == "x":
            return None if k in side_out else rank[e.src]
        return None if k in side_in else rank[e.dst] - 1

    def overlap_cycle(g):
        """The lower item of one link in a cycle of runs in gap g that must each run above the next, or None: a run
        whose vertical comes down within PORT_SEP of where another's goes on down must run above it, or they overlap."""
        nets = [([(s, it)], [(t, nxt)]) for s, t, it, nxt, _ in forward_nets(g)]
        for k in channels:
            src, dst = items[edges[k].src], items[edges[k].dst]
            if gap_of(k, "x") == g:
                nets.append(([(port(src, "bottom", ("x", k)), src)], []))
            if gap_of(k, "n") == g:
                nets.append(([], [(port(dst, "top", ("n", k)), dst)]))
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

    # Channels and their labels, beyond the nodes.
    channel_u, channel_label = {}, {}
    u = extent + LOOP_GAP
    for k in channels:
        channel_u[k] = u
        u += LOOP_SEP
        if edges[k].label:
            dims = _text_dims(edges[k].label, EDGE_SIZE, 400, direction)
            channel_label[k] = dims
            u += LABEL_OFF + dims[0]
    cross = u - LOOP_SEP if channels else extent

    # Sizes along the direction: each rank holds room before its nodes (pre), the nodes (area) and room after them
    # (post); a channel's label goes in room its channel passes and no run crosses.
    area = [max((it.cv for it in layer), default=0) for layer in layers]
    for k, e in enumerate(edges):
        if kind[k] == "beside" and e.label:
            cv = _text_dims(e.label, EDGE_SIZE, 400, direction)[1]
            area[rank[e.src]] = max(area[rank[e.src]], 2 * (LABEL_OFF + cv))
    pre, post = [0] * count, [0] * count
    gap_room = {}  # (gap, net key, "before" | "after") -> room
    for k, (_, cv) in channel_label.items():
        room = cv + 2 * REGION_PAD
        up = kind[k] == "loop"
        r = rank[edges[k].src]
        if k in side_out:
            (pre if up else post)[r] = max((pre if up else post)[r], room)
        else:
            gap_room[(r, ("x", k), "before" if up else "after")] = room

    gaps = {}  # gap g lies after rank g; gap -1 before rank 0
    for g in range(-1, count):
        nets, keys, forced = [], [], []
        if 0 <= g < count - 1:
            for s, t, _, _, key in forward_nets(g):
                nets.append(([s], [t]))
                keys.append(key)
        for k in channels:
            src, dst, c = items[edges[k].src], items[edges[k].dst], channel_u[k]
            up = kind[k] == "loop"
            if gap_of(k, "x") == g:  # the channel goes up from its track (a loop) or on down
                p = port(src, "bottom", ("x", k))
                nets.append(([p, c], []) if up else ([p], [c]))
                keys.append(("x", k))
            if gap_of(k, "n") == g:  # the channel comes down to its track, or up (a loop)
                q = port(dst, "top", ("n", k))
                nets.append(([], [q, c]) if up else ([c], [q]))
                keys.append(("n", k))
                if ("x", k) in keys:
                    forced.append((keys.index(("x", k)), len(keys) - 1))
        if not nets and not 0 <= g < count - 1:
            continue
        tracks = dict(zip(keys, _tracks(nets, forced), strict=True)) if nets else {}
        n = max(tracks.values(), default=-1) + 1
        room_before = [0] * max(n, 1)
        room_after = [0] * max(n, 1)
        for (gg, key, where), room in gap_room.items():
            if gg == g:
                (room_before if where == "before" else room_after)[tracks[key]] = max(
                    (room_before if where == "before" else room_after)[tracks[key]], room
                )
        at, v = {}, GAP_TOP
        for t in range(n):
            v += room_before[t]
            at[t] = v
            v += room_after[t] + TRACK_SEP
        size = (v - TRACK_SEP if n else GAP_TOP) + GAP_BOTTOM
        gaps[g] = {"tracks": tracks, "at": at, "after": room_after, "size": size}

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
        v += pre[r] + area[r] + post[r]
        if r in gaps:
            gap_v[r] = v
            v += gaps[r]["size"]
    length = v

    def middle(r):
        return band_v[r] + pre[r] + area[r] / 2

    def item_top(it):
        return middle(it.rank) - it.cv / 2 if it.node else band_v[it.rank]

    def item_bottom(it):
        return item_top(it) + it.cv if it.node else band_v[it.rank] + pre[it.rank] + area[it.rank] + post[it.rank]

    def track_v(g, key):
        return gap_v[g] + gaps[g]["at"][gaps[g]["tracks"][key]]

    def far_v(it, key):
        return item_top(it) + far_off[id(it)][key]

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
        src, dst = items[e.src], items[e.dst]
        if kind[k] == "forward":
            chain = chains[k]
            first = chain[0]
            key0 = ("f", k, chain[1].rank)
            pts = [(port(first, "bottom", key0), item_bottom(first))]
            for a, b in zip(chain, chain[1:], strict=False):
                key = ("f", k, b.rank)
                s, t = port(a, "bottom", key), port(b, "top", key)
                if key in gaps[a.rank]["tracks"]:
                    y = track_v(a.rank, key)
                    pts += [(s, y), (t, y)]
                pts.append((t, item_top(b)))
                if b.label:
                    cu, cv = b.label
                    mid = band_v[b.rank] + (pre[b.rank] + area[b.rank] + post[b.rank]) / 2
                    label_box = box(b.left + LABEL_OFF, mid - cv / 2, cu, cv)
        elif kind[k] == "beside":
            mid = middle(src.rank)
            start = src.left + src.cu
            pts = [(start, mid), (dst.left, mid)]
            if e.label:
                cu, cv = _text_dims(e.label, EDGE_SIZE, 400, direction)
                label_box = box(start + LABEL_OFF, mid - LABEL_OFF - cv, cu, cv)
        else:
            c, up = channel_u[k], kind[k] == "loop"
            if k in side_out:
                y = far_v(src, ("x", k))
                pts = [(src.left + src.cu, y), (c, y)]
            else:
                p, y = port(src, "bottom", ("x", k)), track_v(rank[e.src], ("x", k))
                pts = [(p, item_bottom(src)), (p, y), (c, y)]
            if k in side_in:
                y = far_v(dst, ("n", k))
                pts += [(c, y), (dst.left + dst.cu, y)]
            else:
                q, y = port(dst, "top", ("n", k)), track_v(rank[e.dst] - 1, ("n", k))
                pts += [(c, y), (q, y), (q, item_top(dst))]
            if k in channel_label:
                cu, cv = channel_label[k]
                r = rank[e.src]
                if k in side_out:
                    lo = band_v[r] if up else band_v[r] + pre[r] + area[r]
                    room = pre[r] if up else post[r]
                else:
                    g = gaps[r]
                    t = g["tracks"][("x", k)]
                    if up:
                        hi = gap_v[r] + g["at"][t]
                        lo = gap_v[r] + (g["at"][t - 1] if t > 0 else 0)
                    else:
                        lo = gap_v[r] + g["at"][t]
                        hi = lo + g["after"][t] + TRACK_SEP
                    room = hi - lo
                label_box = box(c + LABEL_OFF, lo + (room - cv) / 2, cu, cv)
        points = [pt(*p) for p in simplify(pts)]
        routes.append(
            Route(
                points,
                e.label or None,
                label_box if e.label else None,
                kind[k],
                e.point,
                e.style,
                e.arrow,
                e.src,
                e.dst,
            )
        )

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
        turned=turned,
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
        s.add(sc.Path(corners, stroke="rule", width=1, fill="surface" if i % 2 else "background", role="lane"))
        x, y, anchor = lane.title
        s.add(sc.Text(x + dx, y + dy, lane.name, LANE_SIZE, 700, fill="heading", anchor=anchor))

    for r in lay.routes:
        pts = [(x + dx, y + dy) for x, y in r.points]
        named = lay.specs
        if r.src in named and r.dst in named:
            middle = f" {r.label} " if r.label else " to "
            value = {"data-value": f"{named[r.src].label}{middle}{named[r.dst].label}"}
        else:
            value = {}
        s.add(sc.Path(pts, stroke="highlight" if r.point else r.style, width=3 if r.point else 1.5, arrow=r.arrow,
                      role="loop" if r.loop else None, attrs=value))  # fmt: skip
        if r.label_box is not None:
            b = r.label_box
            s.add(sc.Text(b.x + dx, b.y + dy + sc.ASCENT * EDGE_SIZE, r.label, EDGE_SIZE, fill="muted"))

    for nid, b in lay.nodes.items():
        n = lay.specs[nid]
        x, y = b.x + dx, b.y + dy
        s.add(sc.Rect(x, y, b.w, b.h, fill="background", stroke="highlight" if n.point else "border",
                      width=2 if n.point else 1, attrs={"data-value": n.label}))  # fmt: skip
        cx, cy = x + b.w / 2, y + b.h / 2
        anchor = "middle"
        if n.badge:
            r = _badge_r(n)
            s.add(sc.Circle(x + PAD + r, cy, r, fill="ink"))
            s.add(sc.Text(x + PAD + r, cy + (sc.ASCENT - 0.5) * BADGE_SIZE, n.badge, BADGE_SIZE, 700, fill="on-primary",
                          anchor="middle"))  # fmt: skip
            cx, anchor = x + PAD + 2 * r + BADGE_GAP, "start"
        if n.note:
            top = cy - (LABEL_SIZE + LINE_GAP + NOTE_SIZE) / 2
            s.add(sc.Text(cx, top + sc.ASCENT * LABEL_SIZE, n.label, LABEL_SIZE, 700, fill="heading", anchor=anchor))
            note_top = top + LABEL_SIZE + LINE_GAP
            s.add(sc.Text(cx, note_top + sc.ASCENT * NOTE_SIZE, n.note, NOTE_SIZE, anchor=anchor))
        else:
            s.add(sc.Text(cx, cy + (sc.ASCENT - 0.5) * LABEL_SIZE, n.label, LABEL_SIZE, 700, fill="heading",
                          anchor=anchor))  # fmt: skip
    return s
