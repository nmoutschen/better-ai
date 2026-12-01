"""Tests for show-better's layered graph layout (`graph.py`), used by the graph kinds.

Each drawing rule is checked on the scene the layout draws: `scene.problems` (no text near text, no line through a
box or a text it does not start or end at, everything inside the frame, every link forward, a last run of at least
twice the arrowhead), and the rules `problems` does not hold: square connectors, each link in its own gap (no two
links share a stretch of line), room between nodes, nothing touching an arrowhead, each edge label beside its own run,
each node inside its lane. The graphs are the accepted mocks (node-link, flow, concept, lanes, structure, decision,
tree) and 300 random graphs up to the limits (30 nodes, 40 edges, 40-character labels): 30 seeds of 10 graphs each; a
pull request runs at least one graph per seed (tests/sweep.py), BETTER_AI_SWEEP=full runs all 300.
"""

import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import sweep  # noqa: E402

from better_ai.show import graph as gr  # noqa: E402
from better_ai.show import scene as sc  # noqa: E402

SEED = 20261128
ROOM = 24  # nodes keep at least this far apart
ARROW_CLEAR = 3  # other lines keep this far from an arrowhead


def segments(points):
    return list(zip(points, points[1:], strict=False))


def seg_box(p, q):
    return sc.Box(min(p[0], q[0]), min(p[1], q[1]), abs(q[0] - p[0]), abs(q[1] - p[1]))


def apart(a, b):
    """The gap between two boxes: the larger of the x and y gaps (negative when they overlap)."""
    return max(a.x - (b.x + b.w), b.x - (a.x + a.w), a.y - (b.y + b.h), b.y - (a.y + a.h))


def grow(b, d):
    return sc.Box(b.x - d, b.y - d, b.w + 2 * d, b.h + 2 * d)


def meets(p, q, box):
    return sc._clip(p, q, box)


def head_box(points):
    """The arrowhead's area: the last ARROW units of the path, half an arrowhead to each side."""
    (x1, y1), (x2, y2) = points[-2], points[-1]
    a, h = sc.ARROW, sc.ARROW / 2
    if abs(x2 - x1) < 1e-6:  # vertical
        y0 = y2 - a if y2 > y1 else y2
        return sc.Box(x2 - h, y0, 2 * h, a)
    x0 = x2 - a if x2 > x1 else x2
    return sc.Box(x0, y2 - h, a, 2 * h)


def distance_to_path(box, points):
    return min(apart(box, seg_box(p, q)) for p, q in segments(points))


def crossings(routes):
    """How many times two routes cross."""
    total = 0
    for i, a in enumerate(routes):
        for b in routes[i + 1 :]:
            for p, q in segments(a.points):
                for s, t in segments(b.points):
                    if abs(p[0] - q[0]) < 1e-6 and abs(s[1] - t[1]) < 1e-6:
                        v, h = (p, q), (s, t)
                    elif abs(p[1] - q[1]) < 1e-6 and abs(s[0] - t[0]) < 1e-6:
                        v, h = (s, t), (p, q)
                    else:
                        continue
                    x, y = v[0][0], h[0][1]
                    if (min(h[0][0], h[1][0]) < x < max(h[0][0], h[1][0])
                            and min(v[0][1], v[1][1]) < y < max(v[0][1], v[1][1])):  # fmt: skip
                        total += 1
    return total


def rule_problems(lay, nodes, edges):
    """The drawing rules `scene.problems` does not check, each a sentence."""
    out = []
    routes = lay.routes
    # Square connectors only.
    for i, r in enumerate(routes):
        for p, q in segments(r.points):
            if abs(p[0] - q[0]) > 1e-6 and abs(p[1] - q[1]) > 1e-6:
                out.append(f"edge {i} has a slanted segment {p}-{q}")
    # Each link in its own gap: no two links share a stretch of line.
    for i, a in enumerate(routes):
        for j in range(i + 1, len(routes)):
            b = routes[j]
            for p, q in segments(a.points):
                for s, t in segments(b.points):
                    if abs(p[0] - q[0]) < 1e-6 and abs(s[0] - t[0]) < 1e-6 and abs(p[0] - s[0]) < 2:
                        lo = max(min(p[1], q[1]), min(s[1], t[1]))
                        hi = min(max(p[1], q[1]), max(s[1], t[1]))
                        if hi - lo > 0.5:
                            out.append(f"edges {i} and {j} share a vertical stretch at x={p[0]}")
                    if abs(p[1] - q[1]) < 1e-6 and abs(s[1] - t[1]) < 1e-6 and abs(p[1] - s[1]) < 2:
                        lo = max(min(p[0], q[0]), min(s[0], t[0]))
                        hi = min(max(p[0], q[0]), max(s[0], t[0]))
                        if hi - lo > 0.5:
                            out.append(f"edges {i} and {j} share a horizontal stretch at y={p[1]}")
    # Nothing touches an arrowhead: no other link, no label.
    for i, r in enumerate(routes):
        if not r.arrow:
            continue
        hb = grow(head_box(r.points), ARROW_CLEAR)
        for j, other in enumerate(routes):
            if j != i and any(meets(p, q, hb) for p, q in segments(other.points)):
                out.append(f"edge {j} touches the arrowhead of edge {i}")
        for k, o in enumerate(routes):
            if o.label_box is not None and apart(hb, o.label_box) < 0:
                out.append(f"the label of edge {k} touches the arrowhead of edge {i}")
    # Room between nodes.
    ids = list(lay.nodes)
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            if apart(lay.nodes[a], lay.nodes[b]) < ROOM - 1e-6:
                out.append(f"nodes {a} and {b} are closer than {ROOM}")
    # Each link runs forward: along the direction between ranks, or across it for an edge beside its source.
    down = lay.direction == "down"
    for i, (e, r) in enumerate(zip(edges, routes, strict=True)):
        s, t = lay.nodes[e.src], lay.nodes[e.dst]
        if r.kind == "beside":
            ahead = t.x >= s.x + s.w if down else t.y >= s.y + s.h
            middle = abs((t.y + t.h / 2) - (s.y + s.h / 2)) if down else abs((t.x + t.w / 2) - (s.x + s.w / 2))
            if not ahead or middle > 1e-6:
                out.append(f"edge {i} does not sit beside {e.src}")
        elif r.kind != "loop" and ((down and t.y < s.y + s.h) or (not down and t.x < s.x + s.w)):
            out.append(f"edge {i} does not run {lay.direction} from {e.src} to {e.dst}")
    # Each route starts at its source and ends at its target.
    for i, (e, r) in enumerate(zip(edges, routes, strict=True)):
        for end, node in ((r.points[0], e.src), (r.points[-1], e.dst)):
            b = lay.nodes[node]
            on_edge = sc._inside(end, b, 0.01) and not sc._inside(end, grow(b, -0.01))
            if not on_edge:
                out.append(f"edge {i} does not end on the border of {node}")
    # Each edge label beside its own run, and only labelled edges have one.
    for i, (e, r) in enumerate(zip(edges, routes, strict=True)):
        if bool(e.label) != (r.label_box is not None):
            out.append(f"edge {i}: label {e.label!r} but label box {r.label_box}")
        elif r.label_box is not None and distance_to_path(r.label_box, r.points) > 16:
            out.append(f"the label of edge {i} is not beside its run")
    # Each node inside its lane.
    lanes = {lane.name: lane.box for lane in lay.lanes}
    for n in nodes:
        if n.lane is not None:
            b, lb = lay.nodes[n.id], lanes[n.lane]
            if not (lb.x <= b.x and lb.y <= b.y and b.x + b.w <= lb.x + lb.w and b.y + b.h <= lb.y + lb.h):
                out.append(f"node {n.id} is outside its lane {n.lane}")
    return out


def all_problems(nodes, edges, **kw):
    lay = gr.layout(nodes, edges, **kw)
    scene = gr.draw(lay)
    return lay, scene, sc.problems(scene) + rule_problems(lay, nodes, edges)


N, E = gr.Node, gr.Edge


def nodelink():
    route = ["You", "Page", "Server", "Log", "Agent"]
    nodes = [N(r.lower(), r) for r in route] + [N("spec", "Spec")]
    edges = [E(a.lower(), b.lower(), point=True) for a, b in zip(route, route[1:], strict=False)]
    edges += [E("agent", "spec", "writes"), E("spec", "server", "reads", loop=True)]
    return nodes, edges, {"direction": "right"}


def flow():
    steps = ["Review the build", "Sort findings by severity", "Fix severe and moderate", "Check the fixes"]
    nodes = [N(f"s{i}", s, badge=str(i + 1)) for i, s in enumerate(steps)]
    nodes.append(N("stop", "Stop when a round finds", note="no severe or moderate finding", point=True))
    edges = [E(f"s{i}", f"s{i + 1}") for i in range(3)]
    edges += [E("s3", "s0", "some remain", loop=True), E("s3", "stop", "none left")]
    return nodes, edges, {"direction": "down"}


def concept():
    nodes = [N("task", "Reader's task"), N("comp", "Component", point=True), N("voc", "Vocabulary"),
             N("src", "Source"), N("canvas", "Canvas")]  # fmt: skip
    edges = [E("task", "comp", "picks"), E("comp", "voc", "draws with"), E("src", "comp", "checks the values of"),
             E("canvas", "comp", "places")]  # fmt: skip
    return nodes, edges, {"direction": "down"}


def lanes():
    actors = ["You", "Agent", "Reviewer"]
    steps = [(0, "Comment"), (1, "Edit"), (1, "Check"), (2, "Walk"), (1, "Reply"), (0, "Close")]
    nodes = [N(f"s{k}", s, lane=actors[a], point=a == 0) for k, (a, s) in enumerate(steps)]
    edges = [E(f"s{k}", f"s{k + 1}") for k in range(len(steps) - 1)]
    return nodes, edges, {"direction": "right", "lanes": actors}


def structure():
    secs = [("Introduction", "4%"), ("Method", "18%"), ("Results", "41%"), ("Discussion", "27%"), ("References", "10%")]
    nodes = [N(n, n, note=f"{p} of the text", point=n == "Results") for n, p in secs]
    edges = [E(a[0], b[0], style="border") for a, b in zip(secs, secs[1:], strict=False)]
    edges += [E("Introduction", "Discussion", "raises the question it answers", side=True),
              E("Method", "Results", "produces", side=True), E("Results", "Discussion", "is read in", side=True)]  # fmt: skip
    return nodes, edges, {"direction": "down"}


def decision():
    qs = [("Exact values needed?", "Table"), ("Change over time?", "Line"), ("Two states per item?", "Slope")]
    nodes = []
    edges = []
    for i, (q, a) in enumerate(qs):
        nodes += [N(f"q{i}", q), N(f"a{i}", a, point=i == 2)]
        edges.append(E(f"q{i}", f"a{i}", "yes", beside=True))
        edges.append(E(f"q{i}", f"q{i + 1}" if i < 2 else "rest", "no"))
    nodes.append(N("rest", "Bars or dots"))
    return nodes, edges, {"direction": "down"}


def tree():
    groups = [("Numbers", ["bars", "line", "slope"]), ("Relations", ["concept map", "tree", "sets"]),
              ("Process and time", ["flow", "lanes", "timeline"]), ("Choosing", ["matrix", "quadrant", "decision"])]  # fmt: skip
    nodes = [N("root", "Library (24)", point=True)]
    edges = []
    for g, leaves in groups:
        nodes.append(N(g, g))
        edges.append(E("root", g, style="border", arrow=False))
        for leaf in leaves:
            nodes.append(N(leaf, leaf))
            edges.append(E(g, leaf, style="border", arrow=False))
    return nodes, edges, {"direction": "down"}


MOCKS = {f.__name__: f for f in (nodelink, flow, concept, lanes, structure, decision, tree)}


WORDS = "the a link reads checks writes some none left draws with picks places value of and is read in raises".split()
LONG = ["Component", "W", "WWWWWWWW", "iii", "MMMM", "WWWW WWWW"]


def random_text(rng, most, full=False):
    """Words up to `most` characters; `full` fills to the limit."""
    out = rng.choice(WORDS + LONG)
    while len(out) < most and (full or rng.random() < 0.7):
        word = rng.choice(WORDS + LONG)
        if len(out) + 1 + len(word) > most:
            out += " " + "W" * (most - len(out) - 1) if full and most - len(out) > 1 else ""
            break
        out += " " + word
    return out[:most]


def random_graph(rng, dense=False):
    """A random graph within the limits: up to 30 nodes, 40 edges and 40-character labels; `dense` reaches them."""
    n = 30 if dense else rng.randint(1, 30)
    lane_names = [f"Lane {k}" for k in range(rng.randint(1, 4))] if rng.random() < 0.3 else None
    nodes = [
        N(f"n{i}", random_text(rng, 40, dense), note=random_text(rng, 40, dense) if rng.random() < 0.15 else None,
          lane=rng.choice(lane_names) if lane_names else None, point=rng.random() < 0.1,
          badge=str(i + 1) if rng.random() < 0.2 else None)
        for i in range(n)
    ]  # fmt: skip
    edges = []
    beside_out, beside_in, after = set(), set(), {}
    if n > 1:
        for _ in range(40 if dense else rng.randint(0, 40)):
            a, b = rng.sample(range(n), 2)
            kw = {}
            pick = rng.random()
            if pick < 0.08 and a not in beside_out and b not in beside_in and nodes[a].lane == nodes[b].lane:
                chain, x = set(), b  # the beside chain from b must not come back to a
                while x is not None and x not in chain:
                    chain.add(x)
                    x = after.get(x)
                if a not in chain:
                    beside_out.add(a)
                    beside_in.add(b)
                    after[a] = b
                    kw["beside"] = True
            elif pick < 0.18:
                kw["side"] = True
            elif pick < 0.26:
                kw["loop"] = True
            if rng.random() < 0.15:
                kw["style"] = "border"
                kw["arrow"] = rng.random() < 0.5
            label = random_text(rng, 40, dense) if rng.random() < 0.4 else None
            edges.append(E(f"n{a}", f"n{b}", label, point=rng.random() < 0.1, **kw))
    return nodes, edges, {"direction": rng.choice(["down", "right"]), "lanes": lane_names}


class Mocks(unittest.TestCase):
    def test_each_mock_draws_with_no_problem(self):
        for name, make in MOCKS.items():
            with self.subTest(name):
                nodes, edges, kw = make()
                _, _, found = all_problems(nodes, edges, **kw)
                self.assertEqual(found, [], name)

    def test_the_scene_carries_the_direction(self):
        for name, make in MOCKS.items():
            nodes, edges, kw = make()
            lay = gr.layout(nodes, edges, **kw)
            self.assertEqual(gr.draw(lay).direction, kw["direction"], name)

    def test_a_chain_runs_straight(self):
        nodes, edges, kw = flow()
        lay = gr.layout(nodes, edges, **kw)
        for r in lay.routes[:3] + lay.routes[4:]:
            self.assertEqual(len(r.points), 2, r.points)  # one straight run
            self.assertEqual(r.points[0][0], r.points[1][0])

    def test_the_flow_loop_runs_from_side_to_side_outside_the_nodes(self):
        nodes, edges, kw = flow()
        lay = gr.layout(nodes, edges, **kw)
        loop = lay.routes[3]
        self.assertEqual(loop.kind, "loop")
        s3, s0 = lay.nodes["s3"], lay.nodes["s0"]
        self.assertEqual(loop.points[0][0], s3.x + s3.w)  # leaves the last step's far side
        self.assertEqual(loop.points[-1][0], s0.x + s0.w)  # enters the first step's far side
        right = max(b.x + b.w for b in lay.nodes.values())
        self.assertGreater(max(p[0] for p in loop.points), right)
        paths = [s for s in gr.draw(lay).shapes if isinstance(s, sc.Path) and s.arrow]
        self.assertEqual([p.role for p in paths].count("loop"), 1)

    def test_decision_answers_sit_beside_their_questions(self):
        nodes, edges, kw = decision()
        lay = gr.layout(nodes, edges, **kw)
        middles = {lay.nodes[f"q{i}"].x + lay.nodes[f"q{i}"].w / 2 for i in range(3)}
        middles.add(lay.nodes["rest"].x + lay.nodes["rest"].w / 2)
        self.assertEqual(len(middles), 1)  # the questions in one column
        for i in range(3):
            q, a = lay.nodes[f"q{i}"], lay.nodes[f"a{i}"]
            yes = lay.routes[2 * i]
            self.assertEqual(yes.kind, "beside")
            self.assertEqual(len(yes.points), 2)
            self.assertEqual(yes.points[0], (q.x + q.w, q.y + q.h / 2))
            self.assertEqual(yes.points[1], (a.x, a.y + a.h / 2))
            label = sc.text_width("yes", gr.EDGE_SIZE)
            self.assertGreaterEqual(a.x - (q.x + q.w), sc.MIN_LAST_RUN + gr.LABEL_OFF + label)
            self.assertLessEqual(yes.label_box.y + yes.label_box.h, yes.points[0][1])  # above the run
            no = lay.routes[2 * i + 1]
            self.assertEqual(no.kind, "forward")
            self.assertGreater(lay.nodes[edges[2 * i + 1].dst].y, q.y + q.h)  # down to the next question

    def test_structure_keeps_its_spine_straight_and_its_relations_aside(self):
        nodes, edges, kw = structure()
        lay = gr.layout(nodes, edges, **kw)
        right = max(b.x + b.w for b in lay.nodes.values())
        for r in lay.routes[:4]:
            self.assertEqual(len(r.points), 2, r.points)  # the reading order: one straight run per pair
            self.assertEqual(r.points[0][0], r.points[1][0])
        for e, r in zip(edges[4:], lay.routes[4:], strict=True):
            self.assertEqual(r.kind, "side")
            s, t = lay.nodes[e.src], lay.nodes[e.dst]
            self.assertEqual(r.points[0][0], s.x + s.w)  # leaves the far side
            self.assertEqual(r.points[-1][0], t.x + t.w)  # enters the far side
            self.assertGreater(max(p[0] for p in r.points), right)  # in its own channel beyond the nodes
        middles = {b.x + b.w / 2 for b in lay.nodes.values()}
        self.assertEqual(len(middles), 1)  # one column

    def test_point_items_are_terracotta(self):
        nodes, edges, kw = nodelink()
        scene = gr.draw(gr.layout(nodes, edges, **kw))
        links = [s for s in scene.shapes if isinstance(s, sc.Path) and s.arrow]
        self.assertEqual(sum(1 for p in links if p.stroke == "highlight"), 4)
        nodes, edges, kw = flow()
        scene = gr.draw(gr.layout(nodes, edges, **kw))
        rects = [s for s in scene.shapes if isinstance(s, sc.Rect)]
        self.assertEqual(sum(1 for r in rects if r.stroke == "highlight"), 1)

    def test_edge_styles(self):
        nodes, edges, kw = tree()
        scene = gr.draw(gr.layout(nodes, edges, **kw))
        links = [s for s in scene.shapes if isinstance(s, sc.Path) and s.role != "lane"]
        self.assertEqual({(p.stroke, p.arrow) for p in links}, {("border", False)})
        nodes, edges, kw = structure()
        scene = gr.draw(gr.layout(nodes, edges, **kw))
        links = [s for s in scene.shapes if isinstance(s, sc.Path)]
        self.assertEqual(sorted((p.stroke, p.arrow) for p in links), [("border", True)] * 4 + [("ink", True)] * 3)

    def test_badges_are_numbers_in_circles_before_the_label(self):
        nodes, edges, kw = flow()
        lay = gr.layout(nodes, edges, **kw)
        scene = gr.draw(lay)
        circles = [s for s in scene.shapes if isinstance(s, sc.Circle)]
        self.assertEqual(len(circles), 4)
        texts = {s.text: s for s in scene.shapes if isinstance(s, sc.Text)}
        for i, n in enumerate(nodes[:4]):
            b, c = lay.nodes[n.id], circles[i]
            self.assertTrue(b.x < c.cx - c.r and c.cx + c.r < b.x + b.w)
            badge, label = texts[str(i + 1)], texts[n.label]
            self.assertEqual((badge.x, badge.fill, badge.anchor), (c.cx, "on-primary", "middle"))
            self.assertGreater(sc.shape_box(label).x, c.cx + c.r)  # the label after the badge
            self.assertGreaterEqual(b.w, 2 * c.r + sc.text_width(n.label, gr.LABEL_SIZE, 700) + 2 * gr.PAD)

    def test_every_label_is_drawn(self):
        for name, make in MOCKS.items():
            nodes, edges, kw = make()
            scene = gr.draw(gr.layout(nodes, edges, **kw))
            texts = {s.text for s in scene.shapes if isinstance(s, sc.Text)}
            wanted = {n.label for n in nodes} | {n.note for n in nodes if n.note} | {e.label for e in edges if e.label}
            wanted |= set(kw.get("lanes") or [])
            self.assertEqual(wanted - texts, set(), name)

    def test_nodes_fit_their_labels(self):
        nodes, edges, kw = structure()
        lay = gr.layout(nodes, edges, **kw)
        for n in nodes:
            b = lay.nodes[n.id]
            self.assertGreaterEqual(b.w, sc.text_width(n.label, gr.LABEL_SIZE, 700) + 2 * gr.PAD)

    def test_label_ranks_only_in_gaps_that_hold_a_label(self):
        nodes = [N(c, c.upper()) for c in "abcd"]
        plain = [E("a", "b"), E("b", "c"), E("c", "d")]
        labelled = [E("a", "b", "a long label here"), E("b", "c"), E("c", "d")]
        p, q = gr.layout(nodes, plain), gr.layout(nodes, labelled)

        def gap(lay, x, y):
            return lay.nodes[y].y - (lay.nodes[x].y + lay.nodes[x].h)

        self.assertGreater(gap(q, "a", "b"), gap(p, "a", "b"))
        self.assertEqual(gap(q, "b", "c"), gap(p, "b", "c"))
        self.assertEqual(gap(q, "c", "d"), gap(p, "c", "d"))

    def test_lanes_are_rows_when_the_direction_is_right(self):
        nodes, edges, kw = lanes()
        lay = gr.layout(nodes, edges, **kw)
        boxes = [lane.box for lane in lay.lanes]
        self.assertEqual([lane.name for lane in lay.lanes], kw["lanes"])
        for a, b in zip(boxes, boxes[1:], strict=False):
            self.assertAlmostEqual(a.y + a.h, b.y)  # stacked down
            self.assertEqual(a.x, b.x)

    def test_lanes_are_columns_when_the_direction_is_down(self):
        nodes, edges, kw = lanes()
        lay = gr.layout(nodes, edges, direction="down", lanes=kw["lanes"])
        boxes = [lane.box for lane in lay.lanes]
        for a, b in zip(boxes, boxes[1:], strict=False):
            self.assertAlmostEqual(a.x + a.w, b.x)  # side by side
        self.assertEqual(rule_problems(lay, nodes, edges) + sc.problems(gr.draw(lay)), [])

    def test_the_drawing_fits_a_larger_frame_centred(self):
        nodes, edges, kw = concept()
        lay = gr.layout(nodes, edges, **kw)
        scene = gr.draw(lay, sc.Box(0, 0, lay.w + 200, lay.h + 100))
        self.assertEqual(scene.frame, sc.Box(0, 0, lay.w + 200, lay.h + 100))
        rects = [sc.shape_box(s) for s in scene.shapes if isinstance(s, sc.Rect)]
        self.assertGreater(min(r.x for r in rects), 100 - 1)
        self.assertEqual(sc.problems(scene), [])

    def test_a_smaller_frame_keeps_the_layout_size(self):
        nodes, edges, kw = concept()
        lay = gr.layout(nodes, edges, **kw)
        self.assertEqual(gr.draw(lay, sc.Box(0, 0, 10, 10)).frame, sc.Box(0, 0, lay.w, lay.h))

    def test_the_layout_is_the_same_on_every_run(self):
        nodes, edges, kw = structure()
        a, b = gr.layout(nodes, edges, **kw), gr.layout(nodes, edges, **kw)
        self.assertEqual(sc.to_svg(gr.draw(a), "x"), sc.to_svg(gr.draw(b), "x"))


class Ordering(unittest.TestCase):
    def test_ranks_are_ordered_to_remove_crossings(self):
        # In the given order a-d and b-c cross; the layout swaps c and d.
        nodes = [N("a", "A"), N("b", "B"), N("c", "C"), N("d", "D"), N("e", "E"), N("f", "F")]
        edges = [E("a", "d"), E("b", "c"), E("c", "f"), E("d", "e")]
        lay, _, found = all_problems(nodes, edges)
        self.assertEqual(found, [])
        self.assertEqual(crossings(lay.routes), 0)
        self.assertLess(lay.nodes["d"].x, lay.nodes["c"].x)

    def test_runs_that_swap_places_are_moved_apart(self):
        # Two runs swap places through the gap between ranks 0 and 1 with their pins one unit apart: whatever the
        # order of their tracks, their verticals would overlap until the layout moves part of the lower rank over.
        nodes, edges, kw = OVERLAP_CASE()
        _, _, found = all_problems(nodes, edges, **kw)
        self.assertEqual(found, [])


def OVERLAP_CASE():  # noqa: N802 - a fixed graph, found by a search with the overlap pass removed
    nodes = [N("n0", "Component"), N("n1", "some iii WWWWWWWW with draws left", note="places left"),
             N("n2", "Component"), N("n3", "a WWWW WWWW")]  # fmt: skip
    edges = [
        E("n1", "n3"), E("n1", "n2"), E("n0", "n2", "read read value checks"),
        E("n0", "n1", "a places with in is", point=True), E("n3", "n2", "reads none none value is a the is with"),
        E("n1", "n2", style="border"), E("n3", "n1"), E("n1", "n3", side=True), E("n3", "n0", beside=True),
        E("n2", "n1", "checks value with of draws W", point=True), E("n0", "n3"), E("n3", "n1"),
        E("n3", "n2", "checks"),
    ]  # fmt: skip
    return nodes, edges, {"direction": "right"}


class Cycles(unittest.TestCase):
    def test_a_cycle_not_marked_loop_is_drawn_as_a_loop_and_reported(self):
        nodes = [N("a", "A"), N("b", "B"), N("c", "C")]
        edges = [E("a", "b"), E("b", "c"), E("c", "a", "again")]
        lay, _, found = all_problems(nodes, edges)
        self.assertEqual(found, [])
        self.assertEqual(lay.turned, [2])
        self.assertEqual(lay.routes[2].kind, "loop")
        self.assertEqual(lay.routes[0].kind, "forward")

    def test_two_way_links_draw_with_no_problem(self):
        nodes = [N("a", "A"), N("b", "B")]
        edges = [E("a", "b", "asks"), E("b", "a", "answers")]
        lay, _, found = all_problems(nodes, edges, direction="right")
        self.assertEqual(found, [])
        self.assertEqual(lay.turned, [1])

    def test_an_edge_between_nodes_beside_each_other_is_turned(self):
        nodes = [N("a", "A"), N("b", "B"), N("c", "C")]
        edges = [E("a", "b", beside=True), E("b", "c", beside=True), E("a", "c", "skips")]
        lay, _, found = all_problems(nodes, edges)
        self.assertEqual(found, [])
        self.assertEqual(lay.turned, [2])
        self.assertEqual(lay.routes[2].kind, "loop")


class Refusals(unittest.TestCase):
    def test_bad_graphs_are_refused(self):
        cases = {
            "unknown node": ([N("a", "A")], [E("a", "z")]),
            "itself": ([N("a", "A")], [E("a", "a")]),
            "twice": ([N("a", "A"), N("a", "B")], []),
            "no nodes": ([], []),
            "beside": ([N("a", "A"), N("b", "B"), N("c", "C")], [E("a", "b", beside=True), E("a", "c", beside=True)]),
            "beside ": ([N("a", "A"), N("b", "B"), N("c", "C")], [E("a", "c", beside=True), E("b", "c", beside=True)]),
            "beside  ": ([N("a", "A"), N("b", "B")], [E("a", "b", beside=True), E("b", "a", beside=True)]),
            "beside   ": ([N("a", "A"), N("b", "B")], [E("a", "b", beside=True, side=True)]),
            "beside    ": ([N("a", "A"), N("b", "B")], [E("a", "b", beside=True, loop=True)]),
            "style": ([N("a", "A"), N("b", "B")], [E("a", "b", style="red")]),
            "badge": ([N("a", "A", badge="1234")], []),
        }
        for words, (nodes, edges) in cases.items():
            with self.subTest(words), self.assertRaisesRegex(ValueError, words.strip()):
                gr.layout(nodes, edges)

    def test_bad_direction_and_lane_are_refused(self):
        with self.assertRaisesRegex(ValueError, "direction"):
            gr.layout([N("a", "A")], [], direction="up")
        with self.assertRaisesRegex(ValueError, "lane"):
            gr.layout([N("a", "A", lane="X")], [], lanes=["Y"])
        with self.assertRaisesRegex(ValueError, "lane"):
            gr.layout([N("a", "A"), N("b", "B", lane="Y")], [], lanes=["Y"])
        with self.assertRaisesRegex(ValueError, "lane"):
            gr.layout([N("a", "A", lane="Y")], [], lanes=["Y", "Y"])
        with self.assertRaisesRegex(ValueError, "lane"):
            gr.layout([N("a", "A", lane="X"), N("b", "B", lane="Y")], [E("a", "b", beside=True)])

    def test_no_lanes_means_no_lanes(self):
        lay = gr.layout([N("a", "A"), N("b", "B")], [E("a", "b")], lanes=[])
        self.assertEqual(lay.lanes, [])

    def test_lanes_default_to_the_order_nodes_name_them(self):
        lay = gr.layout([N("a", "A", lane="Y"), N("b", "B", lane="X")], [])
        self.assertEqual([lane.name for lane in lay.lanes], ["Y", "X"])


SEEDS = 30
PER_SEED = 10


class RandomGraphs(unittest.TestCase):
    def test_random_graphs_up_to_the_limits_draw_with_no_problem(self):
        cases = [(seed, index) for seed in range(SEEDS) for index in range(PER_SEED)]
        failures = []
        for seed, index in sweep.cases(cases, key=lambda c: c[0]):
            rng = random.Random(f"{SEED}:{seed}:{index}")
            nodes, edges, kw = random_graph(rng, dense=index == 0 and seed % 3 == 0)
            try:
                _, _, found = all_problems(nodes, edges, **kw)
            except Exception as exc:  # report the case, not only the first crash
                found = [f"raised {exc!r}"]
            if found:
                failures.append(f"graph, seed {SEED}:{seed}, index {index}: {found[:3]}")
        self.assertEqual(failures, [], "\n".join(failures[:10]))


if __name__ == "__main__":
    unittest.main()
