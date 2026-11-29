"""Tests for the show-better kinds concept, route, flow and lanes (T7 of the canvas build).

Each kind is a module in `better_ai.show.components` with the component-module API (KIND, NAME, TASK, SIZE, LIMITS,
SCHEMA, check, scene, text, sample) and lays out with `graph.py`. What is checked here:

- the API, and that `sample(rng)` gives data the schema and `check` accept, within LIMITS;
- 300 samples (seeds 0..29) per kind, some at every limit, give a scene with no geometry problem, an SVG that parses,
  and no text that ends in an ellipsis;
- the drawing rules: terracotta only on the items the point names (and the route's path), no arrow glyph, the 6-unit
  margin, a frame at least as wide as the frame given;
- each kind's own structure: a concept's links read as sentences, the route's path and key line, the flow's numbers,
  loop and stop box, the lanes' bands and handoffs; the refusals of `check`; the text equivalents.
"""

import importlib
import random
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import sweep  # noqa: E402

from better_ai import schema  # noqa: E402
from better_ai.show import registry, spec  # noqa: E402
from better_ai.show import scene as sc  # noqa: E402

KINDS = ["concept", "route", "flow", "lanes"]
ARROW_GLYPHS = set("→←↑↓↔⇒⇐⇑⇓⟶⟵➔➜➝➞▶◀▲▼")


def load(kind):
    return importlib.import_module(f"better_ai.show.components.{kind}")


def frame_of(mod):
    return sc.Box(0, 0, *mod.SIZE)


def draw(kind, data, point=()):
    mod = load(kind)
    return mod.scene(data, frame_of(mod), list(point))


def texts(scene):
    return [s for s in scene.shapes if isinstance(s, sc.Text)]


def rects(scene):
    return [s for s in scene.shapes if isinstance(s, sc.Rect)]


def links(scene):
    return [s for s in scene.shapes if isinstance(s, sc.Path) and s.arrow]


def terracotta(scene):
    return [s for s in scene.shapes if "terracotta" in (getattr(s, "fill", None), getattr(s, "stroke", None))]


def node(id_, label, note=None):
    return {"id": id_, "label": label, **({"note": note} if note else {})}


CONCEPT = {
    "concepts": [
        node("task", "Reader's task"),
        node("comp", "Component"),
        node("voc", "Vocabulary"),
        node("src", "Source"),
        node("canvas", "Canvas"),
    ],
    "links": [
        {"from": "task", "to": "comp", "label": "picks"},
        {"from": "comp", "to": "voc", "label": "draws with"},
        {"from": "src", "to": "comp", "label": "checks the values of"},
        {"from": "canvas", "to": "comp", "label": "places"},
    ],
}
ROUTE = {
    "nodes": [node(i.lower(), i) for i in ("You", "Page", "Server", "Log", "Agent", "Spec")],
    "links": [
        {"from": "you", "to": "page"},
        {"from": "page", "to": "server"},
        {"from": "server", "to": "log"},
        {"from": "log", "to": "agent"},
        {"from": "agent", "to": "spec", "label": "writes"},
        {"from": "spec", "to": "server", "label": "reads"},
    ],
    "path": {"label": "the path of one comment", "nodes": ["you", "page", "server", "log", "agent"]},
}
FLOW = {
    "steps": [
        node("review", "Review the build"),
        node("sort", "Sort findings by severity"),
        node("fix", "Fix severe and moderate"),
        node("check", "Check the fixes"),
    ],
    "loop": {"from": "check", "to": "review", "label": "some remain"},
    "stop": {
        "from": "check",
        "exit": "none left",
        "label": "Stop when a round finds",
        "note": "no severe or moderate finding",
    },
}
LANES = {
    "actors": [node("you", "You"), node("agent", "Agent"), node("rev", "Reviewer")],
    "steps": [
        {"id": "s1", "label": "Comment", "actor": "you"},
        {"id": "s2", "label": "Edit", "actor": "agent"},
        {"id": "s3", "label": "Check", "actor": "agent"},
        {"id": "s4", "label": "Walk", "actor": "rev"},
        {"id": "s5", "label": "Reply", "actor": "agent"},
        {"id": "s6", "label": "Close", "actor": "you"},
    ],
}
EXAMPLES = {"concept": CONCEPT, "route": ROUTE, "flow": FLOW, "lanes": LANES}
POINTS = {"concept": ["comp"], "route": ["spec"], "flow": ["stop"], "lanes": ["s1"]}


def refused(kind, data):
    """The problems `check` gives for data, as (path, reason) pairs."""
    return [(p[0], p[1]) for p in load(kind).check(data, "data")]


def with_(data, **changes):
    out = {k: (list(v) if isinstance(v, list) else v) for k, v in data.items()}
    out.update(changes)
    return out


class Api(unittest.TestCase):
    def test_each_module_has_the_component_api(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                mod = load(kind)
                self.assertEqual(mod.KIND, kind)
                for name in ("NAME", "TASK", "SIZE", "LIMITS", "SCHEMA", "check", "scene", "text", "sample"):
                    self.assertTrue(hasattr(mod, name), name)
                self.assertEqual(len(mod.SIZE), 2)
                self.assertEqual(mod.SCHEMA.get("additionalProperties"), False)
                self.assertIs(registry.KINDS.get(kind), mod)

    def test_names_and_tasks(self):
        names = {
            "concept": ("Concept map", "how ideas relate"),
            "route": ("Node-link diagram", "a route"),
            "flow": ("Flow with a loop", "a repeated process"),
            "lanes": ("Swimlanes", "who does each step"),
        }
        for kind, (name, task) in names.items():
            self.assertEqual((load(kind).NAME, load(kind).TASK), (name, task))

    def test_sizes_are_the_accepted_drawings(self):
        self.assertEqual([load(k).SIZE for k in KINDS], [(470, 530), (700, 380), (560, 560), (920, 440)])

    def test_examples_are_valid(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                mod = load(kind)
                self.assertEqual(schema.validate_instance(EXAMPLES[kind], mod.SCHEMA, {}), [])
                self.assertEqual(mod.check(EXAMPLES[kind], "data"), [])
                self.assertEqual(sc.problems(draw(kind, EXAMPLES[kind])), [])

    def test_every_list_has_its_own_limit_and_max_items(self):
        for kind in KINDS:
            mod = load(kind)
            lists = []

            def walk(node, key=None, lists=lists):
                if isinstance(node, dict):
                    if node.get("type") == "array" and key not in (None,):
                        lists.append((key, node))
                    for k, v in node.get("properties", {}).items():
                        walk(v, k)
                    if "items" in node and isinstance(node["items"], dict):
                        walk(node["items"], key)

            walk(mod.SCHEMA)
            self.assertTrue(lists, kind)
            for key, node in lists:
                self.assertIn("maxItems", node, (kind, key))
                self.assertEqual(node["maxItems"], mod.LIMITS.get(key, 30), (kind, key))


class Samples(unittest.TestCase):
    def test_300_samples_pass_every_check(self):
        """Each kind: 300 samples (10 from each of seeds 0..29), small ones and ones at the limits, pass the schema,
        `check`, the shared limits (`spec.limit_problems`) and `scene.problems`, and no text ends in an ellipsis."""
        for kind in KINDS:
            mod = load(kind)
            limits = registry.limits_of(mod)
            made = {}
            for seed in range(30):
                rng = random.Random(seed)
                for n in range(10):
                    made[(seed, n)] = mod.sample(rng)
            # a pull request runs at least one sample of each seed; BETTER_AI_SWEEP=full runs all 300
            for seed, n in sweep.cases(list(made), key=lambda c: c[0]):
                data = made[(seed, n)]
                with self.subTest(kind=kind, seed=seed, n=n):
                    self.assertEqual(schema.validate_instance(data, mod.SCHEMA, {}), [])
                    self.assertEqual(mod.check(data, "data"), [])
                    self.assertEqual(spec.limit_problems("data", data, limits), [])
                    scene = draw(kind, data)
                    self.assertEqual(sc.problems(scene), [])
                    self.assertFalse([t.text for t in texts(scene) if t.text.endswith(("…", "..."))])
                    ET.fromstring(sc.to_svg(scene, "x"))
                    self.assertTrue(all(isinstance(line, str) for line in mod.text(data, 80, False)))

    def test_samples_reach_the_limits(self):
        for kind in KINDS:
            mod = load(kind)
            rng = random.Random(0)
            seen = [mod.sample(rng) for _ in range(120)]
            lim = mod.LIMITS
            if kind == "concept":
                self.assertTrue(
                    any(len(d["concepts"]) == lim["concepts"] and len(d["links"]) == lim["links"] for d in seen)
                )
                self.assertTrue(any(len(c["label"]) == lim["label"] for d in seen for c in d["concepts"]))
                self.assertTrue(any(len(link["label"]) == lim["label"] for d in seen for link in d["links"]))
            if kind == "route":
                self.assertTrue(any(len(d["nodes"]) == lim["nodes"] and len(d["links"]) == lim["links"] for d in seen))
                self.assertTrue(any(len(d["path"]["nodes"]) >= 6 for d in seen))
            if kind == "flow":
                self.assertTrue(any(len(d["steps"]) == lim["steps"] for d in seen))
                self.assertTrue(any("loop" in d and "stop" in d for d in seen))
                self.assertTrue(any("loop" not in d and "stop" not in d for d in seen))
            if kind == "lanes":
                self.assertTrue(
                    any(len(d["steps"]) == lim["steps"] and len(d["actors"]) == lim["actors"] for d in seen)
                )
                self.assertTrue(any(d.get("direction") == "down" for d in seen))
                self.assertTrue(any(d.get("direction") == "right" for d in seen))
            self.assertTrue(any(len(s["label"]) == lim["label"] for d in seen for s in _items(d)), kind)
            self.assertTrue(any(len(s["label"]) <= 10 for d in seen for s in _items(d)), kind)

    def test_samples_vary(self):
        for kind in KINDS:
            mod = load(kind)
            rng = random.Random(7)
            sizes = {len(str(mod.sample(rng))) for _ in range(60)}
            self.assertGreater(len(sizes), 20, kind)

    def test_a_sample_is_the_same_for_the_same_seed(self):
        for kind in KINDS:
            mod = load(kind)
            self.assertEqual(mod.sample(random.Random(5)), mod.sample(random.Random(5)))


def _items(data):
    for key in ("concepts", "nodes", "steps", "actors"):
        yield from data.get(key, [])


class DrawingRules(unittest.TestCase):
    def test_no_arrow_glyph_in_any_text(self):
        for kind in KINDS:
            mod = load(kind)
            rng = random.Random(3)
            for _ in range(40):
                for t in texts(mod.scene(mod.sample(rng), frame_of(mod), [])):
                    self.assertFalse(ARROW_GLYPHS & set(t.text), (kind, t.text))

    def test_terracotta_only_on_the_point(self):
        for kind in ("concept", "flow", "lanes"):
            with self.subTest(kind=kind):
                self.assertEqual(terracotta(draw(kind, EXAMPLES[kind])), [])
                drawn = terracotta(draw(kind, EXAMPLES[kind], POINTS[kind]))
                self.assertEqual(len(drawn), 1)
                self.assertTrue(isinstance(drawn[0], sc.Rect))
                self.assertEqual(drawn[0].fill in ("cream", "linen"), True)
                self.assertEqual(
                    [t for t in texts(draw(kind, EXAMPLES[kind], POINTS[kind])) if t.fill == "terracotta"], []
                )

    def test_a_point_that_names_nothing_draws_no_terracotta(self):
        for kind in ("concept", "flow", "lanes"):
            self.assertEqual(terracotta(draw(kind, EXAMPLES[kind], ["no such item"])), [], kind)

    def test_the_point_names_an_item_by_id_or_by_label(self):
        by_id = [r for r in rects(draw("concept", CONCEPT, ["comp"])) if r.stroke == "terracotta"]
        by_label = [r for r in rects(draw("concept", CONCEPT, ["Component"])) if r.stroke == "terracotta"]
        self.assertEqual(len(by_id), 1)
        self.assertEqual((by_id[0].x, by_id[0].y), (by_label[0].x, by_label[0].y))

    def test_the_scene_frame_holds_every_shape_with_a_margin(self):
        for kind in KINDS:
            s = draw(kind, EXAMPLES[kind])
            for shape, b in s.boxes():
                self.assertGreaterEqual(b.x, s.frame.x + 6 - 1e-6, (kind, shape))
                self.assertGreaterEqual(b.y, s.frame.y + 6 - 1e-6, (kind, shape))
                self.assertLessEqual(b.x + b.w, s.frame.x + s.frame.w - 6 + 1e-6, (kind, shape))
                self.assertLessEqual(b.y + b.h, s.frame.y + s.frame.h - 6 + 1e-6, (kind, shape))

    def test_the_scene_is_at_least_as_wide_as_the_frame_and_as_high_as_its_content(self):
        for kind in KINDS:
            s = draw(kind, EXAMPLES[kind])
            self.assertGreaterEqual(s.frame.w, load(kind).SIZE[0] - 1e-6, kind)
            bottom = max(b.y + b.h for _, b in s.boxes())
            self.assertLessEqual(s.frame.h - bottom, 30, kind)  # no empty space below the content

    def test_the_scene_names_its_direction_so_backward_links_are_checked(self):
        for kind in KINDS:
            self.assertIn(draw(kind, EXAMPLES[kind]).direction, ("down", "right"), kind)

    def test_links_are_paths_with_arrowheads(self):
        for kind in KINDS:
            s = draw(kind, EXAMPLES[kind])
            self.assertTrue(links(s), kind)
            self.assertFalse([x for x in s.shapes if isinstance(x, sc.Line) and x.arrow], kind)


class Concept(unittest.TestCase):
    def test_every_link_is_drawn_with_its_label(self):
        s = draw("concept", CONCEPT)
        self.assertEqual(len(links(s)), 4)
        shown = {t.text for t in texts(s)}
        for link in CONCEPT["links"]:
            self.assertIn(link["label"], shown)
        for c in CONCEPT["concepts"]:
            self.assertIn(c["label"], shown)

    def test_a_note_is_drawn_under_the_label(self):
        data = with_(CONCEPT, concepts=[node("task", "Reader's task", "what they must do")] + CONCEPT["concepts"][1:])
        self.assertIn("what they must do", {t.text for t in texts(draw("concept", data))})

    def test_an_unlabelled_link_is_refused_by_the_schema(self):
        data = with_(CONCEPT, links=[{"from": "task", "to": "comp"}])
        self.assertTrue(schema.validate_instance(data, load("concept").SCHEMA, {}))

    def test_a_link_to_a_concept_that_does_not_exist_is_refused_with_the_ids(self):
        data = with_(CONCEPT, links=[{"from": "task", "to": "nope", "label": "picks"}])
        found = load("concept").check(data, "data")
        self.assertEqual(found[0][0], "links[0].to")
        self.assertIn("nope", found[0][1])
        self.assertIn("task, comp", found[0][2])

    def test_a_link_to_itself_duplicate_ids_and_duplicate_labels_are_refused(self):
        self.assertEqual(
            [p for p, _ in refused("concept", with_(CONCEPT, links=[{"from": "task", "to": "task", "label": "is"}]))],
            ["links[0]"],
        )
        dup_id = with_(CONCEPT, concepts=CONCEPT["concepts"] + [node("task", "Another")])
        self.assertEqual(refused("concept", dup_id)[0][0], "concepts[5].id")
        dup_label = with_(CONCEPT, concepts=CONCEPT["concepts"] + [node("x", "Source")])
        self.assertEqual(refused("concept", dup_label)[0][0], "concepts[5].label")

    def test_text_reads_each_link_as_a_sentence(self):
        lines = load("concept").text(CONCEPT, 80, False)
        self.assertIn("Reader's task picks Component.", lines)
        self.assertIn("Source checks the values of Component.", lines)
        md = load("concept").text(CONCEPT, 80, True)
        self.assertIn("- Component draws with Vocabulary.", md)

    def test_text_names_a_concept_without_links(self):
        data = with_(CONCEPT, concepts=CONCEPT["concepts"] + [node("solo", "Alone")])
        self.assertTrue(any("Alone" in line for line in load("concept").text(data, 80, False)))

    def test_a_cycle_is_drawn_without_a_collision(self):
        data = {
            "concepts": [node("a", "A"), node("b", "B"), node("c", "C")],
            "links": [
                {"from": "a", "to": "b", "label": "feeds"},
                {"from": "b", "to": "c", "label": "feeds"},
                {"from": "c", "to": "a", "label": "feeds"},
            ],
        }
        self.assertEqual(refused("concept", data), [])
        self.assertEqual(sc.problems(draw("concept", data)), [])

    def test_the_direction_right_draws_without_a_collision(self):
        s = draw("concept", with_(CONCEPT, direction="right"))
        self.assertEqual(s.direction, "right")
        self.assertEqual(sc.problems(s), [])


class Route(unittest.TestCase):
    def test_the_path_is_drawn_in_terracotta_hop_by_hop(self):
        s = draw("route", ROUTE)
        hot = [p for p in links(s) if p.stroke == "terracotta"]
        self.assertEqual(len(hot), 4)
        self.assertTrue(all(p.width == 3 for p in hot))
        self.assertEqual(len(links(s)) - len(hot), 2)

    def test_the_key_line_is_a_real_terracotta_line_with_the_hop_count(self):
        s = draw("route", ROUTE)
        keys = [x for x in s.shapes if isinstance(x, sc.Line) and x.stroke == "terracotta"]
        self.assertEqual(len(keys), 1)
        self.assertFalse(keys[0].arrow)
        words = [t for t in texts(s) if "4 hops" in t.text]
        self.assertEqual(len(words), 1)
        self.assertIn("the path of one comment", words[0].text)
        self.assertEqual(words[0].attrs.get("data-value"), "the path of one comment: 4 hops")
        self.assertGreater(words[0].x, keys[0].x2)

    def test_the_key_line_starts_at_the_margin_and_the_frame_holds_it(self):
        long = with_(
            ROUTE,
            path={"label": "W" * 40, "nodes": ["you", "page"]},
            nodes=ROUTE["nodes"][:2],
            links=ROUTE["links"][:1],
        )
        for data in (ROUTE, long):
            s = draw("route", data)
            key = next(x for x in s.shapes if isinstance(x, sc.Line) and x.stroke == "terracotta" and not x.arrow)
            self.assertEqual(key.x1, 12)
            for _, b in s.boxes():
                self.assertLessEqual(b.x + b.w, s.frame.w - 6 + 1e-6)

    def test_one_hop_reads_in_the_singular(self):
        data = with_(ROUTE, path={"nodes": ["you", "page"]})
        self.assertTrue(any("1 hop" in t.text and "hops" not in t.text for t in texts(draw("route", data))))

    def test_nodes_in_the_path_are_not_outlined_unless_the_point_names_them(self):
        self.assertEqual([r for r in rects(draw("route", ROUTE)) if r.stroke == "terracotta"], [])
        named = [r for r in rects(draw("route", ROUTE, ["spec"])) if r.stroke == "terracotta"]
        self.assertEqual(len(named), 1)

    def test_a_path_over_a_link_that_does_not_exist_is_refused(self):
        data = with_(ROUTE, path={"nodes": ["you", "server"]})
        found = load("route").check(data, "data")
        self.assertEqual(found[0][0], "path.nodes[1]")
        self.assertIn("you", found[0][1])

    def test_a_path_against_the_direction_of_a_link_is_refused(self):
        data = with_(ROUTE, path={"nodes": ["page", "you"]})
        self.assertEqual(refused("route", data)[0][0], "path.nodes[1]")

    def test_a_path_through_a_node_that_does_not_exist_or_twice_is_refused(self):
        self.assertEqual(refused("route", with_(ROUTE, path={"nodes": ["you", "nope"]}))[0][0], "path.nodes[1]")
        twice = {"nodes": ["server", "log", "agent", "spec", "server"]}
        self.assertEqual(refused("route", with_(ROUTE, path=twice))[0][0], "path.nodes[4]")

    def test_a_path_of_one_node_is_refused_by_the_schema(self):
        self.assertTrue(schema.validate_instance(with_(ROUTE, path={"nodes": ["you"]}), load("route").SCHEMA, {}))

    def test_links_may_have_no_label(self):
        s = draw("route", ROUTE)
        shown = {t.text for t in texts(s)}
        self.assertIn("writes", shown)
        self.assertIn("reads", shown)

    def test_duplicate_ids_and_labels_and_unknown_link_ends_are_refused(self):
        self.assertEqual(
            refused("route", with_(ROUTE, nodes=ROUTE["nodes"] + [node("you", "Other")]))[0][0], "nodes[6].id"
        )
        self.assertEqual(
            refused("route", with_(ROUTE, nodes=ROUTE["nodes"] + [node("x", "You")]))[0][0], "nodes[6].label"
        )
        bad = with_(ROUTE, links=ROUTE["links"] + [{"from": "you", "to": "nope"}])
        self.assertEqual(refused("route", bad)[0][0], "links[6].to")

    def test_text_gives_the_path_and_its_hops(self):
        lines = load("route").text(ROUTE, 80, False)
        self.assertTrue(any("4 hops" in line and "You" in line and "Agent" in line for line in lines))

    def test_the_direction_defaults_to_right_and_down_is_allowed(self):
        self.assertEqual(draw("route", ROUTE).direction, "right")
        s = draw("route", with_(ROUTE, direction="down"))
        self.assertEqual(s.direction, "down")
        self.assertEqual(sc.problems(s), [])


class Flow(unittest.TestCase):
    def test_each_step_is_numbered_in_a_round_label(self):
        s = draw("flow", FLOW)
        discs = [x for x in s.shapes if isinstance(x, sc.Circle)]
        self.assertEqual(len(discs), 4)
        numbers = [t.text for t in texts(s) if t.fill == "cream"]
        self.assertEqual(numbers, ["1", "2", "3", "4"])

    def test_steps_run_forward_in_order(self):
        s = draw("flow", FLOW)
        ys = [
            t.y
            for t in texts(s)
            if t.text in ("Review the build", "Sort findings by severity", "Fix severe and moderate", "Check the fixes")
        ]
        self.assertEqual(ys, sorted(ys))
        self.assertEqual(s.direction, "down")

    def test_the_loop_back_has_its_label_and_the_loop_role(self):
        s = draw("flow", FLOW)
        loops = [p for p in links(s) if p.role == "loop"]
        self.assertEqual(len(loops), 1)
        self.assertIn("some remain", {t.text for t in texts(s)})

    def test_the_stop_box_has_its_exit_label_and_text(self):
        s = draw("flow", FLOW)
        shown = {t.text for t in texts(s)}
        self.assertTrue({"none left", "Stop when a round finds", "no severe or moderate finding"} <= shown)
        self.assertEqual(len(links(s)), 5)

    def test_the_stop_box_carries_the_point_when_highlighted(self):
        plain = draw("flow", FLOW)
        self.assertEqual(terracotta(plain), [])
        lit = [r for r in rects(draw("flow", FLOW, ["stop"])) if r.stroke == "terracotta"]
        self.assertEqual(len(lit), 1)
        self.assertEqual(lit[0].fill, "linen")
        by_label = [r for r in rects(draw("flow", FLOW, ["Stop when a round finds"])) if r.stroke == "terracotta"]
        self.assertEqual(len(by_label), 1)

    def test_a_step_can_carry_the_point(self):
        lit = [r for r in rects(draw("flow", FLOW, ["fix"])) if r.stroke == "terracotta"]
        self.assertEqual(len(lit), 1)

    def test_a_flow_needs_no_loop_and_no_stop(self):
        data = {"steps": FLOW["steps"]}
        self.assertEqual(refused("flow", data), [])
        s = draw("flow", data)
        self.assertEqual(len(links(s)), 3)
        self.assertEqual(sc.problems(s), [])

    def test_a_loop_must_run_back_to_an_earlier_step(self):
        data = with_(FLOW, loop={"from": "review", "to": "check", "label": "again"})
        self.assertEqual(refused("flow", data)[0][0], "loop.to")
        same = with_(FLOW, loop={"from": "fix", "to": "fix", "label": "again"})
        self.assertEqual(refused("flow", same)[0][0], "loop.to")

    def test_a_loop_or_stop_from_a_step_that_does_not_exist_is_refused_with_the_ids(self):
        found = load("flow").check(with_(FLOW, loop={"from": "nope", "to": "review", "label": "x"}), "data")
        self.assertEqual(found[0][0], "loop.from")
        self.assertIn("review, sort, fix, check", found[0][2])
        stop = dict(FLOW["stop"], **{"from": "nope"})
        self.assertEqual(refused("flow", with_(FLOW, stop=stop))[0][0], "stop.from")

    def test_duplicate_step_ids_are_refused_but_the_same_label_twice_is_fine(self):
        self.assertEqual(refused("flow", with_(FLOW, steps=FLOW["steps"] + [node("fix", "More")]))[0][0], "steps[4].id")
        twice = with_(FLOW, steps=FLOW["steps"] + [node("again", "Check the fixes")])
        self.assertEqual(refused("flow", twice), [])

    def test_a_one_step_flow_with_a_stop_is_drawn(self):
        data = {"steps": [node("a", "Only step")], "stop": {"from": "a", "exit": "done", "label": "Finished"}}
        self.assertEqual(refused("flow", data), [])
        self.assertEqual(sc.problems(draw("flow", data)), [])

    def test_text_numbers_the_steps_and_names_the_loop_and_stop(self):
        lines = load("flow").text(FLOW, 80, False)
        self.assertEqual(lines[0], "1. Review the build")
        self.assertTrue(any("some remain" in line and "Review the build" in line for line in lines))
        self.assertTrue(any("none left" in line and "Stop when a round finds" in line for line in lines))


class Lanes(unittest.TestCase):
    def bands(self, s):
        return [x for x in s.shapes if isinstance(x, sc.Path) and x.role == "lane"]

    def test_one_band_per_actor_each_named(self):
        s = draw("lanes", LANES)
        self.assertEqual(len(self.bands(s)), 3)
        shown = {t.text for t in texts(s)}
        self.assertTrue({"You", "Agent", "Reviewer"} <= shown)

    def test_the_bands_are_rows_when_the_direction_is_right_and_columns_when_down(self):
        def box(p):
            xs, ys = [q[0] for q in p.points], [q[1] for q in p.points]
            return min(xs), min(ys), max(xs), max(ys)

        rows = [box(b) for b in self.bands(draw("lanes", LANES))]
        self.assertEqual(draw("lanes", LANES).direction, "right")
        self.assertLess(rows[0][3], rows[1][3])
        self.assertEqual(rows[0][0], rows[1][0])
        cols = [box(b) for b in self.bands(draw("lanes", with_(LANES, direction="down")))]
        self.assertLess(cols[0][2], cols[1][2])
        self.assertEqual(cols[0][1], cols[1][1])

    def test_each_step_sits_in_its_actors_band(self):
        s = draw("lanes", LANES)
        bands = self.bands(s)
        steps = [r for r in rects(s) if r.role is None]
        self.assertEqual(len(steps), 6)
        order = ["you", "agent", "agent", "rev", "agent", "you"]
        wanted = ["You", "Agent", "Agent", "Reviewer", "Agent", "You"]
        names = {t.text: t for t in texts(s) if t.text in ("You", "Agent", "Reviewer")}
        self.assertEqual(len(order), len(wanted))
        for r, name in zip(sorted(steps, key=lambda r: r.x), wanted, strict=True):
            band = next(b for b in bands if abs(names[name].y - sum(q[1] for q in b.points[:4]) / 4) < 80)
            ys = [q[1] for q in band.points]
            self.assertTrue(min(ys) <= r.y and r.y + r.h <= max(ys), (name, r))

    def test_handoffs_link_consecutive_steps(self):
        self.assertEqual(len(links(draw("lanes", LANES))), 5)

    def test_naming_an_actor_outlines_all_its_steps(self):
        for name in ("you", "You"):
            lit = [r for r in rects(draw("lanes", LANES, [name])) if r.stroke == "terracotta"]
            self.assertEqual(len(lit), 2, name)
        agent = [r for r in rects(draw("lanes", LANES, ["agent"])) if r.stroke == "terracotta"]
        self.assertEqual(len(agent), 3)

    def test_an_actor_has_no_note_to_lose(self):
        actors = [dict(LANES["actors"][0], note="hidden")] + LANES["actors"][1:]
        self.assertTrue(schema.validate_instance(with_(LANES, actors=actors), load("lanes").SCHEMA, {}))

    def test_the_steps_of_the_first_actor_carry_the_point(self):
        lit = [r for r in rects(draw("lanes", LANES, ["s1", "s6"])) if r.stroke == "terracotta"]
        self.assertEqual(len(lit), 2)

    def test_a_step_of_an_actor_that_does_not_exist_is_refused_with_the_ids(self):
        steps = LANES["steps"][:1] + [{"id": "x", "label": "Lost", "actor": "nope"}]
        found = load("lanes").check(with_(LANES, steps=steps), "data")
        self.assertEqual(found[0][0], "steps[1].actor")
        self.assertIn("you, agent, rev", found[0][2])

    def test_duplicate_ids_and_actor_labels_are_refused(self):
        self.assertEqual(
            refused("lanes", with_(LANES, actors=LANES["actors"] + [node("you", "Other")]))[0][0], "actors[3].id"
        )
        self.assertEqual(
            refused("lanes", with_(LANES, actors=LANES["actors"] + [node("x", "You")]))[0][0], "actors[3].label"
        )
        self.assertEqual(
            refused("lanes", with_(LANES, steps=LANES["steps"] + [LANES["steps"][0]]))[0][0], "steps[6].id"
        )

    def test_an_actor_with_no_step_is_drawn_as_an_empty_lane(self):
        data = with_(LANES, actors=LANES["actors"] + [node("idle", "Idle")])
        self.assertEqual(refused("lanes", data), [])
        s = draw("lanes", data)
        self.assertEqual(len(self.bands(s)), 4)
        self.assertEqual(sc.problems(s), [])

    def test_room_between_steps_and_no_arrowhead_touches_a_vertical_run(self):
        s = draw("lanes", LANES)
        steps = sorted((r for r in rects(s) if r.role is None), key=lambda r: r.x)
        for a, b in zip(steps, steps[1:], strict=False):
            self.assertGreaterEqual(b.x - (a.x + a.w), 24)
        for p in links(s):
            (x1, y1), (x2, y2) = p.points[-2], p.points[-1]
            self.assertGreaterEqual(abs(x2 - x1) + abs(y2 - y1), sc.MIN_LAST_RUN - 1e-6)

    def test_text_names_the_actor_of_each_step(self):
        lines = load("lanes").text(LANES, 80, False)
        self.assertEqual(lines[0], "1. Comment: You")
        self.assertIn("4. Walk: Reviewer", lines)
        self.assertTrue(any("hand" in line.lower() for line in lines))


class Turned(unittest.TestCase):
    """L4: every edge `graph.layout` turns into a loop is a decision of the kind."""

    def samples(self, kind):
        mod = load(kind)
        made = []
        for seed in range(30):
            rng = random.Random(seed)
            made += [(seed, n, mod.sample(rng)) for n in range(10)]
        return [
            d for seed, n, d in made if (seed, n) in set(sweep.cases([(s, n) for s, n, _ in made], key=lambda c: c[0]))
        ]

    def test_no_route_hop_is_turned(self):
        mod = load("route")
        for data in self.samples("route"):
            lay, _, edges, _ = mod.laid(data)
            self.assertFalse([k for k in lay.turned if edges[k].point], data["path"])

    def test_the_path_through_a_link_back_to_an_earlier_node_is_drawn_forward(self):
        data = {
            "nodes": [node(i, i.title()) for i in ("agent", "you", "page", "server", "log")],
            "links": [
                {"from": "you", "to": "page"},
                {"from": "page", "to": "server"},
                {"from": "server", "to": "log"},
                {"from": "log", "to": "agent"},
                {"from": "agent", "to": "page"},
            ],
            "path": {"nodes": ["you", "page", "server", "log", "agent"]},
        }
        self.assertEqual(refused("route", data), [])
        lay, _, edges, _ = load("route").laid(data)
        self.assertFalse([k for k in lay.turned if edges[k].point])
        s = draw("route", data)
        hot = [p for p in links(s) if p.stroke == "terracotta"]
        self.assertEqual(len(hot), 4)
        self.assertFalse([p for p in hot if p.role == "loop"])

    def test_flow_and_lanes_turn_no_edge(self):
        for kind in ("flow", "lanes"):
            mod = load(kind)
            for data in self.samples(kind):
                self.assertEqual(mod.laid(data)[0].turned, [], kind)

    def test_a_cycle_in_a_concept_map_is_drawn_as_a_loop_on_purpose(self):
        mod = load("concept")
        for data in self.samples("concept"):
            lay = mod.laid(data)[0]
            looped = sum(1 for r in lay.routes if r.loop)
            self.assertGreaterEqual(looped, len(lay.turned))
            drawn = [p for p in links(draw("concept", data)) if p.role == "loop"]
            self.assertEqual(len(drawn), looped)


class Palette(unittest.TestCase):
    def test_only_palette_colours_are_drawn(self):
        for kind in KINDS:
            rng = random.Random(4)
            for data in [EXAMPLES[kind]] + [load(kind).sample(rng) for _ in range(10)]:
                s = draw(kind, data, POINTS[kind])
                for shape in s.shapes:
                    for field in ("fill", "stroke"):
                        colour = getattr(shape, field, None)
                        self.assertTrue(colour is None or colour in sc.PALETTE, (kind, field, colour))
                svg = sc.to_svg(s, "x")
                for hexcode in __import__("re").findall(r"#[0-9A-Fa-f]{6}", svg):
                    self.assertIn(hexcode.upper(), {v.upper() for v in sc.PALETTE.values()}, kind)


class Plausible(unittest.TestCase):
    def test_ordinary_labels_at_every_limit_draw_cleanly(self):
        """D14: the limits fit ordinary text: node and step labels of at least 30 characters, link labels of 24."""
        for kind in KINDS:
            self.assertGreaterEqual(load(kind).LIMITS["label"], 30, kind)
        nodes = [
            "Sort findings by severity",
            "Fix severe and moderate",
            "Reviewer",
            "Check the values",
            "Reader's task",
        ]
        data = {
            "concepts": [node(f"n{i}", n) for i, n in enumerate(nodes)],
            "links": [{"from": f"n{i}", "to": f"n{(i + 1) % 5}", "label": "checks the values of"} for i in range(5)],
        }
        self.assertEqual(refused("concept", data), [])
        self.assertEqual(sc.problems(draw("concept", data)), [])
        steps = [node(f"s{i}", n) for i, n in enumerate(nodes)]
        flow = {"steps": steps, "loop": {"from": "s4", "to": "s0", "label": "checks the values of"}}
        self.assertEqual(refused("flow", flow), [])
        lanes = {
            "actors": [node("a", "Reviewer"), node("b", "Agent")],
            "steps": [{"id": f"s{i}", "label": n, "actor": "ab"[i % 2]} for i, n in enumerate(nodes)],
        }
        self.assertEqual(refused("lanes", lanes), [])

    def test_samples_at_the_limits_mix_wide_runs_and_ordinary_words(self):
        mod = load("concept")
        seen = [c["label"] for d in (mod.sample(random.Random(s)) for s in range(40)) for c in d["concepts"]]
        full = [x for x in seen if len(x) >= mod.LIMITS["label"] - 3]
        self.assertTrue(any(set(x) <= set("WM ") or "WM" in x for x in full))
        self.assertTrue(any(" " in x and not set(x) <= set("WM 0123456789") for x in full))


class Refusals(unittest.TestCase):
    def test_data_that_cannot_be_laid_out_cleanly_is_refused_with_what_to_change(self):
        """`check` runs the drawing: a refusal names the first problem and what to change."""
        mod = load("concept")
        big = {
            "concepts": [node(f"n{i}", f"Concept {i}") for i in range(2)],
            "links": [{"from": "n0", "to": "n1", "label": "x"}],
        }
        self.assertEqual(mod.check(big, "data"), [])
        # a layout error becomes a refusal, not an exception
        orig = mod.laid
        try:

            def boom(data):
                raise ValueError("a graph needs one node or more: no nodes")

            mod.laid = boom
            found = mod.check(big, "data")
        finally:
            mod.laid = orig
        self.assertEqual(len(found), 1)
        self.assertIn("cannot be laid out", found[0][1])
        self.assertTrue(found[0][2])

    def test_a_scene_with_a_problem_is_refused_with_what_to_change(self):
        import better_ai.show.components._graphkind as gk

        mod = load("flow")
        orig = sc.problems
        try:
            sc.problems = lambda scene: ["text 'a' is within 4 units of text 'b'"]
            found = gk.drawable(mod, FLOW)
        finally:
            sc.problems = orig
        self.assertEqual(len(found), 1)
        self.assertIn("within 4 units", found[0][1])
        self.assertIn("fewer", found[0][2])


if __name__ == "__main__":
    unittest.main()
