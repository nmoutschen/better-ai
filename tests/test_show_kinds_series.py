"""Tests for the show-better kinds that draw numbers over items or time: bars, dotplot, slope, line and multiples.

Each kind is a module in `better_ai.show.components` with KIND, NAME, TASK, SIZE, LIMITS, SCHEMA, `check`, `scene`,
`text` and `sample` (see .architect/show-better-canvas/interfaces.md). What is tested, for every kind:

- the drawing rules (S8): palette colours only, data fills from umber, sand, linen and moss-dark, terracotta only on
  the items the point names (role "point"), a text naming the unit on every axis (role "axis-unit") beside tick values,
  no arrow glyph in any text, every value shape carrying `data-value`, and `scene.problems` empty (text within 4 units
  of text, a line through a box or text, a shape closer than 6 units to the frame);
- the text equivalent and the refusals of `check`;
- 200 random samples from a fixed seed: the sample is valid, inside LIMITS, and its scene has no problem.

Bars also have their own requirement (S10): segments with their values, the total at the bar's end, a note per bar and
a pending item as a short dashed bar marked pending, never as zero.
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

from better_ai.show import registry, spec  # noqa: E402
from better_ai.show import scene as sc  # noqa: E402

KINDS = ("bars", "dotplot", "slope", "line", "multiples")
SEED = 20261128
SAMPLES = 300
DATA_FILLS = {
    None,
    "series-1",
    "series-2",
    "series-3",
    "series-4",
    "border",
    "surface",
    "background",
    "on-primary",
    "ink",
    "heading",
    "muted",
    "rule",
    "highlight",
}
ARROW_GLYPHS = "→←↑↓⇒⇐↗↘➔➜"


def module(kind):
    return importlib.import_module(f"better_ai.show.components.{kind}")


EXAMPLES = {
    "bars": {
        "unit": "findings",
        "categories": ["severe", "moderate", "minor"],
        "items": [
            {"id": "r1", "label": "Round 1", "segments": [3, 6, 5], "note": "mostly missing error states"},
            {"id": "r2", "label": "Round 2", "segments": [1, 4, 4], "note": "labels and keyboard order"},
            {"id": "r3", "label": "Round 3", "segments": [0, 2, 4], "note": "wording and small layout"},
            {"id": "r4", "label": "Round 4", "value": None, "note": "running now"},
        ],
        "change": {"from": "r1", "to": "r3"},
    },
    "dotplot": {
        "unit": "minutes",
        "items": [
            {"id": "research", "label": "research-better", "value": 31},
            {"label": "code-better", "value": 22},
            {"label": "design-better", "value": 14},
            {"label": "write-better", "value": 6},
            {"label": "ask-better", "value": 4},
        ],
    },
    "slope": {
        "metric": "pass rate",
        "unit": "%",
        "from": "Before",
        "to": "After",
        "items": [
            {"label": "design-better", "before": 58, "after": 81},
            {"label": "code-better", "before": 64, "after": 79},
            {"label": "write-better", "before": 71, "after": 74},
            {"label": "ask-better", "before": 66, "after": 69},
            {"id": "research", "label": "research-better", "before": 62, "after": 55},
        ],
    },
    "line": {
        "unit": "runs",
        "x_name": "week",
        "x": [f"{i}" for i in range(1, 13)],
        "series": [{"id": "runs", "label": "Weekly runs", "values": [20, 24, 23, 30, 34, 33, 41, 52, 50, 58, 61, 66]}],
        "notes": [
            {"line": "runs", "at": "7", "text": "eval cases added"},
            {"line": "runs", "at": "12", "text": "66 runs"},
        ],
    },
    "multiples": {
        "metric": "pass rate",
        "unit": "%",
        "x": ["v1", "v2", "v3", "v4", "v5", "v6"],
        "series": [
            {"label": "design-better", "values": [52, 58, 66, 72, 78, 81]},
            {"label": "code-better", "values": [60, 64, 70, 73, 77, 79]},
            {"id": "write", "label": "write-better", "values": [61, 70, 74, 74, 74, 74]},
            {"label": "research-better", "values": [40, 48, 55, 60, 66, 70]},
        ],
    },
}
POINTS = {
    "bars": ["r1", "r3"],
    "dotplot": ["research"],
    "slope": ["research"],
    "line": ["runs"],
    "multiples": ["write"],
}


def frame_of(mod, k=1.0):
    return sc.Box(0, 0, mod.SIZE[0] * k, mod.SIZE[1] * k)


def texts(scene):
    return [s for s in scene.shapes if isinstance(s, sc.Text)]


def words(scene):
    return [s.text for s in texts(scene)]


def with_(data, **changes):
    out = dict(data)
    out.update(changes)
    return out


class Api(unittest.TestCase):
    def test_every_kind_has_the_component_module_api(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                mod = module(kind)
                self.assertEqual(mod.KIND, kind)
                for name in ("NAME", "TASK", "SIZE", "LIMITS", "SCHEMA", "check", "scene", "text", "sample"):
                    self.assertTrue(hasattr(mod, name), name)
                self.assertEqual(len(mod.SIZE), 2)
                self.assertIs(mod.SCHEMA.get("additionalProperties"), False)
                self.assertIn("items" if kind in ("bars", "dotplot", "slope") else "series", mod.LIMITS)
                self.assertIn("label", mod.LIMITS)

    def test_the_example_data_is_valid(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.assertEqual(module(kind).check(EXAMPLES[kind], "data"), [])

    def test_no_data_field_holds_a_position_or_svg(self):
        banned = {"x", "y", "w", "h", "width", "height", "top", "left", "svg"}
        for kind in KINDS:
            props = set(module(kind).SCHEMA["properties"])
            allowed = {"x", "x_name"} if kind in ("line", "multiples") else set()
            self.assertEqual((props & banned) - allowed, set(), kind)


class Drawing(unittest.TestCase):
    def scenes(self):
        for kind in KINDS:
            mod = module(kind)
            for k in (1.0, 0.8):
                yield kind, k, mod.scene(EXAMPLES[kind], frame_of(mod, k), POINTS[kind])

    def test_no_geometry_problem(self):
        for kind, k, s in self.scenes():
            with self.subTest(kind=kind, frame=k):
                self.assertEqual(sc.problems(s), [])

    def test_the_svg_is_well_formed_and_named(self):
        for kind, k, s in self.scenes():
            with self.subTest(kind=kind, frame=k):
                root = ET.fromstring(sc.to_svg(s, "label"))
                self.assertEqual(root.get("role"), "img")

    def test_fills_are_the_data_palette_and_no_arrow_glyph_is_drawn(self):
        for kind, _, s in self.scenes():
            with self.subTest(kind=kind):
                for shape in s.shapes:
                    if isinstance(shape, (sc.Rect, sc.Circle)):
                        self.assertIn(shape.fill, DATA_FILLS)
                for t in words(s):
                    self.assertFalse(any(g in t for g in ARROW_GLYPHS), t)

    def test_terracotta_marks_only_what_the_point_names(self):
        for kind in KINDS:
            mod = module(kind)
            with self.subTest(kind=kind):
                plain = mod.scene(EXAMPLES[kind], frame_of(mod), [])
                self.assertEqual(self.terracotta(plain), [])
                marked = mod.scene(EXAMPLES[kind], frame_of(mod), POINTS[kind])
                found = self.terracotta(marked)
                self.assertTrue(found)
                self.assertTrue(all(s.role == "point" for s in found))

    @staticmethod
    def terracotta(scene):
        out = []
        for s in scene.shapes:
            colours = [getattr(s, a, None) for a in ("fill", "stroke")]
            if "highlight" in colours:
                out.append(s)
        return out

    def test_every_axis_has_tick_values_and_a_unit_text(self):
        for kind in KINDS:
            mod = module(kind)
            with self.subTest(kind=kind):
                s = mod.scene(EXAMPLES[kind], frame_of(mod), [])
                units = [t.text for t in texts(s) if t.role == "axis-unit"]
                self.assertTrue(units)
                if kind == "line":
                    self.assertIn("runs", units)
                    self.assertIn("week", units)
                elif kind == "slope":
                    self.assertTrue(any("pass rate" in u and "%" in u for u in units), units)
                elif kind == "multiples":
                    self.assertEqual(len(units), 1, "the metric is named once")
                    self.assertTrue("pass rate" in units[0] and "%" in units[0])
                else:
                    self.assertIn(EXAMPLES[kind]["unit"], units)
                if kind != "slope":
                    ticks = [t for t in texts(s) if t.role == "tick"]
                    self.assertGreaterEqual(len(ticks), 3)
                    for t in ticks:
                        float(t.text.replace("−", "-"))

    def test_value_shapes_carry_their_value(self):
        for kind in KINDS:
            mod = module(kind)
            with self.subTest(kind=kind):
                s = mod.scene(EXAMPLES[kind], frame_of(mod), [])
                values = [sh for sh in s.shapes if "data-value" in sh.attrs]
                self.assertGreaterEqual(len(values), 5 if kind != "bars" else 4)
                self.assertTrue(all(sh.role in ("value", "point") for sh in values))


class Growth(unittest.TestCase):
    def test_a_scene_never_shrinks_and_its_frame_grows_to_fit_the_data(self):
        for kind in KINDS:
            mod = module(kind)
            key = "items" if kind in ("bars", "dotplot", "slope") else "series"
            rng = random.Random(SEED)
            biggest = None
            for _ in range(300):
                data = mod.sample(rng)
                if biggest is None or len(data[key]) > len(biggest[key]):
                    biggest = data
            self.assertEqual(len(biggest[key]), mod.LIMITS[key], f"{kind}: sample reaches its limit")
            given = frame_of(mod)
            s = mod.scene(biggest, given, [])
            self.assertGreaterEqual(s.frame.w, given.w)
            self.assertEqual(sc.problems(s), [], kind)
            for t in texts(s):
                self.assertGreaterEqual(t.size, 12, f"{kind}: nothing is scaled down")

    def test_a_narrower_frame_grows_in_width(self):
        for kind in KINDS:
            mod = module(kind)
            s = mod.scene(EXAMPLES[kind], sc.Box(0, 0, 300, 300), [])
            self.assertGreaterEqual(s.frame.w, 300)
            self.assertEqual(sc.problems(s), [], kind)


class Bars(unittest.TestCase):
    mod = None

    @classmethod
    def setUpClass(cls):
        cls.mod = module("bars")

    def draw(self, data=None, point=None):
        data = data or EXAMPLES["bars"]
        return self.mod.scene(data, frame_of(self.mod), point if point is not None else [])

    def values(self, s, v):
        return [sh for sh in s.shapes if sh.attrs.get("data-value") == v]

    def test_segments_carry_their_values_and_the_totals_end_the_bars(self):
        s = self.draw()
        names = words(s)
        for v in ("3", "6", "5", "4", "2"):
            self.assertIn(v, names)
        for total in ("14", "9", "6"):
            self.assertIn(total, names)
        rects = [
            sh for sh in s.shapes if isinstance(sh, sc.Rect) and sh.attrs.get("data-value") == "Round 1, moderate: 6"
        ]
        self.assertTrue(rects)
        end = max(r.x + r.w for r in rects)
        total_text = [t for t in texts(s) if t.text == "14"][0]
        self.assertGreater(total_text.x, end - 1)

    def test_the_legend_lists_the_categories_in_order(self):
        s = self.draw()
        legend = [t.text for t in texts(s) if t.text in ("severe", "moderate", "minor")]
        self.assertEqual(legend, ["severe", "moderate", "minor"])

    def test_each_bar_has_its_note_under_it(self):
        s = self.draw()
        names = words(s)
        for note in ("mostly missing error states", "labels and keyboard order", "running now"):
            self.assertIn(note, names)
        note = [t for t in texts(s) if t.text == "labels and keyboard order"][0]
        bar = [
            sh for sh in s.shapes if isinstance(sh, sc.Rect) and sh.attrs.get("data-value") == "Round 2, moderate: 4"
        ][0]
        self.assertGreater(note.y - 13 * 0.8, bar.y + bar.h - 1)

    def test_a_pending_item_is_a_short_dashed_bar_marked_pending_never_zero(self):
        s = self.draw()
        pending = [
            sh for sh in s.shapes if isinstance(sh, sc.Rect) and sh.attrs.get("data-value") == "Round 4: pending"
        ]
        self.assertEqual(len(pending), 1)
        self.assertTrue(pending[0].dash)
        self.assertGreater(pending[0].w, 10)
        longest = max(sh.w for sh in s.shapes if isinstance(sh, sc.Rect) and sh.role == "value" and not sh.dash)
        self.assertLess(pending[0].w, 2 * longest)
        self.assertIn("pending", words(s))
        self.assertEqual(self.values(s, "0"), [], "pending is not zero")

    def test_a_zero_baseline_and_a_value_axis_with_its_unit(self):
        s = self.draw()
        ticks = [t.text for t in texts(s) if t.role == "tick"]
        self.assertEqual(ticks[0], "0")
        bars = [sh for sh in s.shapes if isinstance(sh, sc.Rect) and sh.role == "value"]
        left = min(b.x for b in bars)
        base = [
            sh
            for sh in s.shapes
            if isinstance(sh, sc.Line) and sh.role == "axis" and sh.x1 == sh.x2 and sh.x1 == left and sh.y2 - sh.y1 > 50
        ]
        self.assertEqual(len(base), 1)
        self.assertAlmostEqual(base[0].x1, left, delta=0.6)

    def test_the_change_bracket_joins_two_highlighted_totals(self):
        s = self.draw(point=["r1", "r3"])
        self.assertIn("−8", words(s))
        brackets = [sh for sh in s.shapes if isinstance(sh, sc.Path) and sh.role == "point"]
        self.assertEqual(len(brackets), 1)
        self.assertEqual(sc.problems(s), [])
        plain = self.draw(point=[])
        self.assertIn("−8", words(plain))
        self.assertFalse([sh for sh in plain.shapes if isinstance(sh, sc.Path) and sh.role == "point"])

    def test_single_value_bars(self):
        data = {"unit": "minutes", "items": [{"label": "a", "value": 3}, {"label": "b", "value": 12.5}]}
        s = self.draw(data)
        self.assertEqual(self.mod.check(data, "data"), [])
        self.assertIn("12.5", words(s))
        self.assertEqual(sc.problems(s), [])

    def test_check_refuses_what_the_drawing_cannot_place(self):
        base = EXAMPLES["bars"]
        cases = {
            "both value and segments": with_(
                base, items=[{"label": "a", "value": 1, "segments": [1, 2, 3]}], change=None
            ),
            "neither value nor segments": with_(base, items=[{"label": "a"}], change=None),
            "negative": with_(base, items=[{"label": "a", "value": -1}], categories=None, change=None),
            "nan": with_(base, items=[{"label": "a", "value": float("nan")}], categories=None, change=None),
            "segments of the wrong length": with_(base, items=[{"label": "a", "segments": [1, 2]}], change=None),
            "segments without categories": with_(
                base, items=[{"label": "a", "segments": [1]}], categories=None, change=None
            ),
            "a segment too small to draw": with_(base, items=[{"label": "a", "segments": [1000, 1, 1]}], change=None),
            "change names a pending item": with_(base, change={"from": "r1", "to": "r4"}),
            "change names an unknown item": with_(base, change={"from": "r1", "to": "zz"}),
            "duplicate labels": with_(
                base, items=[{"label": "a", "value": 1}, {"label": "a", "value": 2}], categories=None, change=None
            ),
        }
        for name, data in cases.items():
            data = {k: v for k, v in data.items() if v is not None}
            with self.subTest(case=name):
                problems = self.mod.check(data, "data")
                self.assertTrue(problems, name)
                self.assertTrue(all(p.path and p.reason for p in problems))

    def test_text_equivalent(self):
        lines = self.mod.text(EXAMPLES["bars"], 80, False)
        joined = "\n".join(lines)
        for part in ("Round 1", "severe", "14", "pending", "mostly missing error states", "findings", "−8"):
            self.assertIn(part, joined)
        md = self.mod.text(EXAMPLES["bars"], 80, True)
        self.assertTrue(any(line.startswith("|") for line in md))


class Dotplot(unittest.TestCase):
    mod = None

    @classmethod
    def setUpClass(cls):
        cls.mod = module("dotplot")

    def order(self, data):
        s = self.mod.scene(data, frame_of(self.mod), [])
        labels = [d["label"] for d in data["items"]]
        rows = [(t.y, t.text) for t in texts(s) if t.text in labels]
        return [name for _, name in sorted(rows)]

    def test_sorted_by_value_unless_the_data_says_keep_order(self):
        data = with_(EXAMPLES["dotplot"], items=list(reversed(EXAMPLES["dotplot"]["items"])))
        self.assertEqual(self.order(data)[0], "research-better")
        self.assertEqual(self.order(data)[-1], "ask-better")
        kept = with_(data, keep_order=True)
        self.assertEqual(self.order(kept)[0], "ask-better")

    def test_zero_baseline_and_ring_on_the_highlight(self):
        s = self.mod.scene(EXAMPLES["dotplot"], frame_of(self.mod), ["research"])
        self.assertEqual([t.text for t in texts(s) if t.role == "tick"][0], "0")
        rings = [sh for sh in s.shapes if isinstance(sh, sc.Circle) and sh.stroke == "highlight"]
        self.assertEqual(len(rings), 1)
        self.assertEqual(sc.problems(s), [])

    def test_check_refuses_a_negative_value(self):
        data = with_(EXAMPLES["dotplot"], items=[{"label": "a", "value": -2}])
        self.assertTrue(self.mod.check(data, "data"))

    def test_text_equivalent(self):
        joined = "\n".join(self.mod.text(EXAMPLES["dotplot"], 80, False))
        for part in ("research-better", "31", "minutes"):
            self.assertIn(part, joined)


class Slope(unittest.TestCase):
    mod = None

    @classmethod
    def setUpClass(cls):
        cls.mod = module("slope")

    def test_names_on_both_ends_and_the_delta_on_the_right(self):
        s = self.mod.scene(EXAMPLES["slope"], frame_of(self.mod), [])
        for name in ("design-better", "research-better"):
            ends = [t for t in texts(s) if name in t.text]
            self.assertEqual(len(ends), 2, name)
            self.assertEqual({t.anchor for t in ends}, {"end", "start"})
        right = [t.text for t in texts(s) if t.anchor == "start" and "design-better" in t.text][0]
        self.assertIn("+23", right)
        left = [t.text for t in texts(s) if t.anchor == "end" and "research-better" in t.text][0]
        self.assertIn("62", left)
        self.assertIn("−7", [t.text for t in texts(s) if "research-better" in t.text and t.anchor == "start"][0])

    def test_the_headers_name_the_two_states_and_the_metric(self):
        s = self.mod.scene(EXAMPLES["slope"], frame_of(self.mod), [])
        self.assertIn("Before", words(s))
        self.assertIn("After", words(s))

    def test_the_highlight_is_a_terracotta_line(self):
        s = self.mod.scene(EXAMPLES["slope"], frame_of(self.mod), ["research"])
        lines = [sh for sh in s.shapes if isinstance(sh, sc.Line) and sh.stroke == "highlight"]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0].attrs["data-value"], "research-better: 62 to 55")

    def test_close_values_do_not_make_labels_collide(self):
        items = [{"label": f"item {i}", "before": 50 + i * 0.3, "after": 50 - i * 0.3} for i in range(10)]
        data = with_(EXAMPLES["slope"], items=items)
        s = self.mod.scene(data, frame_of(self.mod), [])
        self.assertEqual(sc.problems(s), [])

    def test_text_equivalent(self):
        joined = "\n".join(self.mod.text(EXAMPLES["slope"], 80, False))
        for part in ("design-better", "58", "81", "+23", "pass rate", "Before"):
            self.assertIn(part, joined)

    def test_check_refuses_a_missing_or_infinite_value(self):
        data = with_(EXAMPLES["slope"], items=[{"label": "a", "before": float("inf"), "after": 1}])
        self.assertTrue(self.mod.check(data, "data"))


class Line(unittest.TestCase):
    mod = None

    @classmethod
    def setUpClass(cls):
        cls.mod = module("line")

    def test_notes_sit_at_their_points(self):
        s = self.mod.scene(EXAMPLES["line"], frame_of(self.mod), [])
        for note in ("eval cases added", "66 runs"):
            self.assertIn(note, words(s))
        self.assertEqual(sc.problems(s), [])

    def test_x_ticks_include_the_first_and_last_label(self):
        s = self.mod.scene(EXAMPLES["line"], frame_of(self.mod), [])
        ticks = [t.text for t in texts(s) if t.role == "x-tick"]
        self.assertEqual(ticks[0], "1")
        self.assertEqual(ticks[-1], "12")

    def test_several_series_are_named_directly(self):
        data = with_(
            EXAMPLES["line"],
            series=[
                {"label": "alpha", "values": list(range(12))},
                {"label": "beta", "values": [v * 2 for v in range(12)]},
            ],
            notes=[],
        )
        s = self.mod.scene(data, frame_of(self.mod), [])
        self.assertIn("alpha", words(s))
        self.assertIn("beta", words(s))
        self.assertEqual(sc.problems(s), [])

    def test_the_highlighted_series_is_a_terracotta_line(self):
        s = self.mod.scene(EXAMPLES["line"], frame_of(self.mod), ["runs"])
        self.assertTrue([sh for sh in s.shapes if isinstance(sh, (sc.Line, sc.Path)) and sh.stroke == "highlight"])

    def test_check_refuses(self):
        base = EXAMPLES["line"]
        cases = {
            "values and x differ in length": with_(base, x=["1", "2"]),
            "note at an unknown x": with_(base, notes=[{"line": "runs", "at": "99", "text": "t"}]),
            "note on an unknown series": with_(base, notes=[{"line": "zz", "at": "1", "text": "t"}]),
            "nan": with_(base, series=[{"label": "a", "values": [float("nan")] * 12}], notes=[]),
            "a single x": with_(base, x=["1"], series=[{"label": "a", "values": [1]}], notes=[]),
            "duplicate x": with_(base, x=["1"] * 12),
        }
        for name, data in cases.items():
            with self.subTest(case=name):
                self.assertTrue(self.mod.check(data, "data"), name)

    def test_text_equivalent(self):
        joined = "\n".join(self.mod.text(EXAMPLES["line"], 80, False))
        for part in ("Weekly runs", "66", "week", "eval cases added"):
            self.assertIn(part, joined)


class Multiples(unittest.TestCase):
    mod = None

    @classmethod
    def setUpClass(cls):
        cls.mod = module("multiples")

    def test_one_panel_per_series_with_the_same_scale(self):
        s = self.mod.scene(EXAMPLES["multiples"], frame_of(self.mod), [])
        panels = [sh for sh in s.shapes if isinstance(sh, sc.Rect) and sh.role == "panel"]
        self.assertEqual(len(panels), 4)
        scales = []
        for p in panels:
            inside = [
                t.text for t in texts(s) if t.role == "tick" and p.x <= t.x <= p.x + p.w and p.y <= t.y <= p.y + p.h
            ]
            self.assertGreaterEqual(len(inside), 3)
            scales.append(inside)
        self.assertTrue(all(sc_ == scales[0] for sc_ in scales))

    def test_each_panel_has_its_first_and_last_x_labels_and_its_name(self):
        s = self.mod.scene(EXAMPLES["multiples"], frame_of(self.mod), [])
        names = words(s)
        self.assertEqual(names.count("v1"), 4)
        self.assertEqual(names.count("v6"), 4)
        for name in ("design-better", "code-better", "write-better", "research-better"):
            self.assertEqual(names.count(name), 1)

    def test_the_highlight_outlines_its_panel(self):
        s = self.mod.scene(EXAMPLES["multiples"], frame_of(self.mod), ["write"])
        outlines = [sh for sh in s.shapes if isinstance(sh, sc.Rect) and sh.stroke == "highlight"]
        self.assertEqual(len(outlines), 1)

    def test_check_refuses(self):
        base = EXAMPLES["multiples"]
        cases = {
            "series of the wrong length": with_(base, series=[{"label": "a", "values": [1, 2]}]),
            "one x": with_(base, x=["v1"], series=[{"label": "a", "values": [1]}]),
            "inf": with_(base, series=[{"label": "a", "values": [float("inf")] * 6}]),
        }
        for name, data in cases.items():
            with self.subTest(case=name):
                self.assertTrue(self.mod.check(data, "data"), name)

    def test_text_equivalent(self):
        joined = "\n".join(self.mod.text(EXAMPLES["multiples"], 80, False))
        for part in ("design-better", "81", "pass rate", "v1", "v6"):
            self.assertIn(part, joined)


def schema_problems(schema, value, path="data"):
    """A small JSON Schema check, enough for the kinds' schemas: type, required, properties, additionalProperties,
    items, minItems, maxItems, minLength, maxLength, minimum."""
    out = []
    types = schema.get("type")
    if types:
        names = types if isinstance(types, list) else [types]
        kinds = {
            "object": dict,
            "array": list,
            "string": str,
            "number": (int, float),
            "boolean": bool,
            "null": type(None),
        }
        ok = any(isinstance(value, kinds[n]) and not (n == "number" and isinstance(value, bool)) for n in names)
        if not ok:
            return [f"{path}: {value!r} is not {names}"]
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                out.append(f"{path}: missing {key}")
        props = schema.get("properties", {})
        for key, child in value.items():
            if key in props:
                out += schema_problems(props[key], child, f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                out.append(f"{path}: unknown field {key}")
    elif isinstance(value, list):
        if len(value) < schema.get("minItems", 0) or len(value) > schema.get("maxItems", 10**9):
            out.append(f"{path}: {len(value)} items outside {schema.get('minItems')}..{schema.get('maxItems')}")
        for i, child in enumerate(value):
            out += schema_problems(schema.get("items", {}), child, f"{path}[{i}]")
    elif isinstance(value, str):
        if len(value) < schema.get("minLength", 0) or len(value) > schema.get("maxLength", 10**9):
            out.append(f"{path}: {len(value)} characters outside the schema")
    elif isinstance(value, (int, float)) and "minimum" in schema and value < schema["minimum"]:
        out.append(f"{path}: {value} below {schema['minimum']}")
    return out


def draw(mod, seed, index):
    """The `index`th sample of a seed: the same data whether or not the earlier ones were tested."""
    rng = random.Random(seed)
    return [mod.sample(rng) for _ in range(index + 1)][-1]


class Samples(unittest.TestCase):
    def test_every_sample_passes_the_schema_check_limits_and_draws_without_a_problem(self):
        cases = [(s, i) for s in range(30) for i in range(SAMPLES // 30)]  # 30 seeds, 10 samples each
        for kind in KINDS:
            mod = module(kind)
            limits = registry.limits_of(mod)
            for seed, index in sweep.cases(cases, key=lambda c: c[0]):
                data = draw(mod, seed, index)
                where = f"{kind} seed={seed} index={index}"
                with self.subTest(case=where):
                    self.assertEqual(schema_problems(mod.SCHEMA, data), [], where)
                    self.assertEqual(spec.limit_problems("data", data, limits), [], where)
                    self.assertEqual(mod.check(data, "data"), [], where)
                    for label in self.labels_of(data):
                        self.assertLessEqual(len(label), mod.LIMITS["label"], where)
                    given = frame_of(mod)
                    s = mod.scene(data, given, [])
                    self.assertGreaterEqual(s.frame.w, given.w)
                    self.assertEqual(sc.problems(s), [], where)
                    ET.fromstring(sc.to_svg(s, "x"))
                    self.assertFalse([t for t in words(s) if t.endswith("…") or t.endswith("...")], where)
                    self.assertTrue(mod.text(data, 80, False))

    def test_the_samples_reach_every_limit_and_vary(self):
        key_of = {"bars": "items", "dotplot": "items", "slope": "items", "line": "series", "multiples": "series"}
        for kind in KINDS:
            mod = module(kind)
            key = key_of[kind]
            counts, labels = set(), set()
            for seed in range(30):
                rng = random.Random(seed)
                for _ in range(SAMPLES // 30):
                    data = mod.sample(rng)
                    counts.add(len(data[key]))
                    labels.update(len(label) for label in self.labels_of(data))
            self.assertIn(mod.LIMITS[key], counts, f"{kind}: sample reaches the most {key}")
            self.assertGreaterEqual(len(counts), 4, f"{kind}: sample varies the count")
            self.assertGreaterEqual(max(labels) - min(labels), 15, f"{kind}: sample varies the label length")
            self.assertEqual(max(labels), mod.LIMITS["label"], f"{kind}: sample reaches the longest label")

    def test_plausible_labels_are_accepted_and_drawn_cleanly(self):
        note = "round two fixed most layout findings but left two keyboard problems open"
        data = {
            "bars": {
                "unit": "findings per round",
                "categories": ["Severe findings", "Moderate findings"],
                "items": [
                    {"label": "Enterprise customers", "segments": [4, 9], "note": note},
                    {"label": "Self-serve customers", "segments": [2, 5]},
                ],
            },
            "dotplot": {
                "unit": "minutes per task",
                "items": [{"label": "Enterprise customers", "value": 31}, {"label": "research-better", "value": 12}],
            },
            "slope": {
                "metric": "Weekly active users",
                "unit": "thousands",
                "from": "January 2025",
                "to": "February 2025",
                "items": [
                    {"label": "research-better", "before": 12, "after": 15},
                    {"label": "Enterprise customers", "before": 20, "after": 18},
                ],
            },
            "line": {
                "unit": "findings per round",
                "x_name": "review round",
                "x": ["2025-01-05", "2025-01-12", "2025-01-19"],
                "series": [{"label": "Weekly active users", "values": [3, 5, 4]}],
                "notes": [{"line": "Weekly active users", "at": "2025-01-12", "text": note}],
            },
            "multiples": {
                "metric": "Weekly active users",
                "unit": "thousands",
                "x": ["2025-01", "2025-02", "2025-03"],
                "series": [
                    {"label": "Weekly active users", "values": [3, 5, 4]},
                    {"label": "Enterprise customers", "values": [2, 3, 6]},
                ],
            },
        }
        for kind, d in data.items():
            mod = module(kind)
            with self.subTest(kind=kind):
                self.assertEqual(schema_problems(mod.SCHEMA, d), [])
                self.assertEqual(spec.limit_problems("data", d, registry.limits_of(mod)), [])
                self.assertEqual(mod.check(d, "data"), [])
                self.assertEqual(sc.problems(mod.scene(d, frame_of(mod), [])), [])

    def test_a_label_too_wide_for_its_place_is_refused_by_width(self):
        wide = "W" * 24
        slope = with_(EXAMPLES["slope"], to="M" * 24, **{"from": wide})
        problems = module("slope").check(slope, "data")
        self.assertEqual(len(problems), 1)
        self.assertIn("shorter", problems[0].allowed)
        # the plot of a line chart shrinks around its end labels: 24 wide characters at both ends still fit
        line = with_(EXAMPLES["line"], x=[wide] + EXAMPLES["line"]["x"][1:-1] + ["M" * 24], notes=[])
        self.assertEqual(module("line").check(line, "data"), [])
        self.assertEqual(sc.problems(module("line").scene(line, frame_of(module("line")), [])), [])
        multi = with_(EXAMPLES["multiples"], x=[wide] + EXAMPLES["multiples"]["x"][1:-1] + ["M" * 24])
        self.assertTrue([p for p in module("multiples").check(multi, "data") if p.path.startswith("x[")])

    def test_real_labels_that_fit_are_not_refused(self):
        months = ["January 2025", "February 2025", "March 2025", "April 2025", "May 2025", "December 2025"]
        cases = {
            "slope": with_(EXAMPLES["slope"], **{"from": "Before the change", "to": "After the change"}),
            "line": with_(
                EXAMPLES["line"],
                x=[f"2025-01-{d:02d}T10:00" for d in range(5, 17)],
                notes=[{"line": "runs", "at": "2025-01-11T10:00", "text": "eval cases added"}],
            ),
            "multiples": with_(
                EXAMPLES["multiples"],
                x=months,
                series=[{"label": "a", "values": [1, 2, 3, 4, 5, 6]}, {"label": "b", "values": [2, 3, 4, 5, 6, 7]}],
            ),
            "multiples-weeks": with_(
                EXAMPLES["multiples"],
                x=["Week of 5 Jan", "Week of 12 Jan", "Week of 19 Jan"],
                series=[{"label": "a", "values": [1, 2, 3]}, {"label": "b", "values": [2, 3, 4]}],
            ),
        }
        for name, data in cases.items():
            mod = module(name.split("-")[0])
            with self.subTest(case=name):
                self.assertEqual(mod.check(data, "data"), [])
                self.assertEqual(sc.problems(mod.scene(data, frame_of(mod), [])), [])

    def test_bars_draw_or_refuse_every_segment_value(self):
        mod = module("bars")
        data = {
            "unit": "findings",
            "categories": ["severe", "moderate", "minor"],
            "items": [
                {"label": "Round 1", "segments": [200, 50, 8]},
                {"label": "Round 2", "segments": [120, 40, 20]},
            ],
        }
        problems = mod.check(data, "data")
        self.assertEqual([p.path for p in problems], ["items[0].segments[2]"])
        fine = with_(data, items=[{"label": "Round 1", "segments": [200, 50, 30]}])
        self.assertEqual(mod.check(fine, "data"), [])
        shown = [t.text for t in texts(mod.scene(fine, frame_of(mod), []))]
        for v in ("200", "50", "30"):
            self.assertIn(v, shown)

    def test_bars_refuse_a_change_from_an_item_to_itself(self):
        data = with_(EXAMPLES["bars"], change={"from": "r1", "to": "r1"})
        self.assertTrue(module("bars").check(data, "data"))
        data = with_(EXAMPLES["bars"], change={"from": "r1", "to": "Round 1"})
        self.assertTrue(module("bars").check(data, "data"))

    def test_an_over_long_word_breaks_with_a_hyphen(self):
        from better_ai.show.components import _series

        lines = _series.wrap("W" * 40, 15, 100, 700)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(line.endswith("-") for line in lines[:-1]))
        self.assertEqual("".join(line.rstrip("-") for line in lines), "W" * 40)

    def test_the_data_colours_are_the_palette_data_colours_only(self):
        allowed = {"series-1", "series-2", "series-3", "series-4", "highlight-text"}
        many = with_(
            EXAMPLES["line"],
            series=[{"label": f"s{k}", "values": [k, k + 1, k + 3, k + 2] + [k] * 8} for k in range(4)],
            notes=[],
        )
        for kind in KINDS:
            mod = module(kind)
            data = many if kind == "line" else EXAMPLES[kind]
            s = mod.scene(data, frame_of(mod), [])
            for sh in s.shapes:
                if sh.role != "value":
                    continue
                if isinstance(sh, (sc.Path, sc.Line)):
                    self.assertIn(sh.stroke, allowed, f"{kind}: {sh.stroke}")
                elif isinstance(sh, (sc.Rect, sc.Circle)) and sh.fill is not None:
                    self.assertIn(sh.fill, allowed, f"{kind}: {sh.fill}")

    def test_slope_samples_reach_the_state_name_limit(self):
        mod = module("slope")
        longest = 0
        for seed in range(30):
            rng = random.Random(seed)
            for _ in range(SAMPLES // 30):
                data = mod.sample(rng)
                longest = max(longest, len(data["from"]), len(data["to"]))
        self.assertEqual(longest, mod.SCHEMA["properties"]["from"]["maxLength"])

    def test_a_check_path_is_relative_to_the_data(self):
        cases = {
            "bars": with_(EXAMPLES["bars"], items=[{"label": "a", "value": -1}]),
            "dotplot": with_(EXAMPLES["dotplot"], items=[{"label": "a", "value": -1}]),
            "slope": with_(EXAMPLES["slope"], items=[{"label": "a", "before": float("nan"), "after": 1}]),
            "line": with_(EXAMPLES["line"], x=["1"], series=[{"label": "a", "values": [1]}], notes=[]),
            "multiples": with_(EXAMPLES["multiples"], x=["v1"], series=[{"label": "a", "values": [1]}]),
        }
        for kind, data in cases.items():
            problems = module(kind).check(data, "components[3].data")
            self.assertTrue(problems, kind)
            for p in problems:
                self.assertFalse(p.path.startswith(("components", "data")), p.path)

    def test_names_and_tasks_are_the_accepted_labels(self):
        want = {
            "bars": ("Segmented bars", "a total and its make-up"),
            "dotplot": ("Dot plot", "values compared across items"),
            "slope": ("Slope chart", "change between two states"),
            "line": ("Line with notes", "a trend"),
            "multiples": ("Small multiples", "several series"),
        }
        for kind, (name, task) in want.items():
            self.assertEqual((module(kind).NAME, module(kind).TASK), (name, task))

    @staticmethod
    def labels_of(data):
        return [x["label"] for x in data.get("items", data.get("series", []))]

    def test_the_same_seed_gives_the_same_sample(self):
        for kind in KINDS:
            mod = module(kind)
            self.assertEqual(mod.sample(random.Random(5)), mod.sample(random.Random(5)))


# ---------------------------------------------------------------- numbers, names and wording


def told(mod, data):
    """What a reader gets: the drawn texts and values, and the text equivalent."""
    scene = mod.scene(data, frame_of(mod), [])
    drawn = [t.text for t in texts(scene)] + [s.attrs.get("data-value", "") for s in scene.shapes]
    return " ".join(drawn), " ".join(mod.text(data, 200, False))


def dots(*values):
    return {"unit": "$", "items": [{"label": f"item {i}", "value": v} for i, v in enumerate(values)]}


def line_of(*values, **more):
    xs = [str(i) for i in range(len(values))]
    return {"unit": "u", "x_name": "step", "x": xs, "series": [{"label": "a", "values": list(values)}], **more}


class Numbers(unittest.TestCase):
    def test_small_values_keep_their_digits_S7(self):
        drawn, said = told(module("dotplot"), dots(0.004, 0.0012, 0.016))
        for value in ("0.004", "0.0012", "0.016"):
            self.assertIn(value, drawn)
            self.assertIn(value, said)

    def test_sums_and_changes_are_exact_S7(self):
        data = {"unit": "u", "categories": ["a", "b"], "items": [{"label": "i", "segments": [0.1, 0.2]}]}
        said = " ".join(module("bars").text(data, 200, False))
        self.assertIn("0.3", said)
        self.assertNotIn("0.30000000000000004", said)
        slope = {
            "metric": "p",
            "unit": "u",
            "from": "a",
            "to": "b",
            "items": [{"label": "i", "before": 0.004, "after": 0.0012}],
        }
        self.assertIn("−0.0028", " ".join(module("slope").text(slope, 200, False)))

    def test_tick_labels_are_distinct_S7(self):
        for values in ((0.001, 0.0012), (1000000.001, 1000000.002)):
            mod = module("line")
            scene = mod.scene(line_of(*values), frame_of(mod), [])
            ticks = [t.text for t in texts(scene) if t.role == "tick"]
            self.assertEqual(len(ticks), len(set(ticks)), ticks)

    def test_an_extreme_value_is_refused_by_field_and_ticks_end_S17(self):
        for kind, data, path in (
            ("dotplot", dots(1e17), "items[0].value"),
            ("dotplot", dots(10**400), "items[0].value"),
            ("line", line_of(1e-300, 1), "series[0].values[0]"),
        ):
            with self.subTest(kind=kind, path=path):
                self.assertEqual([p.path for p in module(kind).check(data, "data")][:1], [path])
        mod = module("line")
        mod.scene(line_of(0, 1e-11), frame_of(mod), [])

    def test_a_name_that_means_two_items_is_refused_S48(self):
        twice = [{"id": "a", "label": "same", "value": 1}, {"id": "b", "label": "same", "value": 2}]
        crossed = [{"id": "x", "label": "one", "value": 1}, {"label": "x", "value": 2}]
        for items in (twice, crossed):
            problems = module("bars").check({"unit": "u", "items": items}, "data")
            self.assertTrue(any(p.path.startswith("items[1].") for p in problems), problems)

    def test_slope_lists_the_largest_change_first_S47(self):
        rows = [("up", 0, 1), ("down", 100, 20), ("mid", 0, 5)]
        data = {"metric": "m", "unit": "u", "from": "a", "to": "b", "items": []}
        data["items"] = [{"label": n, "before": b, "after": a} for n, b, a in rows]
        said = module("slope").text(data, 200, False)
        self.assertEqual([line.split()[0] for line in said[2:]], ["down", "mid", "up"])

    def test_a_line_note_is_named_by_its_series_label_S63(self):
        data = line_of(1, 2, notes=[{"line": "s1", "at": "1", "text": "here"}])
        data["series"][0].update(id="s1", label="Weekly runs")
        self.assertIn("At 1 (Weekly runs): here", module("line").text(data, 200, False))

    def test_a_narrow_segment_refusal_gives_a_value_that_passes_S63(self):
        data = {"unit": "u", "categories": ["a", "b"], "items": [{"label": "i", "segments": [0.001, 0.0000004]}]}
        mod = module("bars")
        (problem,) = mod.check(data, "data")
        least = float(problem.allowed.split()[2].rstrip(","))
        self.assertGreater(least, 0.0000004)
        data["items"][0]["segments"][1] = least
        self.assertEqual(mod.check(data, "data"), [])


if __name__ == "__main__":
    unittest.main()
