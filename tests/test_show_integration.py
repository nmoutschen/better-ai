"""The integration pass across show-better's kinds (T13 of the canvas build, D18): checks built from the kinds' real
scenes, not from hand-written stand-ins (lesson L5).

- Highlights: each kind says which names its `highlight` accepts (`highlights(data)`), each of them draws terracotta,
  and `spec.problems` refuses any other name with the closest match and the list.
- Shared helpers: the drawing helpers live in `components/_common.py` and the sample helpers in `components/_sample.py`,
  each defined once.
- Marks: a round mark is one `<g>` that carries its data attributes, so the matrix filter dims the whole mark; the page
  test's matrix fixture is the matrix scene's real output.
- Matrix: the filter's roles are its own (`filter-use`, `filter-row`, `filter-count`); matrix and sets values name their
  row and option.
- Quadrant: no item is drawn on a split line. Graph: `Layout.turned` lists only edges not marked loop. Colours:
  terracotta only where the point names something.

Run with `python3 tests/run.py test_show_integration`. `python3 tests/test_show_integration.py --write` rebuilds the
page test's matrix fixture from the matrix scene.
"""

import ast
import json
import random
import sys
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import sweep  # noqa: E402

from better_ai.show import docs, registry, spec  # noqa: E402
from better_ai.show import graph as gr  # noqa: E402
from better_ai.show import scene as sc  # noqa: E402

COMPONENTS = ROOT / "src" / "better_ai" / "show" / "components"
FIXTURES = ROOT / "tests" / "fixtures" / "show-canvas"
SEEDS = range(12)


def frame_of(module):
    return sc.Box(0, 0, *module.SIZE)


def record_of(kind, data, highlight=None):
    component = {"id": "c", "group": "g", "kind": kind, "point": "p", "source": "s", "data": data}
    if highlight is not None:
        component["highlight"] = highlight
    return {
        "type": "canvas",
        "at": "2026-11-28T10:00:00Z",
        "by": "test",
        "format": 1,
        "title": "t",
        "subtitle": "q",
        "lang": "en",
        "groups": [{"id": "g", "title": "G"}],
        "components": [component],
        "links": [],
    }


def hot(scene):
    """The shapes drawn in terracotta: the only colour of the point."""
    return [
        s
        for s in scene.shapes
        if "highlight" in (getattr(s, "stroke", None), getattr(s, "fill", None)) or getattr(s, "role", None) == "point"
    ]


def samples(module):
    for seed in sweep.cases(SEEDS):
        yield seed, spec.without_nulls(module.sample(random.Random(seed)))


def picked(names, rng):
    """At most six of the names: the first, the last and four others."""
    if len(names) <= 6:
        return list(names)
    return [names[0], names[-1]] + rng.sample(list(names[1:-1]), 4)


# ---------------------------------------------------------------- highlights (D18)


class Highlights(unittest.TestCase):
    def test_every_kind_lists_the_names_its_highlight_accepts(self):
        for kind, module in sorted(registry.KINDS.items()):
            with self.subTest(kind=kind):
                self.assertTrue(callable(getattr(module, "highlights", None)), f"{kind} has no highlights(data)")
                for seed, data in samples(module):
                    names = module.highlights(data)
                    self.assertIsInstance(names, list)
                    self.assertTrue(names, f"{kind} seed {seed}: no name to highlight")
                    self.assertTrue(all(isinstance(n, str) and n for n in names))

    def test_each_name_it_lists_draws_terracotta(self):
        for kind, module in sorted(registry.KINDS.items()):
            if not callable(getattr(module, "highlights", None)):
                self.fail(f"{kind} has no highlights(data)")
            for seed, data in samples(module):
                plain = len(hot(module.scene(data, frame_of(module), [])))
                for name in picked(module.highlights(data), random.Random(seed)):
                    with self.subTest(kind=kind, seed=seed, name=name):
                        lit = len(hot(module.scene(data, frame_of(module), [name])))
                        self.assertGreater(lit, plain, f"{kind}: highlight {name!r} draws nothing in terracotta")

    def test_a_name_not_in_the_list_is_refused_with_the_closest_and_the_list(self):
        data = {
            "unit": "minutes",
            "items": [{"label": "Lantern", "value": 4}, {"label": "Quill", "value": 6, "id": "q"}],
        }
        self.assertEqual(spec.problems(record_of("dotplot", data, ["Lantern", "q"]), []), [])
        found = dict(spec.problems(record_of("dotplot", data, ["Lantren", "nobody"]), []))
        self.assertIn("components[0].highlight[0]", found)
        self.assertIn("did you mean 'Lantern'?", found["components[0].highlight[0]"])
        self.assertIn("no highlight 'Lantren'", found["components[0].highlight[0]"])
        self.assertIn("components[0].highlight[1]", found)
        self.assertNotIn("did you mean", found["components[0].highlight[1]"])
        for name in ("Lantern", "Quill", "q"):
            self.assertIn(name, found["components[0].highlight[1]"])

    def test_check_on_the_command_line_names_the_highlight_and_the_closest(self):
        """The path the agent goes through (lesson L6): a spec on disk and `better.pyz check`."""
        import tempfile

        from better import call
        from test_show_spec import SKILL, UNIT, repository

        data = {"unit": "minutes", "items": [{"label": "Lantern", "value": 4}, {"label": "Quill", "value": 6}]}
        with tempfile.TemporaryDirectory() as root:
            repository(root)
            unit = Path(root, UNIT)
            unit.mkdir(parents=True)
            (unit / "spec.json").write_text(json.dumps(record_of("dotplot", data, ["Lantren"])), encoding="utf-8")
            done = call(SKILL, "check", UNIT, cwd=root)
            self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
            self.assertIn("components[0].highlight[0]: no highlight 'Lantren'; did you mean 'Lantern'?", done.stdout)
            (unit / "spec.json").write_text(json.dumps(record_of("dotplot", data, ["Lantern"])), encoding="utf-8")
            done = call(SKILL, "check", UNIT, cwd=root)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_the_kinds_docs_describe_every_kind_and_each_example_has_names(self):
        self.assertEqual(set(docs.HIGHLIGHT), set(registry.KINDS))
        for name in docs.ordered():
            module = registry.KINDS[name]
            with self.subTest(kind=name):
                self.assertTrue(module.highlights(docs.example(module)))

    def test_the_examples_hold_plain_values(self):
        """P2: no -0.0, an id referred to elsewhere is written as an id, and no example of 1 of 2."""

        def walk(value, key=None):
            if isinstance(value, dict):
                for k, v in value.items():
                    yield from walk(v, k)
            elif isinstance(value, list):
                for v in value:
                    yield from walk(v, key)
            else:
                yield key, value

        for name in docs.ordered():
            data = docs.example(registry.KINDS[name])
            with self.subTest(kind=name):
                pairs = list(walk(data))
                self.assertFalse([v for _, v in pairs if isinstance(v, float) and v == 0 and str(v).startswith("-")])
                ids = {v for k, v in pairs if k == "id"}
                self.assertTrue(all(str(v).startswith("<id") for v in ids if str(v).startswith("<")), ids)
        matrix = docs.example(registry.KINDS["matrix"])
        uses = {u["id"] for u in matrix.get("uses", [])}
        tags = {t for g in matrix["groups"] for r in g["rows"] for t in r.get("tags", [])}
        self.assertLessEqual(tags, uses)
        self.assertGreaterEqual(docs.example(registry.KINDS["units"])["total"], 3)

    def test_the_spec_format_says_highlight_is_a_list(self):
        text = (ROOT / "skills" / "show-better" / "formats" / "spec.md").read_text(encoding="utf-8")
        row = next(line for line in text.splitlines() if line.startswith("| `highlight`"))
        self.assertIn("list", row)


# ---------------------------------------------------------------- one highlight, one item


def leaves(value, path=()):
    """The path of every string in the data."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from leaves(v, (*path, k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from leaves(v, (*path, i))
    elif isinstance(value, str):
        yield path


def at(data, path):
    for key in path:
        data = data[key]
    return data


def renamed(data, path, name):
    out = json.loads(json.dumps(data))
    node = out
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = name
    return out


def small_samples(module, n=6):
    """The smallest of 60 samples, so that every optional part is likely there and each can be tried string by string."""
    found = [spec.without_nulls(module.sample(random.Random(seed))) for seed in range(60)]
    return sorted(found, key=lambda d: len(json.dumps(d)))[:n]


class OneHighlightOneItem(unittest.TestCase):
    def test_no_accepted_highlight_outlines_two_items_in_any_kind_S48(self):
        """Every kind in the registry, so a kind added later is held to it: write one item's name into any other string
        of the data; `check` then refuses the data or the highlight, or the highlight outlines what it did before.
        One exception, by name: a `decision` outcome that several questions lead to is one outcome."""
        for kind, module in sorted(registry.KINDS.items()):
            for data in small_samples(module):
                for name in picked(module.highlights(data), random.Random(1)):
                    if spec.problems(record_of(kind, data, [name]), []):
                        continue
                    before = len(hot(module.scene(data, frame_of(module), [name])))
                    used = Counter(at(data, path) for path in leaves(data))
                    for path in (p for p in leaves(data) if used[at(data, p)] == 1):  # a repeat is a reference
                        other = renamed(data, path, name)
                        try:
                            refused = spec.problems(record_of(kind, other, [name]), [])
                        except (KeyError, ValueError):
                            continue  # the string was a reference or a date: not a name
                        if refused:
                            continue
                        outcomes = [q["yes"] for q in data["questions"]] if kind == "decision" else []
                        if name in outcomes and path[-1] == "yes":
                            continue  # the `decision` exception: one more box of the same outcome
                        with self.subTest(kind=kind, name=name, path=path):
                            after = len(hot(module.scene(other, frame_of(module), [name])))
                            self.assertLessEqual(after, before, f"{name!r} now names two items")

    def test_a_highlight_that_names_two_items_is_refused_and_an_unused_repeat_is_not_S48(self):
        tree = {
            "root": "All",
            "branches": [{"label": "A", "leaves": ["notes"]}, {"label": "B", "leaves": ["notes"]}],
        }
        self.assertEqual(spec.problems(record_of("tree", tree, ["A"]), []), [])
        found = spec.problems(record_of("tree", tree, ["notes"]), [])
        self.assertEqual([f for f, _ in found], ["components[0].highlight[0]"])
        self.assertIn("'notes' names two items", found[0][1])
        table = {"columns": [{"label": "n"}, {"label": "v"}, {"label": "v"}], "rows": [["r", 1, 2]]}
        self.assertEqual(spec.problems(record_of("table", table, ["r"]), []), [])
        self.assertIn("names two items", str(spec.problems(record_of("table", table, ["r / v"]), [])))

    def test_a_decision_outcome_of_several_questions_is_one_outcome_S48(self):
        module = registry.KINDS["decision"]
        data = {
            "questions": [{"label": "Too slow?", "yes": "Reject"}, {"label": "Too dear?", "yes": "Reject"}],
            "otherwise": "Accept",
        }
        self.assertEqual(spec.problems(record_of("decision", data, ["Reject"]), []), [])
        plain = len(hot(module.scene(data, frame_of(module), [])))
        self.assertEqual(len(hot(module.scene(data, frame_of(module), ["Reject"]))) - plain, 2)
        said = module.text(data, 80, False)
        self.assertEqual(sum("Yes: Reject." in line for line in said), 2)
        for name, first, otherwise in (
            ("Too dear?", "Too dear?", "Accept"),  # an outcome and a question
            ("Reject", "Reject", "Reject"),  # an outcome and `otherwise`
            ("Too dear?", "Reject", "Too dear?"),  # a question and `otherwise`
        ):
            clash = {
                "questions": [{"label": "Too slow?", "yes": first}, data["questions"][1]],
                "otherwise": otherwise,
            }
            with self.subTest(name=name, otherwise=otherwise):
                self.assertIn("names two items", str(spec.problems(record_of("decision", clash, [name]), [])))

    def test_either_minus_sign_matches_a_name_in_every_kind_S9(self):
        table = {"columns": [{"label": "n"}, {"label": "v"}], "rows": [[-5, 1], [6, 2]]}
        tree = {"root": "All", "branches": [{"label": "change \u22123", "leaves": []}]}
        module = registry.KINDS
        for kind, data, names in (
            ("table", table, ["-5", "\u22125", "-5 / v"]),
            ("tree", tree, ["change -3", "change \u22123"]),
        ):
            plain = len(hot(module[kind].scene(data, frame_of(module[kind]), [])))
            for name in names:
                with self.subTest(kind=kind, name=name):
                    self.assertEqual(spec.problems(record_of(kind, data, [name]), []), [])
                    point = spec.point_of(module[kind], {"data": data, "highlight": [name]})
                    self.assertGreater(len(hot(module[kind].scene(data, frame_of(module[kind]), point))), plain)


# ---------------------------------------------------------------- shared helpers


DRAWING = {"wrap", "put", "put_lines", "block_height", "outline", "too_wide"}
SAMPLING = {"fit_text", "words", "longest", "unique", "wide", "settle"}


class SharedHelpers(unittest.TestCase):
    def test_each_helper_is_defined_once_in_its_module(self):
        where = {}
        for path in sorted(COMPONENTS.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, ast.FunctionDef) and node.name in DRAWING | SAMPLING:
                    where.setdefault(node.name, []).append(path.name)
        for name in sorted(DRAWING):
            self.assertEqual(where.get(name), ["_common.py"], name)
        for name in sorted(SAMPLING):
            self.assertEqual(where.get(name), ["_sample.py"], name)

    def test_no_kind_wraps_text_its_own_way(self):
        """The text equivalent's lines are wrapped by characters in the shared module too (`_common.text_wrap`)."""
        for path in sorted(COMPONENTS.glob("*.py")):
            if path.name != "_common.py":
                self.assertFalse("import textwrap" in path.read_text(encoding="utf-8"), path.name)


# ---------------------------------------------------------------- marks and the matrix filter

MATRIX = {
    "options": ["Lantern", "Quill"],
    "uses": [{"id": "versions", "label": "Compare skill versions"}, {"id": "ci", "label": "Run in CI"}],
    "groups": [
        {
            "title": "Requirements",
            "rows": [
                {"label": "Requirement 1", "tags": ["ci", "versions"], "cells": [{"mark": "yes"}, {"mark": "partly"}]},
                {"label": "Requirement 2", "tags": ["versions"], "cells": [{"mark": "yes"}, {"mark": "unknown"}]},
                {"label": "Requirement 3", "tags": ["ci"], "cells": [{"mark": "partly"}, {"mark": "yes"}]},
            ],
        }
    ],
}
SVG_NS = "{http://www.w3.org/2000/svg}"


def matrix_svg():
    module = registry.KINDS["matrix"]
    return sc.to_svg(module.scene(MATRIX, sc.Box(0, 0, 600, 400), []), "Lantern meets the most requirements.")


def write_fixture():
    (FIXTURES / "matrix.svg").write_text(matrix_svg() + "\n", encoding="utf-8")


class Marks(unittest.TestCase):
    def test_a_mark_is_one_group_that_carries_its_attributes(self):
        root = ET.fromstring(matrix_svg())
        carriers = [e for e in root.iter() if "data-mark" in e.attrib]
        self.assertEqual(len(carriers), 6)
        for e in carriers:
            self.assertEqual(e.tag, SVG_NS + "g")
            self.assertEqual({"data-mark", "data-option", "data-row"} - set(e.attrib), set())
            inner = [c.tag for c in e]
            self.assertIn(SVG_NS + "circle", inner)
            self.assertTrue({SVG_NS + "path", SVG_NS + "text"} & set(inner), "the glyph is inside the group")
            self.assertTrue(all("data-mark" not in c.attrib for c in e))

    def test_a_mark_without_attributes_is_drawn_as_before(self):
        s = sc.Scene(sc.Box(0, 0, 100, 100))
        s.add(sc.Mark(50, 50, 10, "yes"))
        self.assertNotIn("<g", sc.to_svg(s, "x"))

    def test_the_page_tests_matrix_is_the_matrix_scene(self):
        held = (FIXTURES / "matrix.svg").read_text(encoding="utf-8").strip()
        self.assertEqual(held, matrix_svg(), "rebuild with python3 tests/test_show_integration.py --write")

    def test_the_filter_has_roles_of_its_own(self):
        shapes = registry.KINDS["matrix"].scene(MATRIX, sc.Box(0, 0, 600, 400), []).shapes
        roles = {s.role for s in shapes}
        self.assertEqual({"filter-use", "filter-row", "filter-count"} - roles, set())
        self.assertEqual({"use", "row", "count"} & roles, set())
        counts = [s.text for s in shapes if s.role == "filter-count"]
        self.assertEqual(counts, ["2 yes, 1 partly of 3", "1 yes, 1 partly of 3"])

    def test_matrix_values_name_their_row_and_option(self):
        shapes = registry.KINDS["matrix"].scene(MATRIX, sc.Box(0, 0, 600, 400), []).shapes
        values = [s.attrs["data-value"] for s in shapes if isinstance(s, sc.Mark) and "data-option" in s.attrs]
        self.assertEqual(
            values,
            [
                "Requirement 1, Lantern: yes",
                "Requirement 1, Quill: partly",
                "Requirement 2, Lantern: yes",
                "Requirement 2, Quill: unknown",
                "Requirement 3, Lantern: partly",
                "Requirement 3, Quill: yes",
            ],
        )

    def test_sets_values_name_their_item_and_set(self):
        data = {
            "sets": ["Offline", "Shared"],
            "items": [{"label": "Notes", "in": ["Offline"]}, {"label": "Boards", "in": ["Offline", "Shared"]}],
        }
        module = registry.KINDS["sets"]
        marks = [s for s in module.scene(data, frame_of(module), []).shapes if isinstance(s, sc.Mark)]
        self.assertEqual(
            [m.attrs["data-value"] for m in marks],
            ["Notes, Offline: yes", "Notes, Shared: no", "Boards, Offline: yes", "Boards, Shared: yes"],
        )


# ---------------------------------------------------------------- quadrant, graph, colours


class Quadrant(unittest.TestCase):
    def test_no_item_is_drawn_on_a_split_line(self):
        module = registry.KINDS["quadrant"]
        w, h = module.SIZE
        for seed in sweep.cases(range(60)):
            data = spec.without_nulls(module.sample(random.Random(seed)))
            for frame in (sc.Box(0, 0, w, h), sc.Box(0, 0, w + 300, h + 200), sc.Box(0, 0, w, 300)):
                s = module.scene(data, frame, [])
                split = [x for x in s.shapes if isinstance(x, sc.Line) and x.role == "grid" and x.dash]
                xs = [x.x1 for x in split if x.x1 == x.x2]
                ys = [x.y1 for x in split if x.y1 == x.y2]
                self.assertEqual((len(xs), len(ys)), (1, 1))
                for c in s.shapes:
                    if isinstance(c, sc.Circle) and "data-value" in c.attrs:
                        with self.subTest(seed=seed, frame=frame.w, item=c.attrs["data-value"]):
                            self.assertGreater(abs(c.cx - xs[0]), c.r, "on the vertical split line")
                            self.assertGreater(abs(c.cy - ys[0]), c.r, "on the horizontal split line")


class Turned(unittest.TestCase):
    def test_a_loop_edge_between_nodes_beside_each_other_is_not_turned(self):
        nodes = [gr.Node("a", "A"), gr.Node("b", "B"), gr.Node("c", "C")]
        edges = [gr.Edge("a", "b", beside=True), gr.Edge("b", "c"), gr.Edge("b", "a", "back", loop=True)]
        lay = gr.layout(nodes, edges)
        self.assertEqual(lay.turned, [])

    def test_an_unmarked_edge_between_nodes_beside_each_other_is_still_turned(self):
        nodes = [gr.Node("a", "A"), gr.Node("b", "B"), gr.Node("c", "C")]
        edges = [gr.Edge("a", "b", beside=True), gr.Edge("b", "c", beside=True), gr.Edge("a", "c", "skips")]
        self.assertEqual(gr.layout(nodes, edges).turned, [2])


class Colours(unittest.TestCase):
    def test_line_series_never_use_terracotta_without_a_highlight(self):
        module = registry.KINDS["line"]
        data = {
            "unit": "minutes",
            "x_name": "week",
            "x": ["1", "2", "3", "4"],
            "series": [{"label": f"Series {k}", "values": [k, k + 2, k + 1, k + 3]} for k in range(4)],
        }
        s = module.scene(data, frame_of(module), [])
        used = {getattr(x, "stroke", None) for x in s.shapes} | {getattr(x, "fill", None) for x in s.shapes}
        self.assertEqual(used & {"highlight", "highlight-text"}, set())
        lines = [x for x in s.shapes if isinstance(x, sc.Path) and x.role == "value"]
        self.assertEqual(len({x.stroke for x in lines}), 4, "four series, four colours")

    def test_no_kind_draws_terracotta_dark_but_a_no_mark(self):
        for kind, module in sorted(registry.KINDS.items()):
            for seed, data in samples(module):
                with self.subTest(kind=kind, seed=seed):
                    for x in module.scene(data, frame_of(module), []).shapes:
                        if isinstance(x, sc.Mark):
                            continue
                        self.assertNotIn("highlight-text", (getattr(x, "stroke", None), getattr(x, "fill", None)))


if __name__ == "__main__":
    if "--write" in sys.argv:
        write_fixture()
    else:
        unittest.main()
