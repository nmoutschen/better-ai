"""Tests for the show-better kinds tree, structure, decision and timeline (T8 of the canvas build).

Each kind is a module in `better_ai.show.components` with the component-module API (KIND, NAME, TASK, SIZE, LIMITS,
SCHEMA, check, scene, text, sample). What is checked here:

- the API, and that `sample(rng)` gives data the schema and `check` accept, within LIMITS, at the limits as well as
  small;
- 300 samples (10 from each of seeds 0..29) per kind pass the schema, `check`, the shared limits (`spec.limit_problems`
  with the kind's own limits), `scene.problems`, and no text ends in an ellipsis; the whole spec check accepts a
  component of every sample;
- the drawing rules: palette colours only, terracotta only on the items the point names, no arrow glyph in a text, a
  frame that fits its content height and is never narrower than given;
- each kind's own structure: the tree's counts and "+N more", the structure map's reading order and side relations, the
  decision tree's outcome beside its question, the timeline's spacing by date, its tick labels and its interval;
- the refusals of `check`, and the text equivalents.
"""

import random
import sys
import unittest
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import sweep  # noqa: E402

from better_ai import schema  # noqa: E402
from better_ai.show import registry, spec  # noqa: E402
from better_ai.show import scene as sc  # noqa: E402

KINDS = ["tree", "structure", "decision", "timeline"]
ARROW_GLYPHS = set("→←↑↓↔⇒⇐⇑⇓⟶⟵➔➜➝➞▶◀▲▼")


def load(kind):
    import importlib

    return importlib.import_module(f"better_ai.show.components.{kind}")


def frame_of(mod):
    return sc.Box(0, 0, *mod.SIZE)


def draw(kind, data, point=(), frame=None):
    mod = load(kind)
    return mod.scene(data, frame or frame_of(mod), list(point))


def texts(scene):
    return [s for s in scene.shapes if isinstance(s, sc.Text)]


def words(scene):
    return [t.text for t in texts(scene)]


def text_at(scene, label):
    found = [t for t in texts(scene) if t.text == label]
    assert len(found) == 1, (label, [t.text for t in texts(scene)])
    return found[0]


def rects(scene):
    return [s for s in scene.shapes if isinstance(s, sc.Rect)]


def paths(scene):
    return [s for s in scene.shapes if isinstance(s, sc.Path)]


def terracotta_shapes(scene):
    return [s for s in scene.shapes if "terracotta" in (getattr(s, "fill", None), getattr(s, "stroke", None))]


def box_of(scene, label):
    """The rect that holds the text `label` (a node's box)."""
    t = text_at(scene, label)
    b = sc.shape_box(t)
    inside = [
        r for r in rects(scene) if r.x <= b.x and b.x + b.w <= r.x + r.w and r.y <= b.y and b.y + b.h <= r.y + r.h
    ]
    assert len(inside) == 1, (label, len(inside))
    return inside[0]


TREE = {
    "root": "Library",
    "unit": "components",
    "branches": [
        {"label": "Numbers", "leaves": ["bars", "line", "slope"], "more": 8},
        {"label": "Relations", "leaves": ["concept map", "tree", "sets"], "more": 4},
        {"label": "Process and time", "leaves": ["flow", "lanes", "timeline"]},
    ],
}
STRUCTURE = {
    "sections": [
        {"label": "Introduction", "share": 4},
        {"label": "Method", "share": 18},
        {"label": "Results", "share": 41},
        {"label": "Discussion", "share": 27},
        {"label": "References", "share": 10},
    ],
    "relations": [
        {"from": "Introduction", "to": "Discussion", "label": "raises the question it answers"},
        {"from": "Method", "to": "Results", "label": "produces"},
        {"from": "Results", "to": "Discussion", "label": "is read in"},
    ],
}
DECISION = {
    "questions": [
        {"label": "Exact values needed?", "yes": "Table"},
        {"label": "Change over time?", "yes": "Line"},
        {"label": "Two states per item?", "yes": "Slope"},
    ],
    "otherwise": "Bars or dots",
}
TIMELINE = {
    "events": [
        {"date": "2026-11-13", "label": "Research moved to w"},
        {"date": "2026-11-16", "label": "Slide deck live"},
        {"date": "2026-11-20", "label": "Design language"},
        {"date": "2026-11-27", "label": "Component research"},
        {"date": "2026-11-28", "label": "Canvas chosen"},
    ],
    "interval": {"from": "2026-11-16", "to": "2026-11-28"},
}
EXAMPLES = {"tree": TREE, "structure": STRUCTURE, "decision": DECISION, "timeline": TIMELINE}


def reasons(kind, data):
    return [f"{p.path}: {p.reason}; {p.allowed}" for p in load(kind).check(data, "data")]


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

    def test_names_and_tasks(self):
        want = {
            "tree": ("Tree", "a whole and its parts"),
            "structure": ("Structure map", "a long document"),
            "decision": ("Decision tree", "which condition leads where"),
            "timeline": ("Timeline", "events in time"),
        }
        for kind, (name, task) in want.items():
            with self.subTest(kind=kind):
                self.assertEqual((load(kind).NAME, load(kind).TASK), (name, task))

    def test_the_registry_holds_the_kinds(self):
        for kind in KINDS:
            self.assertIn(kind, registry.KINDS)

    def test_every_list_has_its_own_limit_and_max_items(self):
        want = {
            "tree": {"branches": 30, "leaves": 30},
            "structure": {"sections": 30, "relations": 30},
            "decision": {"questions": 30},
            "timeline": {"events": 30},
        }
        for kind, lists in want.items():
            mod = load(kind)
            text = str(mod.SCHEMA)
            for name, n in lists.items():
                with self.subTest(kind=kind, field=name):
                    self.assertEqual(mod.LIMITS.get(name), n)
                    self.assertIn(f"'maxItems': {n}", text)

    def test_examples_are_valid(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                mod = load(kind)
                self.assertEqual(schema.validate_instance(EXAMPLES[kind], mod.SCHEMA, {}), [])
                self.assertEqual(mod.check(EXAMPLES[kind], "data"), [])
                self.assertEqual(sc.problems(draw(kind, EXAMPLES[kind])), [])


class Samples(unittest.TestCase):
    def test_300_samples_pass_every_check(self):
        for kind in KINDS:
            mod = load(kind)
            limits = registry.limits_of(mod)
            drawn = {}
            for seed, n in sweep.cases([(s, i) for s in range(30) for i in range(10)], key=lambda c: c[0]):
                if seed not in drawn:
                    rng = random.Random(seed)
                    drawn[seed] = [mod.sample(rng) for _ in range(10)]
                data = drawn[seed][n]
                with self.subTest(kind=kind, seed=seed, n=n):
                    self.assertEqual(schema.validate_instance(data, mod.SCHEMA, {}), [])
                    self.assertEqual(mod.check(data, "data"), [])
                    self.assertEqual(spec.limit_problems("data", data, limits), [])
                    scene = mod.scene(data, frame_of(mod), [])
                    self.assertEqual(sc.problems(scene), [])
                    self.assertFalse([t.text for t in texts(scene) if t.text.endswith(("…", "..."))])
                    ET.fromstring(sc.to_svg(scene, "x"))
                    self.assertTrue(all(isinstance(line, str) for line in mod.text(data, 80, False)))

    def test_samples_pass_the_spec_check(self):
        for kind in KINDS:
            rng = random.Random(5)
            mod = load(kind)
            for n in range(20):
                data = mod.sample(rng)
                record = {
                    "type": "canvas",
                    "format": 1,
                    "title": "T",
                    "question": "Q",
                    "lang": "en",
                    "groups": [{"id": "g", "title": "G"}],
                    "components": [{"id": "c", "group": "g", "kind": kind, "point": "p", "source": "s", "data": data}],
                    "links": [],
                }
                with self.subTest(kind=kind, n=n):
                    self.assertEqual(spec.problems(record), [])

    def test_samples_reach_the_limits(self):
        for kind in KINDS:
            mod = load(kind)
            rng = random.Random(0)
            seen = [mod.sample(rng) for _ in range(120)]
            if kind == "tree":
                self.assertTrue(any(len(d["branches"]) == 30 for d in seen))
                self.assertTrue(any(any(len(b["leaves"]) == 30 for b in d["branches"]) for d in seen))
            if kind == "structure":
                self.assertTrue(any(len(d["sections"]) == 30 for d in seen))
                self.assertTrue(any(len(d.get("relations", [])) == 30 for d in seen))
            if kind == "decision":
                self.assertTrue(any(len(d["questions"]) == 30 for d in seen))
            if kind == "timeline":
                self.assertTrue(any(len(d["events"]) == 30 for d in seen))
                self.assertTrue(any("interval" in d for d in seen))
            labels = [x for d in seen for x in _labels(d)]
            self.assertTrue(any(len(x) == 40 for x in labels), kind)
            self.assertTrue(any("W" in x and "M" in x for x in labels if len(x) == 40), kind)

    def test_samples_vary(self):
        for kind in KINDS:
            mod = load(kind)
            rng = random.Random(7)
            sizes = {len(str(mod.sample(rng))) for _ in range(60)}
            self.assertGreater(len(sizes), 20, kind)


def _labels(data):
    out = []
    for value in data.values() if isinstance(data, dict) else data:
        if isinstance(value, str) and not value[:1].isdigit():
            out.append(value)
        elif isinstance(value, (dict, list)):
            out.extend(_labels(value))
    return out


class Rules(unittest.TestCase):
    def test_no_arrow_glyph_in_any_text(self):
        for kind in KINDS:
            mod = load(kind)
            rng = random.Random(3)
            for _ in range(40):
                data = mod.sample(rng)
                self.assertFalse([t for t in words(draw(kind, data)) if ARROW_GLYPHS & set(t)], kind)

    def test_frame_fits_its_height_and_is_never_narrower(self):
        for kind in KINDS:
            mod = load(kind)
            for w in (300, 560, 900):
                s = mod.scene(EXAMPLES[kind], sc.Box(0, 0, w, 3000), [])
                with self.subTest(kind=kind, w=w):
                    self.assertGreaterEqual(s.frame.w, w)
                    self.assertLess(s.frame.h, 3000)
                    self.assertEqual(sc.problems(s), [])

    def test_terracotta_only_where_the_point_names(self):
        names = {"tree": ["Numbers"], "structure": ["Results"], "decision": ["Slope"], "timeline": ["Canvas chosen"]}
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.assertEqual(terracotta_shapes(draw(kind, EXAMPLES[kind])), [])
                lit = terracotta_shapes(draw(kind, EXAMPLES[kind], names[kind]))
                self.assertTrue(lit)
                self.assertTrue(all(getattr(s, "role", None) == "point" or isinstance(s, sc.Rect) for s in lit))
                self.assertEqual(terracotta_shapes(draw(kind, EXAMPLES[kind], ["no such item"])), [])

    def test_every_drawing_is_inside_the_palette(self):
        for kind in KINDS:
            for s in draw(kind, EXAMPLES[kind], ["Numbers"]).shapes:
                for name in ("fill", "stroke"):
                    self.assertIn(getattr(s, name, None), (None, *sc.PALETTE))


class Tree(unittest.TestCase):
    def test_one_of_an_irregular_unit_keeps_a_readable_word(self):
        tree = load("tree")
        for unit, one in (
            ("status", "1 status"),
            ("analysis", "1 analysis"),
            ("boxes", "1 box"),
            ("classes", "1 class"),
            ("components", "1 component"),
            ("stories", "1 story"),
        ):
            with self.subTest(unit=unit):
                self.assertEqual(tree._noun(1, unit), one)

    def test_counts_and_more(self):
        s = draw("tree", TREE)
        self.assertIn("Library (21)", words(s))
        self.assertIn("11 components", words(s))
        self.assertIn("7 components", words(s))
        self.assertIn("3 components", words(s))
        self.assertIn("+8 more", words(s))
        self.assertIn("+4 more", words(s))
        self.assertEqual([w for w in words(s) if w.startswith("+")], ["+8 more", "+4 more"])

    def test_leaves_sit_under_their_parent_and_links_are_drawn(self):
        s = draw("tree", TREE)
        for branch in TREE["branches"]:
            box = box_of(s, branch["label"])
            ys = [text_at(s, leaf).y for leaf in branch["leaves"]]
            self.assertEqual(ys, sorted(ys))
            for leaf in branch["leaves"]:
                t = text_at(s, leaf)
                self.assertGreater(t.y, box.y + box.h)
                self.assertGreaterEqual(t.x, box.x)
                self.assertLess(t.x, box.x + box.w)
        # one link from the root to each branch and one from each branch to each leaf shown
        self.assertEqual(len(paths(s)), 3 + 9)
        self.assertFalse([p for p in paths(s) if p.arrow])

    def test_a_branch_without_a_unit_says_items(self):
        data = {"root": "R", "branches": [{"label": "A", "leaves": ["x"]}]}
        self.assertIn("1 item", words(draw("tree", data)))

    def test_one_leaf_is_singular(self):
        data = {"root": "R", "unit": "components", "branches": [{"label": "A", "leaves": ["x"]}]}
        self.assertIn("1 component", words(draw("tree", data)))
        self.assertIn("1 component", load("tree").text(data, 80, False)[1])

    def test_count_carries_its_value(self):
        s = draw("tree", TREE)
        t = text_at(s, "11 components")
        self.assertEqual(t.role, "value")
        self.assertTrue(t.attrs.get("data-value"))

    def test_text(self):
        lines = load("tree").text(TREE, 80, False)
        self.assertIn("Library (21 components)", lines[0])
        self.assertTrue(any("Numbers (11 components): bars, line, slope and 8 more" in line for line in lines))


class Structure(unittest.TestCase):
    def test_sections_run_down_in_reading_order_with_their_share(self):
        s = draw("structure", STRUCTURE)
        ys = []
        for sec in STRUCTURE["sections"]:
            ys.append(box_of(s, sec["label"]).y)
            self.assertIn(f"{sec['share']}% of the text", words(s))
        self.assertEqual(ys, sorted(ys))
        xs = {box_of(s, sec["label"]).x for sec in STRUCTURE["sections"]}
        self.assertEqual(len(xs), 1)  # one column

    def test_relations_are_labelled_and_run_to_the_side(self):
        s = draw("structure", STRUCTURE)
        col = [box_of(s, sec["label"]) for sec in STRUCTURE["sections"]]
        right = max(b.x + b.w for b in col)
        left = min(b.x for b in col)
        for rel in STRUCTURE["relations"]:
            t = sc.shape_box(text_at(s, rel["label"]))
            self.assertTrue(t.x >= right or t.x + t.w <= left, rel["label"])
        arrows = [p for p in paths(s) if p.arrow]
        self.assertEqual(len(arrows), 4 + 3)  # reading order and relations

    def test_reading_order_and_relations_differ_in_colour(self):
        s = draw("structure", STRUCTURE)
        arrows = [p for p in paths(s) if p.arrow]
        self.assertEqual(sorted({p.stroke for p in arrows}), ["ink", "sand"])

    def test_a_relation_back_up_the_column_is_a_loop(self):
        data = {**STRUCTURE, "relations": [{"from": "References", "to": "Introduction", "label": "cites"}]}
        s = draw("structure", data)
        self.assertEqual(sc.problems(s), [])
        self.assertEqual([p.role for p in paths(s)].count("loop"), 1)

    def test_no_relations(self):
        data = {"sections": STRUCTURE["sections"]}
        s = draw("structure", data)
        self.assertEqual(sc.problems(s), [])
        self.assertEqual(len([p for p in paths(s) if p.arrow]), 4)

    def test_share_carries_its_value(self):
        t = text_at(draw("structure", STRUCTURE), "41% of the text")
        self.assertTrue(t.attrs.get("data-value"))

    def test_refusals(self):
        dup = {**STRUCTURE, "sections": STRUCTURE["sections"] + [{"label": "Method", "share": 0}]}
        self.assertTrue(any("duplicate" in r and "Method" in r for r in reasons("structure", dup)))
        bad = {**STRUCTURE, "relations": [{"from": "Method", "to": "Results ", "label": "x"}]}
        found = reasons("structure", bad)
        self.assertTrue(any(r.startswith("relations[0].to: no section") and "Results" in r for r in found), found)
        same = {**STRUCTURE, "relations": [{"from": "Method", "to": "Method", "label": "x"}]}
        self.assertTrue(reasons("structure", same))
        over = {"sections": [{"label": "A", "share": 60}, {"label": "B", "share": 50}]}
        self.assertTrue(any("110" in r and "at most 100" in r for r in reasons("structure", over)))
        twice = {**STRUCTURE, "relations": STRUCTURE["relations"] + [STRUCTURE["relations"][0]]}
        self.assertTrue(reasons("structure", twice))

    def test_text(self):
        lines = load("structure").text(STRUCTURE, 80, False)
        self.assertTrue(any("Results" in line and "41%" in line for line in lines))
        self.assertTrue(any("Method" in line and "produces" in line and "Results" in line for line in lines))


class Decision(unittest.TestCase):
    def test_outcome_sits_beside_its_question_and_no_leads_down(self):
        s = draw("decision", DECISION)
        qs = [box_of(s, q["label"]) for q in DECISION["questions"]]
        for q, box in zip(DECISION["questions"], qs, strict=True):
            out = box_of(s, q["yes"])
            self.assertAlmostEqual(out.y + out.h / 2, box.y + box.h / 2, delta=0.5)
            self.assertGreater(out.x, box.x + box.w)
        self.assertEqual([b.y for b in qs], sorted(b.y for b in qs))
        final = box_of(s, "Bars or dots")
        self.assertGreater(final.y, qs[-1].y + qs[-1].h)

    def test_branches_are_labelled(self):
        s = draw("decision", DECISION)
        self.assertEqual(words(s).count("yes"), 3)
        self.assertEqual(words(s).count("no"), 3)
        arrows = [p for p in paths(s) if p.arrow] + [x for x in s.shapes if isinstance(x, sc.Line) and x.arrow]
        self.assertEqual(len(arrows), 6)

    def test_highlighting_an_outcome(self):
        s = draw("decision", DECISION, ["Slope"])
        lit = terracotta_shapes(s)
        self.assertEqual(len(lit), 1)
        self.assertEqual((lit[0].x, lit[0].y), (box_of(s, "Slope").x, box_of(s, "Slope").y))

    def test_outcomes_carry_their_value(self):
        t = text_at(draw("decision", DECISION), "Table")
        self.assertTrue(t.attrs.get("data-value"))

    def test_text(self):
        lines = load("decision").text(DECISION, 80, False)
        self.assertTrue(any("Exact values needed?" in line and "Table" in line for line in lines))
        self.assertTrue(any("Bars or dots" in line for line in lines))
        last = [line for line in lines if "Line" not in line and "Table" not in line and "Slope" in line]
        self.assertTrue(last and "No: Bars or dots" in last[0], last)
        self.assertFalse(any("next question" in line for line in lines[2:3]))


class Timeline(unittest.TestCase):
    def test_a_short_interval_at_the_start_of_years_stays_inside_the_frame(self):
        # The verifier's case: in year mode the tick labels are short, so the interval's length text set the margin.
        for days in (2, 4, 12):
            data = {
                "events": [{"date": "2026-01-01", "label": "A"}, {"date": "2030-02-09", "label": "Z"}],
                "interval": {
                    "from": "2026-01-01",
                    "to": str(date(2026, 1, 1).toordinal() and date.fromordinal(date(2026, 1, 1).toordinal() + days)),
                },
            }
            for width in (240, 300, 600):
                with self.subTest(days=days, width=width):
                    self.assertEqual(sc.problems(draw("timeline", data, frame=sc.Box(0, 0, width, 320))), [])

    def markers(self, s):
        return [c for c in s.shapes if isinstance(c, sc.Circle)]

    def test_events_are_spaced_by_date(self):
        s = draw("timeline", TIMELINE)
        xs = [c.cx for c in sorted(self.markers(s), key=lambda c: c.cx)]
        self.assertEqual(len(xs), 5)
        days = [0, 3, 7, 14, 15]
        for x, d in zip(xs, days, strict=True):
            self.assertAlmostEqual((x - xs[0]) / (xs[-1] - xs[0]), d / 15, places=2)

    def test_tick_labels_have_dates_and_no_event_label_sits_on_them(self):
        s = draw("timeline", TIMELINE)
        ticks = [t for t in texts(s) if t.role == "tick"]
        self.assertGreaterEqual(len(ticks), 3)
        self.assertTrue(all(t.text.split()[1] == "Nov" for t in ticks), [t.text for t in ticks])
        self.assertEqual(sc.problems(s), [])
        tick_boxes = [sc.shape_box(t) for t in ticks]
        for t in texts(s):
            if t.role == "tick" or t.role == "interval":
                continue
            b = sc.shape_box(t)
            for k in tick_boxes:
                self.assertTrue(b.x + b.w < k.x or k.x + k.w < b.x or b.y + b.h < k.y or k.y + k.h < b.y, t.text)

    def test_labels_sit_above_and_below_the_axis(self):
        s = draw("timeline", TIMELINE)
        axis = [x for x in s.shapes if isinstance(x, sc.Line) and x.role == "axis" and x.y1 == x.y2]
        self.assertTrue(axis)
        y = axis[0].y1
        ys = [text_at(s, e["label"]).y for e in TIMELINE["events"]]
        self.assertTrue(any(v < y for v in ys))

    def test_interval_bracket_and_length(self):
        s = draw("timeline", TIMELINE)
        t = text_at(s, "12 days")
        self.assertEqual(t.role, "interval")
        xs = sorted(c.cx for c in self.markers(s))
        brackets = [p for p in paths(s) if p.role == "interval"]
        self.assertEqual(len(brackets), 1)
        px = [p[0] for p in brackets[0].points]
        self.assertAlmostEqual(min(px), xs[1], places=1)
        self.assertAlmostEqual(max(px), xs[-1], places=1)
        self.assertEqual(len(brackets[0].points), 4)  # end ticks and the span

    def test_interval_length_is_singular_for_one_day(self):
        data = {**TIMELINE, "interval": {"from": "2026-11-27", "to": "2026-11-28"}}
        self.assertIn("1 day", words(draw("timeline", data)))

    def test_no_interval(self):
        data = {"events": TIMELINE["events"]}
        s = draw("timeline", data)
        self.assertEqual(sc.problems(s), [])
        self.assertFalse([t for t in texts(s) if t.role == "interval"])

    def test_one_event_and_one_date(self):
        s = draw("timeline", {"events": [{"date": "2026-11-13", "label": "Only"}]})
        self.assertEqual(sc.problems(s), [])
        s = draw("timeline", {"events": [{"date": "2026-11-13", "label": "A"}, {"date": "2026-11-13", "label": "B"}]})
        self.assertEqual(sc.problems(s), [])

    def test_a_year_in_the_tick_labels_when_the_range_crosses_years(self):
        data = {"events": [{"date": "2026-11-13", "label": "A"}, {"date": "2027-03-01", "label": "B"}]}
        ticks = [t.text for t in texts(draw("timeline", data)) if t.role == "tick"]
        self.assertTrue(ticks and all(t.split()[-1].isdigit() and len(t.split()) == 3 for t in ticks), ticks)

    def test_highlight_names_an_event_or_the_interval(self):
        s = draw("timeline", TIMELINE, ["Canvas chosen"])
        self.assertEqual(text_at(s, "Canvas chosen").weight, 700)
        self.assertEqual(len([c for c in self.markers(s) if c.stroke == "terracotta"]), 1)
        s = draw("timeline", TIMELINE, ["interval"])
        self.assertEqual([p.stroke for p in paths(s) if p.role == "interval"], ["terracotta"])
        self.assertEqual(terracotta_shapes(draw("timeline", TIMELINE)), [])

    def test_markers_carry_their_value(self):
        s = draw("timeline", TIMELINE)
        values = [c.attrs.get("data-value") for c in self.markers(s)]
        self.assertTrue(all(values))
        self.assertTrue(any("2026-11-16" in v and "Slide deck live" in v for v in values))

    def test_dense_events_are_placed_without_collisions(self):
        events = [{"date": f"2026-11-{d:02d}", "label": f"Event number {d} with a long label"} for d in range(1, 29)]
        s = draw("timeline", {"events": events, "interval": {"from": "2026-11-03", "to": "2026-11-20"}})
        self.assertEqual(sc.problems(s), [])

    def test_year_ticks_for_spans_over_three_years(self):
        events = [
            {"date": "1950-03-04", "label": "Start"},
            {"date": "1987-06-01", "label": "Middle"},
            {"date": "2022-11-30", "label": "End"},
        ]
        s = draw("timeline", {"events": events})
        self.assertEqual(sc.problems(s), [])
        ticks = [t.text for t in texts(s) if t.role == "tick"]
        self.assertGreaterEqual(len(ticks), 3)
        self.assertTrue(all(t.isdigit() and len(t) == 4 for t in ticks), ticks)
        self.assertTrue(all(int(t) % 5 == 0 for t in ticks), ticks)
        xs = {int(t.text): t.x for t in texts(s) if t.role == "tick"}
        a, b = sorted(xs)[:2]
        mark = {round(c.cx, 1): c for c in self.markers(s)}
        first, last = min(mark), max(mark)
        per_day = (last - first) / (date(2022, 11, 30) - date(1950, 3, 4)).days
        self.assertAlmostEqual(xs[b] - xs[a], (date(b, 1, 1) - date(a, 1, 1)).days * per_day, delta=0.5)

    def test_month_ticks_for_spans_of_a_few_months(self):
        events = [{"date": "2026-01-10", "label": "A"}, {"date": "2026-06-20", "label": "B"}]
        s = draw("timeline", events and {"events": events})
        self.assertEqual(sc.problems(s), [])
        ticks = [t.text for t in texts(s) if t.role == "tick"]
        self.assertGreaterEqual(len(ticks), 3)
        self.assertTrue(all(t in ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul") for t in ticks), ticks)

    def test_the_latest_labels_end_at_their_stem_so_the_frame_does_not_overhang(self):
        events = [
            {"date": "2026-11-01", "label": "First"},
            {"date": "2026-11-28", "label": "The very last event of them all"},
        ]
        s = draw("timeline", {"events": events})
        t = text_at(s, "The very last event of them all")
        self.assertEqual(t.anchor, "end")
        self.assertEqual(s.frame.w, load("timeline").SIZE[0])
        self.assertEqual(sc.problems(s), [])
        self.assertEqual(text_at(s, "First").anchor, "start")

    def test_a_narrow_frame_grows_instead_of_failing(self):
        mod = load("timeline")
        for seed in (54, 3):
            rng = random.Random(seed)
            for _ in range(10):
                data = mod.sample(rng)
                for w in (240, 300):
                    s = mod.scene(data, sc.Box(0, 0, w, 300), [])
                    self.assertGreaterEqual(s.frame.w, w)
                    self.assertEqual(sc.problems(s), [])

    def test_refusals(self):
        bad = {"events": [{"date": "2026-02-30", "label": "A"}]}
        self.assertTrue(any(r.startswith("events[0].date") and "2026-02-30" in r for r in reasons("timeline", bad)))
        back = {**TIMELINE, "interval": {"from": "2026-11-28", "to": "2026-11-16"}}
        self.assertTrue(any(r.startswith("interval") and "after" in r for r in reasons("timeline", back)))
        odd = {**TIMELINE, "interval": {"from": "2026-13-01", "to": "2026-11-16"}}
        self.assertTrue(any(r.startswith("interval.from") for r in reasons("timeline", odd)))

    def test_text(self):
        lines = load("timeline").text(TIMELINE, 80, False)
        self.assertEqual(lines[0].split()[0], "2026-11-13")
        self.assertTrue(any("12 days" in line and "2026-11-16" in line and "2026-11-28" in line for line in lines))


class NarrowFrames(unittest.TestCase):
    def test_every_kind_draws_cleanly_in_a_narrow_frame(self):
        for kind in KINDS:
            mod = load(kind)
            drawn = {}
            for seed, n in sweep.cases([(s, i) for s in range(30) for i in range(10)], key=lambda c: c[0]):
                if seed not in drawn:
                    rng = random.Random(seed)
                    drawn[seed] = [mod.sample(rng) for _ in range(10)]
                data = drawn[seed][n]
                for w in (240, 300):
                    with self.subTest(kind=kind, seed=seed, n=n, w=w):
                        s = mod.scene(data, sc.Box(0, 0, w, 300), [])
                        self.assertGreaterEqual(s.frame.w, w)
                        self.assertEqual(sc.problems(s), [])


class Labels(unittest.TestCase):
    def test_plausible_labels_draw_cleanly(self):
        cases = {
            "tree": {
                "root": "Everything the library holds",
                "unit": "components",
                "branches": [
                    {"label": "Numbers over time and by group", "leaves": ["Segmented bars with a pending round"] * 3}
                ]
                * 3,
            },
            "structure": {
                "sections": [
                    {"label": "Introduction and the research question", "share": 10},
                    {"label": "Method", "share": 30},
                    {"label": "Results", "share": 60},
                ],
                "relations": [
                    {
                        "from": "Introduction and the research question",
                        "to": "Results",
                        "label": "raises the question it answers",
                    }
                ],
            },
            "decision": {
                "questions": [
                    {"label": "Does the reader need exact values?", "yes": "Table with the values"},
                    {"label": "Do the values change over time?", "yes": "Line"},
                ],
                "otherwise": "Bars or dots",
            },
            "timeline": {
                "events": [
                    {"date": "2026-11-13", "label": "Component research finished"},
                    {"date": "2026-11-14", "label": "Canvas chosen as the structure"},
                    {"date": "2026-11-28", "label": "Library built"},
                ],
                "interval": {"from": "2026-11-13", "to": "2026-11-28"},
            },
        }
        for kind, data in cases.items():
            with self.subTest(kind=kind):
                self.assertEqual(schema.validate_instance(data, load(kind).SCHEMA, {}), [])
                self.assertEqual(reasons(kind, data), [])
                self.assertEqual(sc.problems(draw(kind, data)), [])

    def test_a_run_of_wide_letters_is_refused_with_how_much_shorter(self):
        wm = "WM" * 20
        cases = {
            "tree": ({"root": "R", "branches": [{"label": wm, "leaves": []}]}, "branches[0].label"),
            "structure": ({"sections": [{"label": wm, "share": 1}]}, "sections[0].label"),
            "decision": ({"questions": [{"label": wm, "yes": "A"}], "otherwise": "B"}, "questions[0].label"),
            "timeline": ({"events": [{"date": "2026-11-13", "label": wm}]}, "events[0].label"),
        }
        for kind, (data, path) in cases.items():
            with self.subTest(kind=kind):
                found = reasons(kind, data)
                self.assertTrue(
                    any(r.startswith(path) and "units wide" in r and "shorten it by about" in r for r in found), found
                )


if __name__ == "__main__":
    unittest.main()
