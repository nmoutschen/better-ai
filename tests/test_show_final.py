"""The final fixes of show-better's canvas (T14), each checked through the path the user goes through (lesson L6):

- S22/S29: no line of a kind's text equivalent is cut, and each number a reader can open in the drawing is in the text.
- S35: each value a reader can open and comment on names what it is, not a bare number; the graph kinds' nodes and links
  carry values too.
- S33: the standalone file `render` writes leaves out a box no component fills; the served page data keeps it.
- S35: the page tests' data (`tests/fixtures/show-canvas/page-data.json`) is the page data of a small real spec.
- `data: null` gives one error.

Run with `python3 tests/run.py test_show_final`. `python3 tests/test_show_final.py --write` rebuilds the page data
fixture from `canvas.page_data`.
"""

import json
import os
import random
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import sweep  # noqa: E402
from better import call  # noqa: E402

from better_ai import cli, paths, resources  # noqa: E402
from better_ai.show import canvas, commands, reading, registry, spec  # noqa: E402
from better_ai.show import scene as sc  # noqa: E402

SKILL = "show-better"
UNIT = ".show/review"
AT = "2026-11-28T10:00:00Z"
FIXTURE = ROOT / "tests" / "fixtures" / "show-canvas" / "page-data.json"
SEEDS = range(12)
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def samples(module):
    for seed in sweep.cases(SEEDS):
        yield seed, spec.without_nulls(module.sample(random.Random(seed)))


def values_of(module, data):
    scene = module.scene(data, sc.Box(0, 0, *module.SIZE), [])
    return [s.attrs["data-value"] for s in scene.shapes if "data-value" in getattr(s, "attrs", {})]


class TextEquivalent(unittest.TestCase):
    def test_no_line_of_any_kind_is_cut_and_each_number_of_a_drawn_value_is_in_the_text(self):
        for kind, module in sorted(registry.KINDS.items()):
            for seed, data in samples(module):
                with self.subTest(kind=kind, seed=seed):
                    lines = module.text(data, 72, False)
                    cut = [line for line in lines if line.endswith("…")]
                    self.assertEqual(cut, [], "a line cut with an ellipsis")
                    flat = " ".join(lines)
                    missing = [(v, n) for v in values_of(module, data) for n in NUMBER.findall(v) if n not in flat]
                    self.assertEqual(missing[:3], [], "a number the drawing opens that the text does not hold")


# What a kind calls a value its data gives no name to: a quantile dot is an outcome, its line a threshold, the route's key is the path.
OWN_NAMES = ["outcome", "the path", "threshold"]


def words_of(data, key=None):
    """The texts of the data a value can be named by: its strings, but not a unit."""
    if isinstance(data, dict):
        return [w for k, v in data.items() for w in words_of(v, k)]
    if isinstance(data, list):
        return [w for v in data for w in words_of(v, key)]
    return [data] if isinstance(data, str) and key != "unit" and data else []


class NamedValues(unittest.TestCase):
    def test_scatter_and_quadrant_values_name_both_axes(self):
        # A comment on a point must say which number is which: "run 1: cost 0.1, score 42", not "run 1: 0.1, 42".
        for kind in ("scatter", "quadrant"):
            module = registry.KINDS[kind]
            for seed, data in samples(module):
                xl, yl = data["x"]["label"], data["y"]["label"]
                for v in values_of(module, data):
                    with self.subTest(kind=kind, seed=seed, value=v[:50]):
                        self.assertIn(xl, v)
                        self.assertIn(yl, v)

    def test_every_kind_draws_values_and_each_one_is_named(self):
        for kind, module in sorted(registry.KINDS.items()):
            drawn = 0
            for seed, data in samples(module):
                values = values_of(module, data)
                drawn += len(values)
                names = words_of(data) + OWN_NAMES
                bare = [v[:60] for v in values if not any(w in v for w in names)]
                with self.subTest(kind=kind, seed=seed):
                    self.assertEqual(bare[:3], [], "a value that names nothing in the data")
            with self.subTest(kind=kind):
                self.assertGreater(drawn, 0, "the kind draws no value a reader can open")

    def test_bars_segments_name_the_item_and_the_category(self):
        data = {
            "unit": "findings",
            "categories": ["severe", "minor"],
            "items": [{"label": "Round 1", "segments": [4, 10]}, {"label": "Round 2", "segments": [2, 7]}],
        }
        values = values_of(registry.KINDS["bars"], data)
        self.assertIn("Round 1, severe: 4", values)
        self.assertIn("Round 2, minor: 7", values)

    def test_graph_nodes_and_links_carry_the_label_and_the_ends(self):
        data = {
            "concepts": [{"id": "a", "label": "Reader"}, {"id": "b", "label": "Page"}, {"id": "c", "label": "Log"}],
            "links": [{"from": "a", "to": "b", "label": "opens"}, {"from": "b", "to": "c", "label": "writes"}],
        }
        values = values_of(registry.KINDS["concept"], data)
        self.assertEqual(sorted(v for v in values if v in ("Reader", "Page", "Log")), ["Log", "Page", "Reader"])
        self.assertIn("Reader opens Page", values)
        self.assertIn("Page writes Log", values)


def create_unit(cwd, events=()):
    subprocess.run(["git", "init", "-q", cwd], check=True)
    done = call(SKILL, "create", UNIT, "--by", "tester", stdin=json.dumps(small_spec()), cwd=cwd)
    assert done.returncode == 0, done.stdout + done.stderr
    folder = Path(cwd, UNIT)
    (folder / "conversation.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    return folder


def small_spec():
    """The small canvas the page tests' data comes from: four kinds in two groups, two links."""
    bars = {
        "unit": "findings",
        "categories": ["severe", "minor"],
        "items": [
            {"label": "Round 1", "segments": [4, 10]},
            {"label": "Round 2", "segments": [2, 7]},
            {"label": "Round 3", "segments": [0, 6]},
        ],
    }
    slope = {
        "metric": "Findings by severity",
        "unit": "findings",
        "from": "Round 1",
        "to": "Round 3",
        "items": [{"label": "Severe", "before": 4, "after": 0}, {"label": "Minor", "before": 10, "after": 6}],
    }
    flow = {
        "steps": [{"id": "review", "label": "Review"}, {"id": "fix", "label": "Fix"}],
        "loop": {"from": "fix", "to": "review", "label": "until none is severe"},
    }
    timeline = {
        "events": [
            {"date": "2026-11-10", "label": "Round 1 started"},
            {"date": "2026-11-17", "label": "Round 2 started"},
            {"date": "2026-11-28", "label": "Round 3 started"},
        ]
    }
    cited = {
        "text": "Review log, rounds 1 to 3",
        "section": "Results",
        "quote": "Round 1 found 14 findings, round 3 found 6.",
        "url": "https://example.org/review-log",
    }
    cells = [
        ("c1", "numbers", "bars", "Findings fell from 14 to 6 in three rounds.", bars, cited),
        ("c2", "numbers", "slope", "Severe findings fell fastest.", slope, "Review log, severity counts"),
        ("c3", "process", "flow", "Rounds repeat until no severe finding is left.", flow, "The review process"),
        ("c4", "process", "timeline", "Round 4 is running now.", timeline, "Review log, dates"),
    ]
    return {
        "title": "Review rounds",
        "subtitle": "Are the review rounds converging?",
        "lang": "en",
        "groups": [{"id": "numbers", "title": "Numbers"}, {"id": "process", "title": "Process and time"}],
        "components": [
            {
                "id": i,
                "group": g,
                "kind": k,
                "point": p,
                "source": source,
                "data": d,
            }
            for i, g, k, p, d, source in cells
        ],
        "links": [{"from": "c1", "to": "c2", "label": "explains"}, {"from": "c2", "to": "c4", "label": "leads to"}],
    }


EVENTS = [
    {"type": "move", "component": "c4", "x": 700, "y": 900, "at": AT, "by": "user"},
    {"type": "box", "id": "b1", "x": 1500, "y": 100, "w": 600, "h": 400, "note": "show cost against time here",
     "at": AT, "by": "user"},
]  # fmt: skip


def served(folder):
    """What `/data` serves for the unit: the canvas placed and drawn from its spec and log."""
    with mock.patch.dict(os.environ, {"BETTER_AI_SKILL": SKILL}):
        unit = paths.resolve_unit(str(folder), cli.load(resources.build_info({"BETTER_AI_SKILL": SKILL})))
        return commands.load(unit)


def fixture_data():
    """The page data of the small spec with a move and an unfilled box, as `/data` serves it."""
    with tempfile.TemporaryDirectory() as tmp:
        return served(create_unit(tmp, EVENTS))


def write_fixture():
    FIXTURE.write_text(json.dumps(fixture_data(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


class PageDataFixture(unittest.TestCase):
    def test_the_page_tests_data_is_the_page_data_of_a_real_spec(self):
        held = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(held, fixture_data(), "rebuild with python3 tests/test_show_final.py --write")

    def test_the_fixture_holds_a_moved_component_and_an_unfilled_box(self):
        held = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual([c["id"] for c in held["components"]], ["c1", "c2", "c3", "c4"])
        self.assertEqual([c["moved"] for c in held["components"]], [False, False, False, True])
        self.assertEqual([b["id"] for b in held["boxes"]], ["b1"])


class Standalone(unittest.TestCase):
    def test_render_leaves_out_an_unfilled_box_and_the_served_data_keeps_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = create_unit(tmp, EVENTS)
            done = call(SKILL, "render", UNIT, cwd=tmp)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            html = (folder / "page.html").read_text(encoding="utf-8")
            data = served(folder)
        written = json.loads(re.search(r'id="show-data">(.*?)</script>', html, re.S)[1])
        self.assertEqual(written["boxes"], [])
        self.assertNotIn("show cost against time here", html)
        self.assertEqual([b["id"] for b in data["boxes"]], ["b1"])
        self.assertEqual([c["id"] for c in written["components"]], [c["id"] for c in data["components"]])
        moved = next(c for c in written["components"] if c["id"] == "c4")
        self.assertEqual((moved["x"], moved["y"]), (700, 900), "a move stays in the file")

    def test_a_box_a_component_fills_stays_in_the_file(self):
        record = spec.without_nulls({**small_spec(), "type": "canvas", "at": AT, "by": "t", "format": 1})
        record["components"][0]["fills"] = "b1"
        html = canvas.standalone(record, EVENTS)
        written = json.loads(re.search(r'id="show-data">(.*?)</script>', html, re.S)[1])
        self.assertEqual(written["boxes"], [])
        first = next(c for c in written["components"] if c["id"] == "c1")
        self.assertEqual((first["x"], first["y"]), (1500, 100), "the component sits in the box it fills")


class NullData(unittest.TestCase):
    def test_data_null_gives_one_error(self):
        record = small_spec()
        record["components"][0]["data"] = None
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            done = call(SKILL, "create", UNIT, "--by", "tester", stdin=json.dumps(record), cwd=tmp)
        self.assertEqual(done.returncode, 1)
        lines = [line for line in done.stdout.splitlines() if "components[0].data" in line]
        self.assertEqual(len(set(lines)), len(lines), lines)
        self.assertEqual(len(lines), 1, lines)


# ---------------------------------------------------------------- one number format and one table across the kinds

SMALL = [0.0012, 0.004, 0.016]
LARGE = [12345678, 1234567.89, 98765432.125]
NEGATIVE = [-0.0012, -80, -1234567.5]
SHARES = [0.04, 33.33, 12.25]
SIGNED = ("slope", "line", "multiples", "scatter", "distribution", "quantile", "table")


def data_for(kind, v):
    """Data of one kind that holds the three values of `v`."""
    named = [{"label": f"item {'abc'[i]}", "value": x} for i, x in enumerate(v)]
    series = [{"label": "series", "values": v}]
    steps = ["p", "q", "r"]
    two = {"metric": "m", "unit": "u", "from": "s", "to": "t"}
    axis = {"label": "axis", "unit": "u"}
    return {
        "bars": {"unit": "u", "items": named},
        "dotplot": {"unit": "u", "items": named},
        "slope": {**two, "items": [{"label": f"item {'abc'[i]}", "before": x, "after": x} for i, x in enumerate(v)]},
        "line": {"unit": "u", "x_name": "step", "x": steps, "series": series},
        "multiples": {"metric": "m", "unit": "u", "x": steps, "series": series},
        "scatter": {"x": axis, "y": axis, "points": [{"label": f"pt {'abc'[i]}", "x": x, "y": x} for i, x in enumerate(v)]},
        "distribution": {"unit": "u", "groups": [{"label": "group", "values": v}]},
        "structure": {"sections": [{"label": f"part {'abc'[i]}", "share": x} for i, x in enumerate(v)]},
        "quantile": {"unit": "u", "values": v, "threshold": {"value": v[1]}},
        "table": {"columns": [{"label": "name"}, {"label": "n", "numeric": True}], "rows": [[f"r {'abc'[i]}", x] for i, x in enumerate(v)]},
    }[kind]  # fmt: skip


def numbers_in(text):
    """The numbers a text holds, read without the code under test: digits, one dot, either minus sign."""
    return {float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", text.replace("\u2212", "-"))}


def rename(data, name):
    """`name` in place of the first name the data gives an item, series or row."""
    if "rows" in data:
        data["rows"][0][0] = name
        return
    first = next(data[k] for k in ("items", "series", "points", "groups") if k in data)[0]
    first["label"] = name


class OneNumberFormat(unittest.TestCase):
    def test_every_value_a_kind_draws_is_in_its_text_equal_to_the_spec_S86_S7(self):
        for kind in ("bars", "dotplot", "structure", *SIGNED):
            sets = [SMALL, LARGE] + ([NEGATIVE] if kind in SIGNED else [])
            if kind == "structure":  # shares of a whole
                sets = [SHARES]
            for values in sets:
                with self.subTest(kind=kind, values=values):
                    module = registry.KINDS[kind]
                    data = data_for(kind, values)
                    drawn = numbers_in(" ".join(values_of(module, data)))
                    for markdown in (False, True):
                        said = numbers_in(" ".join(module.text(data, 200, markdown)))
                        self.assertEqual([x for x in values if x not in said], [], "not in the text")
                    self.assertEqual([x for x in values if x not in drawn], [], "not in the drawing")

    def test_ascii_keeps_the_sign_and_meaning_S9(self):
        out = reading.plain_ascii("\u221280 \u20ac5 \u00a33 \u00b12 \u22487 10\u00b2 1\u00bd")
        self.assertEqual(out, "-80 EUR5 GBP3 +/-2 ~7 10^2 1 1/2")
        out = reading.plain_ascii("10\u2074 10\u207b\u00b9\u00b2 1\u2153 \u20a95 \u221e \u221a2 \u03bcs \u0394 \u03c3")
        self.assertEqual(out, "10^4 10^-12 1 1/3 KRW5 infinity sqrt 2 us delta sigma")

    def test_every_scale_draws_a_time_in_milliseconds_S17(self):
        at = [1767000000000, 1767000060000, 1767000120000]
        for kind in ("bars", "dotplot", *SIGNED):
            with self.subTest(kind=kind):
                self.assertEqual(registry.KINDS[kind].check(data_for(kind, at), "data"), [])

    def test_screen_reader_text_of_units_has_no_symbols_S63(self):
        data = {"unit": "cases", "total": 5, "count": 2, "label": "fail", "rest_label": "pass"}
        record = {"title": "t", "groups": [{"id": "g", "title": "G"}], "components": [
            {"id": "c", "group": "g", "kind": "units", "point": "p", "source": "s", "data": data}]}  # fmt: skip
        out = reading.render_screen_reader(record)
        self.assertNotIn("(+)", out)
        self.assertNotIn("(x)", out)
        self.assertIn("2 of 5 cases: fail; 3: pass.", " ".join(out.split()))

    def test_markdown_tables_of_every_kind_escape_the_pipe_one_way_S106(self):
        v = [1, 2, 3]
        bar = "a|b"
        for kind in ("bars", "dotplot", "slope", "line", "multiples", "scatter", "distribution", "table", "quadrant"):
            with self.subTest(kind=kind):
                if kind == "quadrant":
                    scale = {"label": bar, "low": "l", "high": "h"}
                    data = {"x": scale, "y": scale, "items": [{"label": bar, "x": 0.1, "y": 0.2}]}
                else:
                    data = data_for(kind, v)
                    rename(data, bar)
                lines = registry.KINDS[kind].text(data, 200, True)
                rows = [line for line in lines if line.startswith("|")]
                self.assertIn("a\\|b", "".join(rows))
                cells = {len(re.split(r"(?<!\\)\|", row)) for row in rows}
                self.assertEqual(len(cells), 1, rows)


if __name__ == "__main__":
    if "--write" in sys.argv:
        write_fixture()
    else:
        unittest.main()
