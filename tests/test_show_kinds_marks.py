"""Tests for the show-better kinds matrix, sets, adjacency, table and figure (T4 of the canvas build).

Each kind is a module in `better_ai.show.components` with the component-module API (KIND, NAME, TASK, SIZE, LIMITS,
SCHEMA, check, scene, text, sample). What is checked here:

- the API, and that `sample(rng)` gives data the schema and `check` accept, within LIMITS;
- 300 samples (seeds 0..29) per kind, some at every limit, give a scene with no geometry problem and an SVG that parses;
- the drawing rules: palette colours only (the scene refuses others), terracotta only on the items the point names and
  only as an outline, round marks as `Mark`, no arrow glyph in any text, a 6-unit margin (the geometry check);
- the matrix: a mark per cell, notes, unknown as a dashed ring, rows under group headings, tags on rows, counts under
  each option, 60 rows and 12 options; the other kinds' own structure; the refusals of `check`; the text equivalents.
"""

import copy
import random
import re
import sys
import unittest
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import sweep  # noqa: E402

from better_ai import schema  # noqa: E402
from better_ai.show import registry, spec  # noqa: E402
from better_ai.show import scene as sc  # noqa: E402

KINDS = ["matrix", "sets", "adjacency", "table", "figure"]
ARROW_GLYPHS = set("→←↑↓↔⇒⇐⇑⇓⟶⟵➔➜➝➞▶◀▲▼")


def load(kind):
    import importlib

    return importlib.import_module(f"better_ai.show.components.{kind}")


def random_sample(mod, seed, n):
    """The n-th sample of the generator seeded `seed`."""
    rng = random.Random(seed)
    for _ in range(n):
        mod.sample(rng)
    return mod.sample(rng)


def frame_of(mod):
    return sc.Box(0, 0, *mod.SIZE)


def problems_of(mod, data, point=()):
    return sc.problems(mod.scene(data, frame_of(mod), list(point)))


def texts(scene):
    return [s for s in scene.shapes if isinstance(s, sc.Text)]


def terracotta_shapes(scene):
    return [s for s in scene.shapes if "highlight" in (getattr(s, "fill", None), getattr(s, "stroke", None))]


MATRIX = {
    "options": ["Harbor", "Lantern", "Quill"],
    "uses": [{"id": "v", "label": "Compare versions"}, {"id": "j", "label": "Grade with a judge"}],
    "groups": [
        {
            "title": "Running",
            "rows": [
                {
                    "label": "Runs the agent headless",
                    "tags": ["v", "j"],
                    "cells": [{"mark": "yes"}, {"mark": "partly", "note": "needs a wrapper"}, {"mark": "no"}],
                },
                {"label": "Resumes a stopped run", "cells": [{"mark": "unknown"}, {"mark": "yes"}, {"mark": "no"}]},
            ],
        },
        {
            "title": "Grading",
            "rows": [
                {
                    "label": "LLM judge with a rubric",
                    "tags": ["j"],
                    "cells": [{"mark": "yes"}, {"mark": "yes"}, {"mark": "partly", "note": "fixed rubric"}],
                }
            ],
        },
    ],
}
SETS = {
    "sets": ["asks a question", "edits files", "runs tests"],
    "items": [
        {"label": "case 1", "in": ["asks a question", "edits files", "runs tests"]},
        {"label": "case 2", "in": ["edits files"]},
        {"label": "case 3", "in": []},
    ],
}
ADJ = {
    "verb": "uses",
    "entities": ["page", "records", "show", "code"],
    "links": [
        {"from": "show", "to": "page"},
        {"from": "show", "to": "records"},
        {"from": "code", "to": "show"},
    ],
}
TABLE = {
    "columns": [{"label": "Model"}, {"label": "Runs", "numeric": True}, {"label": "Cost per run", "numeric": True}],
    "rows": [["Opus", "120", "$0.84"], ["Sonnet", "140", "$0.31"], ["Haiku", "160", "$0.08"]],
}
FIGURE = {
    "value": "47%",
    "label": "chose the canvas this month",
    "compare": {"value": "39%", "label": "last month"},
    "difference": "+8 points",
}
EXAMPLES = {"matrix": MATRIX, "sets": SETS, "adjacency": ADJ, "table": TABLE, "figure": FIGURE}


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

    def test_examples_are_valid(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                mod = load(kind)
                self.assertEqual(schema.validate_instance(EXAMPLES[kind], mod.SCHEMA, {}), [])
                self.assertEqual(mod.check(EXAMPLES[kind], "data"), [])


class Samples(unittest.TestCase):
    def test_300_samples_pass_every_check(self):
        """Each kind: 300 samples (10 from each of seeds 0..29), small ones and ones at the limits, pass the schema,
        `check`, the shared limits (T3's `spec.limit_problems`, with the kind's own limits) and `scene.problems`, and
        no text ends in an ellipsis."""
        picked = sweep.cases([(s, i) for s in range(30) for i in range(10)], key=lambda c: c[0])
        for kind in KINDS:
            mod = load(kind)
            limits = registry.limits_of(mod)
            for seed, n in picked:
                data = random_sample(mod, seed, n)
                with self.subTest(kind=kind, seed=seed, n=n):
                    self.assertEqual(schema.validate_instance(data, mod.SCHEMA, {}), [])
                    self.assertEqual(mod.check(data, "data"), [])
                    self.assertEqual(spec.limit_problems("data", data, limits), [])
                    scene = mod.scene(data, frame_of(mod), [])
                    self.assertEqual(sc.problems(scene), [])
                    self.assertFalse([t.text for t in texts(scene) if t.text.endswith(("…", "..."))])
                    ET.fromstring(sc.to_svg(scene, "x"))
                    self.assertTrue(all(isinstance(line, str) for line in mod.text(data, 80, False)))

    def test_samples_reach_the_limits(self):
        for kind in KINDS:
            mod = load(kind)
            rng = random.Random(0)
            seen = [mod.sample(rng) for _ in range(120)]
            if kind == "matrix":
                self.assertTrue(any(len(d["options"]) == 12 for d in seen))
                self.assertTrue(any(sum(len(g["rows"]) for g in d["groups"]) == 60 for d in seen))
            if kind == "adjacency":
                self.assertTrue(any(len(d["links"]) == 900 for d in seen))
            if kind == "figure":
                self.assertTrue(any(len(d.get("compare", {}).get("value", "")) == 20 for d in seen))
            if kind == "table":
                self.assertTrue(any(len(d["rows"]) == 30 and len(d["columns"]) == 8 for d in seen))
            if kind == "sets":
                self.assertTrue(any(len(d["items"]) == 30 and len(d["sets"]) == 6 for d in seen))

    def test_samples_vary(self):
        for kind in KINDS:
            mod = load(kind)
            rng = random.Random(7)
            sizes = {len(str(mod.sample(rng))) for _ in range(60)}
            self.assertGreater(len(sizes), 20, kind)

    def test_samples_stay_within_the_limits(self):
        label = 40
        rng = random.Random(11)
        for _ in range(200):
            m = load("matrix").sample(rng)
            rows = [r for g in m["groups"] for r in g["rows"]]
            self.assertLessEqual(len(rows), 60)
            self.assertLessEqual(len(m["options"]), 12)
            for r in rows:
                self.assertLessEqual(len(r["label"]), label)
                for c in r["cells"]:
                    self.assertLessEqual(len(c.get("note", "").split()), 8)

    def test_largest_matrix_draws_without_problems(self):
        mod = load("matrix")
        options = [f"Option {i}" for i in range(12)]
        rows = [
            {
                "label": f"Criterion {i} with a long wrapping name",
                "tags": ["v"] if i % 2 else [],
                "cells": [{"mark": "partly", "note": "one two three four five six seven eight"} for _ in options],
            }
            for i in range(60)
        ]
        data = {"options": options, "uses": [{"id": "v", "label": "Use"}], "groups": [{"title": "All", "rows": rows}]}
        self.assertEqual(schema.validate_instance(data, mod.SCHEMA, {}), [])
        self.assertEqual(mod.check(data, "data"), [])
        self.assertEqual(problems_of(mod, data), [])


class DrawingRules(unittest.TestCase):
    def test_no_arrow_glyph_in_any_text(self):
        for kind in KINDS:
            mod = load(kind)
            rng = random.Random(3)
            for _ in range(60):
                s = mod.scene(mod.sample(rng), frame_of(mod), [])
                for t in texts(s):
                    self.assertFalse(ARROW_GLYPHS & set(t.text), (kind, t.text))

    def test_terracotta_only_on_the_point_and_only_as_an_outline(self):
        points = {
            "matrix": ["Lantern"],
            "sets": ["case 1"],
            "adjacency": ["records"],
            "table": ["Haiku / Cost per run"],
            "figure": ["value"],
        }
        for kind in KINDS:
            mod = load(kind)
            with self.subTest(kind=kind):
                self.assertEqual(terracotta_shapes(mod.scene(EXAMPLES[kind], frame_of(mod), [])), [])
                self.assertEqual(
                    [t for t in texts(mod.scene(EXAMPLES[kind], frame_of(mod), points[kind])) if t.fill == "highlight"],
                    [],
                )
                drawn = terracotta_shapes(mod.scene(EXAMPLES[kind], frame_of(mod), points[kind]))
                self.assertTrue(drawn)
                for s in drawn:
                    self.assertTrue(isinstance(s, (sc.Rect, sc.Line)), s)
                    if isinstance(s, sc.Rect):
                        self.assertIsNone(s.fill)

    def test_a_point_that_names_nothing_draws_no_terracotta(self):
        for kind in KINDS:
            mod = load(kind)
            self.assertEqual(terracotta_shapes(mod.scene(EXAMPLES[kind], frame_of(mod), ["no such item"])), [], kind)

    def test_the_scene_frame_holds_every_shape_with_a_margin(self):
        for kind in KINDS:
            mod = load(kind)
            s = mod.scene(EXAMPLES[kind], frame_of(mod), [])
            for shape, b in s.boxes():
                self.assertGreaterEqual(b.x, s.frame.x + 6 - 1e-6, (kind, shape))
                self.assertGreaterEqual(b.y, s.frame.y + 6 - 1e-6, (kind, shape))
                self.assertLessEqual(b.x + b.w, s.frame.x + s.frame.w - 6 + 1e-6, (kind, shape))
                self.assertLessEqual(b.y + b.h, s.frame.y + s.frame.h - 6 + 1e-6, (kind, shape))

    def test_the_scene_is_at_least_as_wide_as_the_frame(self):
        for kind in KINDS:
            mod = load(kind)
            s = mod.scene(EXAMPLES[kind], frame_of(mod), [])
            self.assertGreaterEqual(s.frame.w, mod.SIZE[0] - 1e-6, kind)


class PlausibleLabels(unittest.TestCase):
    """Ordinary text at ordinary length is never refused (D14): it passes the schema, `check`, the shared limits and the
    geometry checks."""

    def passes(self, kind, data, point=()):
        mod = load(kind)
        self.assertEqual(schema.validate_instance(data, mod.SCHEMA, {}), [])
        self.assertEqual(mod.check(data, "data"), [])
        self.assertEqual(spec.limit_problems("data", data, registry.limits_of(mod)), [])
        self.assertEqual(problems_of(mod, data, point), [])

    def test_matrix(self):
        names = ["Tessera Cloud", "Harbor Enterprise", "Lantern", "Quill for teams"]
        rows = [
            {
                "label": label,
                "cells": [{"mark": "partly", "note": "only on the paid plan, not in trials"} for _ in names],
            }
            for label in ("Runs the agent headless in CI", "Compares two skill versions side by side")
        ]
        data = {"options": names, "groups": [{"title": "Running and comparing", "rows": rows}]}
        self.passes("matrix", data, ["Tessera Cloud"])

    def test_sets_adjacency_table_figure(self):
        self.passes(
            "sets",
            {
                "sets": ["asks a question", "edits files in the repo"],
                "items": [{"label": "Case 12: the long run", "in": ["asks a question"]}],
            },
        )
        self.passes(
            "adjacency",
            {
                "verb": "depends on",
                "entities": ["records", "page shell", "show-better"],
                "links": [{"from": "show-better", "to": "page shell"}],
            },
        )
        self.passes(
            "table",
            {
                "columns": [{"label": "Model"}, {"label": "Cost per run (USD)", "numeric": True}],
                "rows": [["Opus, extended thinking", "$0.84"], ["Haiku", "$0.08"]],
            },
            ["Haiku / Cost per run (USD)"],
        )
        self.passes(
            "figure",
            {
                "value": "47%",
                "label": "chose the canvas this month",
                "compare": {"value": "39%", "label": "last month"},
                "difference": "+8 points",
            },
        )


class Matrix(unittest.TestCase):
    def scene(self, data=MATRIX, point=()):
        mod = load("matrix")
        return mod.scene(data, frame_of(mod), list(point))

    def test_a_round_mark_per_cell_with_its_value(self):
        marks = [s for s in self.scene().shapes if isinstance(s, sc.Mark)]
        cells = [m for m in marks if "data-option" in m.attrs]
        self.assertEqual(len(cells), 9)
        self.assertEqual(sorted({m.mark for m in cells}), ["no", "partly", "unknown", "yes"])
        options = MATRIX["options"]
        rows = [r["label"] for g in MATRIX["groups"] for r in g["rows"]]
        for m in cells:
            self.assertEqual(m.attrs["data-mark"], m.mark)
            row, option = rows[int(m.attrs["data-row"])], options[int(m.attrs["data-option"])]
            self.assertEqual(m.attrs["data-value"], f"{row}, {option}: {m.mark}")

    def test_unknown_is_a_dashed_ring_apart_from_no(self):
        svg = sc.to_svg(self.scene(), "x")
        self.assertIn('stroke-dasharray="3 2.5"', svg)
        ring = [m for m in self.scene().shapes if isinstance(m, sc.Mark) and m.mark == "unknown"]
        self.assertEqual(len(ring), 2)  # one in a cell and one in the key
        self.assertNotIn(sc.PALETTE["highlight-text"], re.findall(r"<circle[^>]*stroke-dasharray[^>]*>", svg)[0])

    def test_a_note_is_drawn_in_its_cell(self):
        words = [t.text for t in texts(self.scene())]
        self.assertTrue(any("wrapper" in w for w in words))
        self.assertTrue(any("rubric" in w for w in words))

    def test_the_tags_of_a_row_keep_each_use_id_whole_A16(self):
        data = copy.deepcopy(MATRIX)
        data["uses"] = [{"id": "mobile app", "label": "Mobile"}, {"id": "a,b é", "label": "Both"}]
        data["groups"][0]["rows"][0]["tags"] = ["mobile app", "a,b é"]
        for group in data["groups"]:
            for row in group["rows"][1:] if group is data["groups"][0] else group["rows"]:
                row["tags"] = []
        scene = load("matrix").scene(data, sc.Box(0, 0, 760, 600), [])
        row = next(s for s in scene.shapes if isinstance(s, sc.Rect) and s.role == "filter-row")
        self.assertEqual([urllib.parse.unquote(t) for t in row.attrs["data-tags"].split(" ")], ["mobile app", "a,b é"])

    def test_rows_sit_under_group_headings_in_order(self):
        t = texts(self.scene())
        heads = [x for x in t if x.role == "group"]
        self.assertEqual([h.text for h in heads], ["Running", "Grading"])
        rows = {x.text: x for x in t if x.role == "row-label"}
        self.assertLess(heads[0].y, rows["Runs the agent headless"].y)
        self.assertLess(rows["Resumes a stopped run"].y, heads[1].y)
        self.assertLess(heads[1].y, rows["LLM judge with a rubric"].y)

    def test_every_row_carries_its_tags_for_the_filter(self):
        rows = [s for s in self.scene().shapes if isinstance(s, sc.Rect) and s.role == "filter-row"]
        self.assertEqual([r.attrs["data-tags"] for r in rows], ["v j", "", "j"])
        uses = [s for s in self.scene().shapes if isinstance(s, sc.Rect) and s.role == "filter-use"]
        self.assertEqual([u.attrs["data-use"] for u in uses], ["all", "v", "j"])

    def test_a_count_line_under_each_option_header(self):
        counts = [t for t in texts(self.scene()) if t.role == "filter-count"]
        self.assertEqual([c.attrs["data-option"] for c in counts], ["0", "1", "2"])
        self.assertEqual(
            [c.text for c in counts], ["2 yes, 0 partly of 3", "2 yes, 1 partly of 3", "0 yes, 1 partly of 3"]
        )
        heads = {t.text: t for t in texts(self.scene()) if t.role == "option"}
        for i, c in enumerate(counts):
            self.assertGreater(c.y, heads[MATRIX["options"][i]].y)

    def test_a_highlighted_option_or_row_is_outlined(self):
        for name in ("Lantern", "Resumes a stopped run"):
            drawn = terracotta_shapes(self.scene(point=[name]))
            self.assertEqual(len(drawn), 1, name)
            self.assertIsNone(drawn[0].fill)

    def test_check_refuses_what_the_drawing_cannot_place(self):
        mod = load("matrix")

        def bad(change):
            data = copy.deepcopy(MATRIX)
            change(data)
            return mod.check(data, "data")

        short = bad(lambda d: d["groups"][0]["rows"][0]["cells"].pop())
        self.assertEqual([p[0] for p in short], ["groups[0].rows[0].cells"])
        data = copy.deepcopy(MATRIX)
        data["groups"][0]["rows"][0]["cells"][1]["note"] = "one two three four five six seven eight nine"
        found = spec.limit_problems("data", data, registry.limits_of(mod))
        self.assertEqual([p[0] for p in found], ["data.groups[0].rows[0].cells[1].note"])
        tag = bad(lambda d: d["groups"][0]["rows"][0].update(tags=["x"]))
        self.assertEqual([p[0] for p in tag], ["groups[0].rows[0].tags[0]"])
        self.assertIn("v", tag[0][2])
        dup = bad(lambda d: d["options"].append("Harbor"))
        self.assertTrue(dup)
        for p in short + tag + dup:
            self.assertEqual(len(p), 3)

    def test_text_lists_groups_rows_and_marks(self):
        lines = load("matrix").text(MATRIX, 80, False)
        joined = "\n".join(lines)
        for word in ("Running", "Grading", "Runs the agent headless", "needs a wrapper", "unknown", "Lantern"):
            self.assertIn(word, joined)
        self.assertTrue(any(line.startswith("- ") for line in load("matrix").text(MATRIX, 80, True)))


class Sets(unittest.TestCase):
    def test_a_yes_or_no_mark_per_item_and_set(self):
        mod = load("sets")
        marks = [s for s in mod.scene(SETS, frame_of(mod), []).shapes if isinstance(s, sc.Mark)]
        self.assertEqual(len(marks), 9)
        self.assertEqual(sorted(m.mark for m in marks), ["no"] * 5 + ["yes"] * 4)
        self.assertTrue(
            all(m.attrs["data-value"] == f"{m.attrs['data-item']}, {m.attrs['data-set']}: {m.mark}" for m in marks)
        )

    def test_check_refuses_a_set_that_does_not_exist(self):
        mod = load("sets")
        found = mod.check({"sets": ["a", "b"], "items": [{"label": "x", "in": ["c"]}]}, "data")
        self.assertEqual([p[0] for p in found], ["items[0].in[0]"])
        self.assertIn("a", found[0][2])

    def test_text_names_the_sets_of_each_item(self):
        lines = load("sets").text(SETS, 80, False)
        self.assertTrue(any("case 1" in x and "runs tests" in x for x in lines))


class Adjacency(unittest.TestCase):
    def test_filled_cells_are_the_links_and_the_caption_sits_above_the_grid(self):
        mod = load("adjacency")
        s = mod.scene(ADJ, frame_of(mod), [])
        filled = [r for r in s.shapes if isinstance(r, sc.Rect) and r.fill == "series-1"]
        self.assertEqual(len(filled), 3)
        self.assertTrue(all("data-value" in r.attrs for r in filled))
        caption = [t for t in texts(s) if t.role == "caption"]
        self.assertEqual([c.text for c in caption], ["a filled cell: the row uses the column"])
        self.assertLess(caption[0].y, min(r.y for r in filled))
        cells = [r for r in s.shapes if isinstance(r, sc.Rect) and r.role == "cell"]
        self.assertEqual(len(cells), 16)

    def test_check_refuses_a_link_to_an_entity_that_does_not_exist(self):
        mod = load("adjacency")
        found = mod.check({"verb": "uses", "entities": ["a", "b"], "links": [{"from": "a", "to": "z"}]}, "data")
        self.assertEqual([p[0] for p in found], ["links[0].to"])
        self.assertIn("a, b", found[0][2])

    def test_text_lists_each_entity_with_what_it_links_to(self):
        lines = load("adjacency").text(ADJ, 80, False)
        self.assertTrue(any("show" in x and "page" in x and "records" in x for x in lines))


class Table(unittest.TestCase):
    def test_numeric_columns_are_right_aligned(self):
        mod = load("table")
        t = texts(mod.scene(TABLE, frame_of(mod), []))
        by = {x.text: x for x in t}
        self.assertEqual(by["Opus"].anchor, "start")
        self.assertEqual(by["120"].anchor, "end")
        self.assertEqual(by["$0.84"].anchor, "end")
        self.assertEqual(by["Cost per run"].anchor, "end")
        self.assertEqual(by["$0.84"].attrs["data-value"], "Opus, Cost per run: $0.84")

    def test_the_highlighted_cell_is_outlined(self):
        mod = load("table")
        s = mod.scene(TABLE, frame_of(mod), ["Haiku / Cost per run"])
        outline = terracotta_shapes(s)
        self.assertEqual(len(outline), 1)
        cell = [t for t in texts(s) if t.text == "$0.08"][0]
        box = sc.shape_box(cell)
        o = sc.shape_box(outline[0])
        self.assertTrue(o.x <= box.x and o.y <= box.y and o.x + o.w >= box.x + box.w and o.y + o.h >= box.y + box.h)

    def test_check_refuses_a_row_of_the_wrong_length(self):
        mod = load("table")
        found = mod.check({"columns": [{"label": "a"}, {"label": "b"}], "rows": [["x"]]}, "data")
        self.assertEqual([p[0] for p in found], ["rows[0]"])

    def test_text_is_a_table(self):
        lines = load("table").text(TABLE, 80, True)
        self.assertTrue(any("Haiku" in x and "$0.08" in x for x in lines))


class Figure(unittest.TestCase):
    def test_the_figure_is_big_and_its_comparison_smaller(self):
        mod = load("figure")
        t = {x.text: x for x in texts(mod.scene(FIGURE, frame_of(mod), []))}
        self.assertGreater(t["47%"].size, 2 * t["39%"].size - 1)
        self.assertGreater(t["39%"].size, t["last month"].size)
        self.assertIn("+8 points", t)
        self.assertIn("chose the canvas this month", t)
        self.assertEqual(t["47%"].attrs["data-value"], "chose the canvas this month: 47%")

    def test_a_figure_alone_has_no_comparison(self):
        mod = load("figure")
        data = {"value": "12 days", "label": "from the deck to the canvas"}
        self.assertEqual(problems_of(mod, data), [])
        self.assertEqual(len(texts(mod.scene(data, frame_of(mod), []))), 2)

    def test_a_long_figure_shrinks_to_fit(self):
        mod = load("figure")
        data = {"value": "1,234,567,890,123 requests", "label": "x"}
        self.assertEqual(problems_of(mod, data), [])

    def test_text_reads_the_figure_and_its_comparison(self):
        lines = load("figure").text(FIGURE, 80, False)
        joined = " ".join(lines)
        for word in ("47%", "39%", "last month", "+8 points"):
            self.assertIn(word, joined)


if __name__ == "__main__":
    unittest.main()
