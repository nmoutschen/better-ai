"""Tests for the spread kinds of show-better's canvas: scatter, units, distribution, quantile and quadrant.

Each kind is a module in `better_ai/show/components/` with the component-module API (KIND, NAME, TASK, SIZE, LIMITS,
SCHEMA, check, scene, text, sample). The checks hold the drawing rules of the canvas design (S8): tick values and a unit
text on every axis, palette colours only, terracotta only on what the point names, round marks, arrows drawn as lines
with arrowheads, a 6-unit margin to the frame, no arrow glyph in a text; and the rules of each kind. The fuzz check
runs `scene.problems` on 200 samples of each kind from a fixed seed.
"""

import importlib
import random
import re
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

KINDS = ("scatter", "units", "distribution", "quantile", "quadrant")
SVG = "{http://www.w3.org/2000/svg}"
GLYPHS = "←→↑↓↗↘↖↙⇒⇐⇑⇓➔➜➝➞▲▼"


def load(kind):
    return importlib.import_module(f"better_ai.show.components.{kind}")


def frame_of(mod):
    return sc.Box(0, 0, *mod.SIZE)


def build(kind, data, point=()):
    mod = load(kind)
    return mod.scene(data, frame_of(mod), list(point))


def samples(kind, n=200, seed=7):
    mod = load(kind)
    rng = random.Random(seed)
    return [mod.sample(rng) for _ in range(n)]


def texts(scene):
    return [s for s in scene.shapes if isinstance(s, sc.Text)]


def terracotta(scene):
    return [s for s in scene.shapes if "highlight" in (getattr(s, "fill", None), getattr(s, "stroke", None))]


SCATTER = {
    "x": {"label": "cost per run", "unit": "$"},
    "y": {"label": "score", "unit": "of 100"},
    "points": [
        {"label": "run 1", "x": 0.1, "y": 42},
        {"label": "run 2", "x": 0.4, "y": 55},
        {"label": "run 14", "x": 0.2, "y": 84},
        {"label": "run 15", "x": 0.9, "y": 71},
    ],
}
UNITS = {"unit": "cases", "total": 15, "count": 7, "label": "fail", "rest_label": "pass", "mark": "no"}
DIST = {
    "unit": "minutes",
    "groups": [
        {"label": "v1", "values": [8, 9, 11, 12, 13, 14, 14, 15, 17, 19, 22, 26, 30]},
        {"label": "v2", "values": [10, 11, 12, 12, 13, 13, 13, 14, 14, 15, 16]},
    ],
}
QUANT = {
    "unit": "minutes",
    "values": [7, 8, 9, 9, 10, 10, 11, 11, 11, 12, 12, 12, 13, 13, 14, 15, 19, 21, 23, 26],
    "threshold": {"value": 18, "label": "18 min"},
}
QUAD = {
    "x": {"label": "effort", "low": "cheap", "high": "costly"},
    "y": {"label": "value", "low": "small", "high": "large"},
    "items": [
        {"label": "Pinch zoom", "x": 0.2, "y": 0.85},
        {"label": "Arrange mode", "x": 0.8, "y": 0.8},
        {"label": "Source passages", "x": 0.62, "y": 0.9},
        {"label": "Text export", "x": 0.66, "y": 0.3},
        {"label": "Minimap", "x": 0.25, "y": 0.2},
        {"label": "Themes", "x": 0.85, "y": 0.15},
    ],
    "corners": {"top_left": "Quick wins"},
}
DATA = {"scatter": SCATTER, "units": UNITS, "distribution": DIST, "quantile": QUANT, "quadrant": QUAD}
HIGHLIGHT = {
    "scatter": ["run 14"],
    "units": ["fail"],
    "distribution": ["v2"],
    "quantile": ["threshold"],
    "quadrant": ["Pinch zoom"],
}


class Api(unittest.TestCase):
    def test_each_kind_has_the_component_module_api(self):
        for kind in KINDS:
            mod = load(kind)
            with self.subTest(kind=kind):
                self.assertEqual(mod.KIND, kind)
                for name in ("NAME", "TASK"):
                    self.assertTrue(isinstance(getattr(mod, name), str) and getattr(mod, name))
                w, h = mod.SIZE
                self.assertTrue(w >= 300 and h >= 300)
                self.assertTrue(isinstance(mod.LIMITS, dict) and mod.LIMITS)
                self.assertFalse(mod.SCHEMA.get("additionalProperties", True))
                for fn in ("check", "scene", "text", "sample"):
                    self.assertTrue(callable(getattr(mod, fn)))

    def test_no_position_or_size_fields_in_the_schemas(self):
        banned = {"width", "height", "top", "left", "w", "h", "svg"}
        data_values = {"scatter": {"x", "y"}, "quadrant": {"x", "y"}}

        def names(node):
            if isinstance(node, dict):
                for key, value in node.items():
                    if key == "properties":
                        yield from value
                    yield from names(value)
            elif isinstance(node, list):
                for value in node:
                    yield from names(value)

        for kind in KINDS:
            with self.subTest(kind=kind):
                found = set(names(load(kind).SCHEMA))
                self.assertFalse(found & banned, found & banned)
                if kind not in data_values:
                    self.assertFalse(found & {"x", "y"}, found & {"x", "y"})

    def test_the_examples_and_the_samples_match_the_schema(self):
        for kind in KINDS:
            mod = load(kind)
            for i, data in enumerate([DATA[kind], *samples(kind, 40)]):
                with self.subTest(kind=kind, n=i):
                    self.assertEqual(schema.validate_instance(data, mod.SCHEMA, {}), [])
                    self.assertEqual(mod.check(data, "data"), [])

    def test_samples_vary_in_count_and_label_length(self):
        for kind in KINDS:
            sizes, labels = set(), set()
            for data in samples(kind, 300, seed=0):
                sizes.add(size_of(kind, data))
                labels |= {len(s) for s in all_labels(data)}
            with self.subTest(kind=kind):
                self.assertGreaterEqual(len(sizes), 5, f"{kind} sample counts vary too little: {sizes}")
                self.assertGreaterEqual(len(labels), 6, f"{kind} sample label lengths vary too little")

    def test_samples_reach_every_limit(self):
        items = {
            "scatter": lambda d: len(d["points"]) == 30,
            "units": lambda d: d["total"] == 100,
            "distribution": lambda d: len(d["groups"]) == 6 and any(len(g["values"]) == 60 for g in d["groups"]),
            "quantile": lambda d: len(d["values"]) == 30,
            "quadrant": lambda d: len(d["items"]) == 12,
        }
        longest = {
            "scatter": lambda d: any(len(p["label"]) == 30 for p in d["points"]),
            "units": lambda d: len(d["label"]) == 30,
            "distribution": lambda d: any(len(g["label"]) == 30 for g in d["groups"]),
            "quantile": lambda d: len(d["threshold"].get("label", "")) == 30,
            "quadrant": lambda d: any(len(i["label"]) >= 28 for i in d["items"]),
        }
        for kind in KINDS:
            data = samples(kind, 300, seed=0)
            with self.subTest(kind=kind):
                self.assertTrue(any(items[kind](d) for d in data), "no sample with the most items")
                self.assertTrue(any(longest[kind](d) for d in data), "no sample with the longest labels")
                self.assertTrue(
                    any(re.search(r"[WM]{4,}", " ".join(all_labels(d))) for d in data),
                    "no sample with a run of the widest characters",
                )

    def test_every_list_field_has_its_own_limit_in_the_schema(self):
        def lists(node, path=""):
            if isinstance(node, dict):
                if node.get("type") == "array":
                    yield path, node
                for key, value in node.items():
                    yield from lists(value, f"{path}.{key}")
            elif isinstance(node, list):
                for value in node:
                    yield from lists(value, path)

        for kind in KINDS:
            for path, node in lists(load(kind).SCHEMA):
                with self.subTest(kind=kind, path=path):
                    self.assertIn("maxItems", node)
                    self.assertLessEqual(node["maxItems"], 100)


def all_labels(data):
    if isinstance(data, dict):
        for key, value in data.items():
            if key in ("label", "rest_label", "low", "high", "unit") and isinstance(value, str):
                yield value
            else:
                yield from all_labels(value)
    elif isinstance(data, list):
        for value in data:
            yield from all_labels(value)


def size_of(kind, data):
    if kind == "units":
        return data["total"]
    if kind == "distribution":
        return (len(data["groups"]), sum(len(g["values"]) for g in data["groups"]) // 10)
    return len(data.get("points") or data.get("items") or data.get("values"))


class Fuzz(unittest.TestCase):
    def test_samples_from_seeds_0_to_29_pass_every_check(self):
        cases = sweep.cases([(seed, n) for seed in range(30) for n in range(10)], key=lambda c: c[0])
        for kind in KINDS:
            mod = load(kind)
            bad = []
            for seed, n in cases:
                data = mod.sample(random.Random(seed * 10 + n))
                found = [
                    *schema.validate_instance(data, mod.SCHEMA, {}),
                    *mod.check(data, "data"),
                    *spec.limit_problems("data", data, registry.limits_of(mod)),
                ]
                for point in ([], point_of(kind, data)):
                    scene = build(kind, data, point)
                    found += sc.problems(scene)
                    found += [t.text for t in texts(scene) if t.text.endswith("…")]
                if found:
                    bad.append(((kind, seed, n), found[:2]))
            with self.subTest(kind=kind):
                self.assertEqual(bad[:3], [])

    def test_no_geometry_problems_with_nothing_highlighted(self):
        for kind in KINDS:
            for i, data in enumerate(samples(kind, 40, seed=11)):
                with self.subTest(kind=kind, n=i):
                    self.assertEqual(sc.problems(build(kind, data)), [])

    def test_the_examples_have_no_problems(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.assertEqual(sc.problems(build(kind, DATA[kind], HIGHLIGHT[kind])), [])


def point_of(kind, data):
    """Name the first one or two things the point could be about, from the data."""
    if kind == "scatter":
        return [p["label"] for p in data["points"][:2]]
    if kind == "units":
        return [data["label"]]
    if kind == "distribution":
        return [data["groups"][0]["label"]]
    if kind == "quantile":
        return ["threshold"]
    return [i["label"] for i in data["items"][:2]]


class DrawingRules(unittest.TestCase):
    def scenes(self):
        for kind in KINDS:
            yield kind, build(kind, DATA[kind], HIGHLIGHT[kind])
            for data in samples(kind, 15, seed=3):
                yield kind, build(kind, data, point_of(kind, data))

    def test_svg_is_well_formed_with_the_label_and_the_frame(self):
        for kind in KINDS:
            mod = load(kind)
            svg = sc.to_svg(build(kind, DATA[kind]), "label here")
            root = ET.fromstring(svg)
            with self.subTest(kind=kind):
                self.assertEqual(root.get("aria-label"), "label here")
                x, y, w, h = map(float, root.get("viewBox").split())
                self.assertEqual((x, y, w), (0, 0, mod.SIZE[0]), "never narrower than the frame given")
                self.assertLessEqual(h, mod.SIZE[1], "the frame fits its content height")

    def test_terracotta_only_on_the_items_the_point_names(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.assertEqual(terracotta(build(kind, DATA[kind])), [], "nothing named: no terracotta")
                shapes = terracotta(build(kind, DATA[kind], HIGHLIGHT[kind]))
                self.assertTrue(shapes, "the named item gets terracotta")
                self.assertTrue(all(s.role == "point" for s in shapes), [s.role for s in shapes])

    def test_text_never_holds_an_arrow_glyph(self):
        for kind, scene in self.scenes():
            for t in texts(scene):
                with self.subTest(kind=kind, text=t.text):
                    self.assertFalse(set(t.text) & set(GLYPHS))

    def test_every_value_shape_carries_its_value(self):
        for kind in KINDS:
            scene = build(kind, DATA[kind], HIGHLIGHT[kind])
            valued = [s for s in scene.shapes if "data-value" in s.attrs]
            with self.subTest(kind=kind):
                self.assertTrue(valued)
                self.assertTrue(all(s.attrs["data-value"] for s in valued))
                svg = sc.to_svg(scene, "x")
                self.assertIn("data-value=", svg)

    def test_no_shape_is_closer_than_6_units_to_the_frame(self):
        for kind, scene in self.scenes():
            f = scene.frame
            for shape, b in scene.boxes():
                with self.subTest(kind=kind, shape=type(shape).__name__):
                    self.assertGreaterEqual(b.x, f.x + 6 - 1e-6)
                    self.assertGreaterEqual(b.y, f.y + 6 - 1e-6)
                    self.assertLessEqual(b.x + b.w, f.x + f.w - 6 + 1e-6)
                    self.assertLessEqual(b.y + b.h, f.y + f.h - 6 + 1e-6)

    def test_arrows_are_lines_with_arrowheads(self):
        scene = build("scatter", SCATTER)
        arrows = [s for s in scene.shapes if isinstance(s, (sc.Line, sc.Path)) and s.arrow]
        self.assertEqual(len(arrows), 2, "one arrow on each axis title")

    def test_axis_units_are_texts_with_the_axis_unit_role(self):
        want = {"scatter": 2, "units": 1, "distribution": 1, "quantile": 1, "quadrant": 2}
        for kind, n in want.items():
            scene = build(kind, DATA[kind])
            with self.subTest(kind=kind):
                self.assertEqual(len([t for t in texts(scene) if t.role == "axis-unit"]), n)

    def test_palette_names_only(self):
        for kind, scene in self.scenes():
            for s in scene.shapes:
                for attr in ("fill", "stroke"):
                    value = getattr(s, attr, None)
                    with self.subTest(kind=kind, attr=attr):
                        self.assertTrue(value is None or value in sc.PALETTE)
                        self.assertNotIn(value, ("muted_grey", "grey", "gray"))


class Scatter(unittest.TestCase):
    def test_tick_values_on_both_axes_and_units_named(self):
        scene = build("scatter", SCATTER, ["run 14"])
        words = [t.text for t in texts(scene)]
        numbers = [w for w in words if re.fullmatch(r"-?\d+(\.\d+)?", w)]
        self.assertGreaterEqual(len(numbers), 6, words)
        units = [t.text for t in texts(scene) if t.role == "axis-unit"]
        self.assertTrue(any("cost per run" in u and "$" in u for u in units), units)
        self.assertTrue(any("score" in u and "of 100" in u for u in units), units)

    def test_every_point_is_a_circle_at_its_value(self):
        scene = build("scatter", SCATTER)
        dots = [s for s in scene.shapes if isinstance(s, sc.Circle) and "data-value" in s.attrs]
        self.assertEqual(len(dots), 4)
        by_x = sorted(dots, key=lambda d: d.cx)
        self.assertEqual([d.attrs["data-value"].split(":")[0] for d in by_x], ["run 1", "run 14", "run 2", "run 15"])
        ys = {d.attrs["data-value"].split(":")[0]: d.cy for d in dots}
        self.assertLess(ys["run 14"], ys["run 2"])  # a higher score is higher up
        self.assertLess(ys["run 2"], ys["run 1"])

    def test_a_highlighted_point_is_ringed_and_labelled_beside_it(self):
        scene = build("scatter", SCATTER, ["run 14"])
        ring = [s for s in scene.shapes if isinstance(s, sc.Circle) and s.stroke == "highlight"]
        self.assertEqual(len(ring), 1)
        label = [t for t in texts(scene) if t.text == "run 14"]
        self.assertEqual(len(label), 1)
        box = sc.shape_box(label[0])
        self.assertLess(abs((box.y + box.h / 2) - ring[0].cy), 12)
        self.assertTrue(box.x > ring[0].cx or box.x + box.w < ring[0].cx)
        self.assertEqual([t.text for t in texts(scene) if t.text.startswith("run ") and t.text != "run 14"], [])

    def test_a_highlight_can_name_a_point_by_id(self):
        data = {**SCATTER, "points": [{**SCATTER["points"][0], "id": "p1"}, *SCATTER["points"][1:]]}
        scene = build("scatter", data, ["p1"])
        self.assertEqual(len([s for s in scene.shapes if s.__class__ is sc.Circle and s.stroke == "highlight"]), 1)

    def test_check_refuses_what_the_drawing_cannot_place(self):
        mod = load("scatter")
        bad = {**SCATTER, "points": [*SCATTER["points"], {"label": "run 1", "x": 1, "y": 1}]}
        self.assertTrue(any("run 1" in p.reason for p in mod.check(bad, "data")), "duplicate label")
        bad = {**SCATTER, "x": {**SCATTER["x"], "min": 0.5, "max": 1}}
        problems = mod.check(bad, "data")
        self.assertTrue(any(p.path.startswith("points[0]") for p in problems), problems)
        bad = {**SCATTER, "x": {**SCATTER["x"], "min": 1, "max": 1}}
        self.assertTrue(mod.check(bad, "data"))
        bad = {**SCATTER, "points": [{"label": "a", "x": float("inf"), "y": 1}]}
        self.assertTrue(mod.check(bad, "data"))
        self.assertTrue(all(isinstance(p.path, str) and p.reason for p in problems))

    def test_text_lists_every_point_with_both_values(self):
        lines = load("scatter").text(SCATTER, 80, False)
        joined = "\n".join(lines)
        for p in SCATTER["points"]:
            self.assertIn(p["label"], joined)
        self.assertIn("cost per run", joined)


class Units(unittest.TestCase):
    def test_one_round_mark_per_unit_and_the_legend_uses_the_same_marks(self):
        scene = build("units", UNITS)
        marks = [s for s in scene.shapes if isinstance(s, sc.Mark)]
        grid = [m for m in marks if "data-value" in m.attrs]
        self.assertEqual(len(grid), 15)
        self.assertEqual(sorted({m.mark for m in grid}), ["no", "yes"])
        self.assertEqual(len([m for m in grid if m.mark == "no"]), 7)
        legend = [m for m in marks if "data-value" not in m.attrs]
        self.assertEqual(sorted(m.mark for m in legend), ["no", "yes"])
        words = [t.text for t in texts(scene)]
        self.assertIn("fail (7)", words)
        self.assertIn("pass (8)", words)

    def test_the_counted_marks_come_first_and_the_mark_can_be_yes(self):
        data = {**UNITS, "mark": "yes", "count": 3, "total": 10}
        scene = build("units", data)
        grid = [m for m in scene.shapes if isinstance(m, sc.Mark) and "data-value" in m.attrs]
        self.assertEqual([m.mark for m in grid], ["yes"] * 3 + ["no"] * 7)

    def test_the_unit_text_says_what_one_mark_counts(self):
        scene = build("units", UNITS)
        unit = [t.text for t in texts(scene) if t.role == "axis-unit"]
        self.assertEqual(len(unit), 1)
        self.assertIn("case", unit[0])

    def test_a_highlight_rings_the_marks_of_that_part(self):
        scene = build("units", UNITS, ["fail"])
        rings = [s for s in scene.shapes if isinstance(s, sc.Circle) and s.stroke == "highlight"]
        self.assertEqual(len(rings), 7)
        scene = build("units", UNITS, ["pass"])
        self.assertEqual(len([s for s in scene.shapes if isinstance(s, sc.Circle) and s.stroke == "highlight"]), 8)

    def test_marks_do_not_overlap(self):
        for total in (1, 2, 9, 40, 100):
            data = {**UNITS, "total": total, "count": total // 2}
            marks = [m for m in build("units", data).shapes if isinstance(m, sc.Mark) and "data-value" in m.attrs]
            self.assertEqual(len(marks), total)
            for i, a in enumerate(marks):
                for b in marks[i + 1 :]:
                    self.assertGreaterEqual(((a.cx - b.cx) ** 2 + (a.cy - b.cy) ** 2) ** 0.5, a.r + b.r)

    def test_check_refuses_a_count_above_the_total(self):
        mod = load("units")
        self.assertTrue(mod.check({**UNITS, "count": 16}, "data"))
        self.assertTrue(mod.check({**UNITS, "total": 101, "count": 1}, "data"))
        self.assertTrue(mod.check({**UNITS, "label": "x", "rest_label": "x"}, "data"))
        self.assertEqual(mod.check(UNITS, "data"), [])


class Distribution(unittest.TestCase):
    def test_a_box_per_group_from_the_quartiles_and_n_per_group(self):
        scene = build("distribution", DIST)
        boxes = [s for s in scene.shapes if isinstance(s, sc.Rect) and "data-box" in s.attrs]
        self.assertEqual(len(boxes), 2)
        words = " ".join(t.text for t in texts(scene))
        self.assertIn("n = 13", words)
        self.assertIn("n = 11", words)
        self.assertIn("median 14", words)

    def test_the_median_is_drawn_after_the_dots_of_its_group(self):
        scene = build("distribution", DIST)
        order = scene.shapes
        medians = [(i, s.attrs["data-median"]) for i, s in enumerate(order) if "data-median" in s.attrs]
        self.assertEqual(len(medians), 2)
        for i, label in medians:
            own = [
                j
                for j, s in enumerate(order)
                if isinstance(s, sc.Circle) and s.attrs["data-value"].startswith(label + ":")
            ]
            self.assertTrue(own and max(own) < i, f"the median of {label} comes after its dots")

    def test_dots_sit_at_their_values_on_a_shared_scale(self):
        scene = build("distribution", DIST)
        dots = [s for s in scene.shapes if isinstance(s, sc.Circle)]
        self.assertEqual(len(dots), 13 + 11)
        x_of = {}
        for d in dots:
            x_of.setdefault(float(d.attrs["data-value"].split(": ")[-1].split()[0]), set()).add(round(d.cx, 3))
        self.assertTrue(all(len(v) == 1 for v in x_of.values()), "one x per value, shared by both groups")

    def test_a_key_in_one_line_and_the_unit(self):
        scene = build("distribution", DIST)
        key = [t for t in texts(scene) if "median" in t.text and "box" in t.text]
        self.assertEqual(len(key), 1)
        self.assertIn("minutes", [t.text for t in texts(scene) if t.role == "axis-unit"])
        ticks = [t.text for t in texts(scene) if re.fullmatch(r"\d+", t.text)]
        self.assertGreaterEqual(len(ticks), 3)

    def test_a_single_value_and_a_flat_group_still_draw(self):
        for groups in ([{"label": "a", "values": [5]}], [{"label": "a", "values": [3, 3, 3, 3]}]):
            scene = build("distribution", {"unit": "x", "groups": groups})
            self.assertEqual(sc.problems(scene), [])

    def test_check_refuses_duplicate_group_labels_and_non_numbers(self):
        mod = load("distribution")
        dup = {**DIST, "groups": [DIST["groups"][0], DIST["groups"][0]]}
        self.assertTrue(mod.check(dup, "data"))
        self.assertTrue(mod.check({**DIST, "groups": [{"label": "a", "values": [1, float("nan")]}]}, "data"))


class Quantile(unittest.TestCase):
    def dots(self, data=QUANT):
        return [s for s in build("quantile", data).shapes if isinstance(s, sc.Circle) and "data-value" in s.attrs]

    def test_one_dot_per_value_and_filled_past_the_threshold(self):
        dots = self.dots()
        self.assertEqual(len(dots), 20)
        filled = [d for d in dots if d.fill == "series-1"]
        self.assertEqual(len(filled), 4)
        self.assertTrue(all(float(d.attrs["data-value"].split()[1]) > 18 for d in filled))

    def test_dots_never_overlap(self):
        for data in [QUANT, *samples("quantile", 60, seed=5)]:
            dots = self.dots(data)
            for i, a in enumerate(dots):
                for b in dots[i + 1 :]:
                    self.assertGreaterEqual(((a.cx - b.cx) ** 2 + (a.cy - b.cy) ** 2) ** 0.5, a.r + b.r)

    def test_the_threshold_line_names_its_value_and_the_unit_is_on_the_axis(self):
        scene = build("quantile", QUANT, ["threshold"])
        words = [t.text for t in texts(scene)]
        self.assertIn("18 min", words)
        lines = [s for s in scene.shapes if isinstance(s, sc.Line) and s.dash and "data-threshold" in s.attrs]
        self.assertTrue(lines)
        self.assertEqual(len({round(s.x1, 3) for s in lines}), 1)
        self.assertEqual([t.text for t in texts(scene) if t.role == "axis-unit"], ["minutes"])
        self.assertTrue(any("1 of 20" in w for w in words), words)

    def test_the_threshold_sits_between_the_dots_on_the_scale(self):
        scene = build("quantile", QUANT)
        line_x = next(s.x1 for s in scene.shapes if isinstance(s, sc.Line) and "data-threshold" in s.attrs)
        dots = self.dots()
        left = max(d.cx for d in dots if float(d.attrs["data-value"].split()[1]) <= 18)
        right = min(d.cx for d in dots if float(d.attrs["data-value"].split()[1]) > 18)
        self.assertTrue(left < line_x < right)

    def test_check_refuses_values_that_cannot_be_placed_without_overlap(self):
        mod = load("quantile")
        piled = {**QUANT, "values": [10.0] * 40}
        self.assertTrue(mod.check(piled, "data"))
        self.assertEqual(mod.check(QUANT, "data"), [])
        self.assertTrue(mod.check({**QUANT, "values": [1]}, "data"), "one value is no spread of outcomes")


class Quadrant(unittest.TestCase):
    def items(self, data=QUAD, point=()):
        scene = build("quadrant", data, point)
        return scene, [s for s in scene.shapes if isinstance(s, sc.Circle) and "data-value" in s.attrs]

    def test_both_axes_are_titled_outside_the_frame_with_low_and_high_at_their_ends(self):
        scene, _ = self.items()
        plot = next(s for s in scene.shapes if isinstance(s, sc.Rect) and s.role == "plot")
        words = {t.text: t for t in texts(scene)}
        for word in ("effort", "value", "cheap", "costly", "small", "large"):
            self.assertIn(word, words)
        eff, value = sc.shape_box(words["effort"]), sc.shape_box(words["value"])
        self.assertGreater(eff.y, plot.y + plot.h)
        self.assertLess(value.x + value.w, plot.x)
        lo, hi = sc.shape_box(words["cheap"]), sc.shape_box(words["costly"])
        self.assertLess(lo.x, eff.x)
        self.assertGreater(hi.x, eff.x + eff.w)
        small, large = sc.shape_box(words["small"]), sc.shape_box(words["large"])
        self.assertGreater(small.y, large.y)

    def test_dashed_median_lines_are_explained_in_a_caption(self):
        scene, _ = self.items()
        dashed = [s for s in scene.shapes if isinstance(s, sc.Line) and s.dash]
        self.assertEqual(len(dashed), 2)
        self.assertTrue(any("dashed" in t.text and "middle" in t.text for t in texts(scene)))
        self.assertTrue(all(s.role == "grid" for s in dashed), "split lines are background")

    def test_no_item_sits_on_a_split_line_and_a_nudge_is_stated(self):
        data = {
            **QUAD,
            "items": [
                {"label": "on x", "x": 0.5, "y": 0.8},
                {"label": "on y", "x": 0.2, "y": 0.51},
                {"label": "near", "x": 0.48, "y": 0.2},
                {"label": "free", "x": 0.9, "y": 0.9},
            ],
        }
        scene, dots = self.items(data)
        lines = [s for s in scene.shapes if isinstance(s, sc.Line) and s.dash]
        vertical = next(s.x1 for s in lines if s.x1 == s.x2)
        horizontal = next(s.y1 for s in lines if s.y1 == s.y2)
        by = {d.attrs["data-value"].split(":")[0]: d for d in dots}
        self.assertGreater(abs(by["on x"].cx - vertical), by["on x"].r)
        self.assertGreater(abs(by["on y"].cy - horizontal), by["on y"].r)
        self.assertGreater(abs(by["near"].cx - vertical), by["near"].r)
        self.assertIn("data-nudged", by["on x"].attrs)
        self.assertIn("data-nudged", by["on y"].attrs)
        self.assertNotIn("data-nudged", by["free"].attrs)
        for d in dots:
            note = d.attrs.get("data-nudged")
            if note:
                self.assertTrue(re.search(r"0\.0[0-3]", note), note)

    def test_a_nudge_moves_an_item_by_at_most_0_03(self):
        mod = load("quadrant")
        for v in (0.47, 0.49, 0.5, 0.51, 0.529, 0.6):
            moved = mod.nudged(v)
            self.assertLessEqual(abs(moved - v), 0.03 + 1e-9)
            self.assertGreaterEqual(abs(moved - 0.5), 0.03 - 1e-9)

    def test_labels_never_overlap_each_other(self):
        for data in samples("quadrant", 100, seed=9):
            scene = build("quadrant", data)
            boxes = [sc.shape_box(t) for t in texts(scene)]
            for i, a in enumerate(boxes):
                for b in boxes[i + 1 :]:
                    gap = max(a.x - (b.x + b.w), b.x - (a.x + a.w), a.y - (b.y + b.h), b.y - (a.y + a.h))
                    self.assertGreaterEqual(gap, 3.99)

    def test_a_highlight_gets_a_terracotta_outline_and_corner_names_are_optional(self):
        scene, dots = self.items(QUAD, ["Pinch zoom"])
        outlined = [d for d in dots if d.stroke == "highlight"]
        self.assertEqual([d.attrs["data-value"].split(":")[0] for d in outlined], ["Pinch zoom"])
        self.assertTrue(any(t.text == "Quick wins" for t in texts(scene)))
        bare = {k: v for k, v in QUAD.items() if k != "corners"}
        self.assertFalse(any("quick" in t.text.lower() for t in texts(build("quadrant", bare))))

    def test_check_refuses_values_off_the_scale_duplicates_and_stacked_items(self):
        mod = load("quadrant")
        item = {"label": "a", "x": 0.3, "y": 0.3}
        self.assertTrue(mod.check({**QUAD, "items": [item, {**item}]}, "data"), "duplicate label")
        self.assertTrue(mod.check({**QUAD, "items": [item, {"label": "b", "x": 0.31, "y": 0.31}]}, "data"), "stacked")
        self.assertTrue(mod.check({**QUAD, "items": [{**item, "x": 1.2}]}, "data"), "off the scale")
        self.assertEqual(mod.check(QUAD, "data"), [])


class Fixes(unittest.TestCase):
    def test_a_label_is_never_cut_and_unplaceable_labels_are_refused_by_check(self):
        mod = load("quadrant")
        crowded = {
            **QUAD,
            "items": [{"label": "W" * 20 + f" {i}", "x": 0.1 + 0.07 * i, "y": 0.1 + 0.07 * i} for i in range(12)],
        }
        problems = mod.check(crowded, "data")
        self.assertTrue(problems)
        self.assertEqual(problems[0].path, "items")
        self.assertIn("fewer items, shorter labels, or items further apart", problems[0].allowed)
        scene = build("quadrant", crowded)
        self.assertFalse([t for t in texts(scene) if t.text.endswith("…")])

    def test_check_paths_never_carry_the_where_prefix(self):
        bad = {**SCATTER, "points": [*SCATTER["points"], {"label": "run 1", "x": 1, "y": 1}]}
        for problem in load("scatter").check(bad, "components[0].data"):
            self.assertFalse(problem.path.startswith("components"))

    def test_an_item_whose_id_equals_its_label_is_accepted(self):
        scatter = {**SCATTER, "points": [{**p, "id": p["label"]} for p in SCATTER["points"]]}
        self.assertEqual(load("scatter").check(scatter, "data"), [])
        quad = {**QUAD, "items": [{**i, "id": i["label"]} for i in QUAD["items"]]}
        self.assertEqual(load("quadrant").check(quad, "data"), [])

    def test_the_quantile_line_is_named_by_its_label_or_its_value_too(self):
        for name in ("threshold", "18 min", "18"):
            self.assertTrue(terracotta(build("quantile", QUANT, [name])), name)
        self.assertFalse(terracotta(build("quantile", QUANT, ["other"])))

    def test_distribution_dots_fill_from_the_box_centre_outwards(self):
        scene = build("distribution", {"unit": "x", "groups": [{"label": "a", "values": [5, 5, 5]}]})
        box = next(s for s in scene.shapes if isinstance(s, sc.Rect) and "data-box" in s.attrs)
        ys = [s.cy for s in scene.shapes if isinstance(s, sc.Circle)]
        self.assertAlmostEqual(ys[0], box.y + box.h / 2)
        self.assertEqual(len(set(round(y, 3) for y in ys)), 3)

    def test_corner_names_keep_sentence_case_and_large_numbers_have_no_separators(self):
        words = [t.text for t in texts(build("quadrant", QUAD))]
        self.assertIn("Quick wins", words)
        big = {**SCATTER, "points": [{"label": "a", "x": 1234567, "y": 1}, {"label": "b", "x": 2000000, "y": 5}]}
        ticks = [t.text for t in texts(build("scatter", big)) if t.text[0].isdigit()]
        self.assertTrue(any(len(t) >= 7 for t in ticks), ticks)
        self.assertFalse([t for t in ticks if "," in t])

    def test_the_frame_fits_the_content_height(self):
        one = build("distribution", {"unit": "x", "groups": [{"label": "a", "values": [1, 2, 3]}]})
        self.assertLess(one.frame.h, load("distribution").SIZE[1])
        few = build("units", {**UNITS, "total": 3, "count": 1})
        self.assertLess(few.frame.h, load("units").SIZE[1])
        self.assertEqual(few.frame.w, load("units").SIZE[0])


class Plausible(unittest.TestCase):
    """Ordinary labels, titles and units are accepted at their ordinary length."""

    def test_ordinary_text_passes_check_and_draws_cleanly(self):
        cases = {
            "quadrant": {
                "x": {"label": "Implementation effort", "low": "cheap", "high": "costly"},
                "y": {"label": "Customer value", "low": "small", "high": "large"},
                "items": [
                    {"label": "Weekly active users digest", "x": 0.2, "y": 0.8},
                    {"label": "Enterprise onboarding flow", "x": 0.7, "y": 0.3},
                ],
                "corners": {"top_left": "Thankless tasks", "bottom_right": "Quick wins"},
            },
            "units": {
                **UNITS,
                "unit": "minutes per task",
                "label": "Enterprise customers",
                "rest_label": "Completed onboarding",
            },
            "distribution": {
                "unit": "minutes per task",
                "groups": [
                    {"label": "Enterprise onboarding flow", "values": [3, 4, 5, 9]},
                    {"label": "Enterprise customers", "values": [4, 6, 8]},
                ],
            },
            "quantile": {**QUANT, "unit": "USD per run", "threshold": {"value": 18, "label": "Service level target"}},
            "scatter": {
                "x": {"label": "Implementation effort", "unit": "minutes per task"},
                "y": {"label": "Customer value", "unit": "USD per run"},
                "points": [
                    {"label": "Enterprise customers", "x": 1, "y": 2},
                    {"label": "Completed onboarding", "x": 3, "y": 5},
                ],
            },
        }
        for kind, data in cases.items():
            mod = load(kind)
            with self.subTest(kind=kind):
                self.assertEqual(schema.validate_instance(data, mod.SCHEMA, {}), [])
                self.assertEqual(mod.check(data, "data"), [])
                names = [t for t in all_labels(data)]
                self.assertEqual(sc.problems(build(kind, data, names[:1])), [])

    def test_text_too_wide_for_its_place_is_refused_with_how_much_shorter(self):
        data = {**UNITS, "label": "W" * 30}
        problems = load("units").check({**data, "unit": "W" * 20}, "data")
        self.assertTrue(problems)
        self.assertTrue(all(p.allowed and "shorten it by about" in p.allowed for p in problems), problems)

    def test_a_quadrant_label_sits_next_to_its_own_dot(self):
        quads = [d for d in samples("quadrant", 300, seed=0) if len(d["items"]) == 12]
        self.assertTrue(quads)
        for data in quads[:20]:
            scene = build("quadrant", data)
            dots = [s for s in scene.shapes if isinstance(s, sc.Circle) and "data-value" in s.attrs]
            for label in [t for t in texts(scene) if t.role == "label"]:
                box = sc.shape_box(label)

                def near(d, box=box):
                    return (
                        max(box.x - d.cx, 0, d.cx - box.x - box.w) ** 2
                        + max(box.y - d.cy, 0, d.cy - box.y - box.h) ** 2
                    )

                nearest = min(dots, key=near)
                self.assertTrue(nearest.attrs["data-value"].startswith(label.text + ":"), label.text)


class Texts(unittest.TestCase):
    def test_every_kind_has_a_text_equivalent_in_plain_and_markdown(self):
        for kind in KINDS:
            mod = load(kind)
            for markdown in (False, True):
                with self.subTest(kind=kind, markdown=markdown):
                    lines = mod.text(DATA[kind], 80, markdown)
                    self.assertTrue(lines and all(isinstance(line, str) for line in lines))
                    if not markdown:
                        self.assertTrue(all(len(line) <= 80 for line in lines), max(map(len, lines)))

    def test_texts_carry_the_values(self):
        self.assertIn("7", " ".join(load("units").text(UNITS, 80, False)))
        self.assertIn("18", " ".join(load("quantile").text(QUANT, 80, False)))
        self.assertIn("Pinch zoom", " ".join(load("quadrant").text(QUAD, 80, False)))
        self.assertIn("v2", " ".join(load("distribution").text(DIST, 80, False)))


class AuditFindings(unittest.TestCase):
    def test_table_writes_every_digit_and_names_rows_by_that_text_S8(self):
        mod = importlib.import_module("better_ai.show.components.table")
        data = {
            "columns": [{"label": "id"}, {"label": "n", "numeric": True}],
            "rows": [[1234567, 12345678], [1234568, -1.5]],
        }
        self.assertEqual(mod.check(data, "data"), [])
        said = " ".join(mod.text(data, 80, False))
        self.assertIn("12345678", said)
        self.assertIn("−1.5", said)
        self.assertEqual(mod.highlights(data)[:2], ["1234567", "1234567 / n"])
        scene = mod.scene(data, sc.Box(0, 0, *mod.SIZE), ["1234568"])
        self.assertTrue(terracotta(scene))

    def test_a_highlighted_scatter_point_with_no_place_for_its_name_is_refused_S15(self):
        crowd = [{"label": f"neighbour {i}", "x": 0.5 + i % 5 * 0.004, "y": 0.5 + i // 5 * 0.01} for i in range(25)]
        data = {
            "x": {"label": "a", "unit": "u", "min": 0, "max": 1},
            "y": {"label": "b", "unit": "u", "min": 0, "max": 1},
            "points": [*crowd, {"label": "the one it is about", "x": 0.508, "y": 0.52}],
        }
        record = {
            "type": "canvas", "at": "2026-11-28T10:00:00Z", "by": "t", "format": 1, "title": "t", "subtitle": "q",
            "lang": "en", "groups": [{"id": "g", "title": "G"}], "links": [],
            "components": [{"id": "c", "group": "g", "kind": "scatter", "point": "p", "source": "s", "data": data,
                            "highlight": ["the one it is about"]}],
        }  # fmt: skip
        found = spec.problems(record, [])
        self.assertTrue(any("'the one it is about'" in message for _, message in found), found)

    def test_equal_distribution_values_are_said_to_overlap_S49(self):
        apart = build("distribution", {"unit": "u", "groups": [{"label": "g", "values": [1, 5, 9]}]})
        same = build("distribution", {"unit": "u", "groups": [{"label": "g", "values": [1] * 20 + [9]}]})
        self.assertNotIn("overlap", " ".join(t.text for t in texts(apart)))
        self.assertIn("overlap", " ".join(t.text for t in texts(same)))

    def test_scatter_text_names_the_whole_axis_S63(self):
        data = {**SCATTER, "x": {"label": "cost (all in) per run", "unit": "$"}}
        said = " ".join(load("scatter").text(data, 200, False))
        self.assertIn("run 1: cost (all in) per run 0.1, score 42", said)

    def test_an_extreme_value_is_refused_by_field_S17(self):
        big = 1.7e18
        cases = {
            "scatter": ({**SCATTER, "points": [{"label": "a", "x": big, "y": 1}]}, "points[0].x"),
            "distribution": ({"unit": "u", "groups": [{"label": "g", "values": [1e17]}]}, "groups[0].values[0]"),
            "quantile": ({"unit": "u", "values": [1, 2], "threshold": {"value": big}}, "threshold.value"),
        }
        for kind, (data, path) in cases.items():
            with self.subTest(kind=kind):
                self.assertEqual([p.path for p in load(kind).check(data, "data")][:1], [path])


if __name__ == "__main__":
    unittest.main()
