"""Fuzz tests for architect-better's drawings and validators (#177): random valid designs and random small changes to
designs and records, all from fixed seeds (`architect_fuzz`).

- Logic flows: every random logic flow draws clear, as `test_logic_flows.unclear` checks: no line crosses another or
  runs through a node it does not join, a connector or a label, and no label overlaps a node, a connector or another
  label. #174 was found this way.
- Containers: in every grouping (systems, trust, where it runs), no two boxes overlap, no line runs through a box it does
  not join, no two lines run along one another, and a group's outline holds its own boxes and no other.
- Validators: every random design passes `diagram.validate` and the checks of a change folder, hooks included. A design
  or an example record of architect-better, code-better or research-better with one to three random changes passes or
  gives errors that name a field, never a traceback or "could not be checked"; a changed design that passes draws.

The Containers router does not try to keep lines off the labels of other edges, so that is not checked here.

A pull request runs a sample of the cases (`tests/sweep.py`), `BETTER_AI_SWEEP=full` runs every case. A failing case
prints its seed: `architect_fuzz.design(seed)` makes the design again. Cases that fail today are in KNOWN, each with the
issue that tracks it; such a case must keep failing, so that its entry is removed with the fix, and a fixed case becomes
a named regression test.

Run with `python3 tests/run.py test_architect_fuzz`.
"""

import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import architect_fuzz as fuzz  # noqa: E402
import architect_records  # noqa: E402
import sweep  # noqa: E402
from test_logic_flows import cross, overlap, segments, through, unclear  # noqa: E402

from better_ai import architect, code, research, resources, schema  # noqa: E402, F401 (each registers its hooks)
from better_ai.architect import diagram  # noqa: E402

DESIGNS = 1000  # random designs
CHANGES = 1000  # random changes to designs and to the records of a change folder
RECORD_CHANGES = 40  # random changes to each example record
FIXTURES = {
    "architect-better-examples.json": "architect",
    "code-better-examples.json": "code",
    "research_board_examples.json": "research",
}

# Cases that fail today, found by a full sweep: property -> (the issue that tracks it, the seeds of its failing designs).
KNOWN: dict[str, tuple[str, tuple[int, ...]]] = {
    "along": (
        "#191",
        (
            10,
            18,
            19,
            38,
            39,
            47,
            51,
            61,
            62,
            79,
            81,
            83,
            95,
            98,
            126,
            127,
            131,
            133,
            141,
            142,
            143,
            148,
            161,
            171,
            180,
            183,
            184,
            197,
            243,
            246,
            270,
            278,
            295,
            331,
            350,
            352,
            364,
            371,
            378,
            380,
            391,
            436,
            491,
            503,
            509,
            510,
            514,
            521,
            526,
            533,
            539,
            575,
            583,
            585,
            592,
            602,
            614,
            619,
            627,
            680,
            689,
            705,
            741,
            748,
            764,
            781,
            786,
            803,
            806,
            808,
            817,
            823,
            832,
            837,
            847,
            857,
            885,
            888,
            899,
            905,
            912,
            929,
            948,
            974,
            996,
        ),
    ),
    "groups": (
        "#190",
        (
            6,
            14,
            17,
            19,
            23,
            34,
            56,
            81,
            85,
            93,
            122,
            133,
            145,
            158,
            169,
            181,
            216,
            218,
            226,
            227,
            228,
            233,
            260,
            269,
            278,
            310,
            314,
            330,
            337,
            360,
            371,
            391,
            393,
            407,
            409,
            412,
            422,
            423,
            429,
            462,
            469,
            483,
            485,
            496,
            511,
            513,
            521,
            526,
            534,
            546,
            548,
            551,
            554,
            571,
            593,
            600,
            608,
            616,
            631,
            632,
            637,
            640,
            642,
            658,
            684,
            732,
            736,
            751,
            759,
            764,
            770,
            780,
            781,
            801,
            802,
            811,
            812,
            816,
            820,
            830,
            831,
            843,
            847,
            857,
            891,
            906,
            912,
            919,
            934,
            940,
            944,
            946,
            966,
            968,
            988,
            991,
        ),
    ),
}


def containers_problems(layout: dict) -> dict[str, list[str]]:
    """What is wrong with each grouping of a Containers drawing, by property."""
    found = {"boxes": [], "along": [], "groups": []}
    for overlay, geometry in layout["overlays"].items():
        boxes = {n: (geometry["x"][n], geometry["y"][n], diagram.COLW, layout["heights"][n]) for n in layout["nodes"]}
        names = list(boxes)
        for i, a in enumerate(names):
            for b in names[i + 1 :]:
                if overlap(boxes[a], boxes[b]):
                    found["boxes"].append(f"{overlay}: box {a} overlaps box {b}")
        lines = {edge["id"]: segments(geometry["routes"][edge["id"]]) for edge in layout["edges"]}
        for edge in layout["edges"]:
            for node, box in boxes.items():
                if node not in (edge["from"], edge["to"]) and any(through(s, box) for s in lines[edge["id"]]):
                    found["boxes"].append(f"{overlay}: line {edge['id']} runs through box {node}")
        idents = list(lines)
        for i, a in enumerate(idents):
            for b in idents[i + 1 :]:
                if any(along(s, t) for s in lines[a] for t in lines[b]):
                    found["along"].append(f"{overlay}: lines {a} and {b} run along one another")
        within = {group["id"]: group.get("within") for group, *_ in geometry["groups"]}
        for group, gx, gy, gw, gh in geometry["groups"]:
            inside = set(group["members"])
            for child, parent in within.items():
                if parent == group["id"]:
                    inside |= next(set(g["members"]) for g, *_ in geometry["groups"] if g["id"] == child)
            for node, (x, y, w, h) in boxes.items():
                held = gx <= x and gy <= y and x + w <= gx + gw and y + h <= gy + gh
                if node in inside and not held:
                    found["groups"].append(f"{overlay}: group {group['id']} does not hold its box {node}")
                if node not in inside and overlap((gx, gy, gw, gh), (x, y, w, h)):
                    found["groups"].append(f"{overlay}: box {node} is inside group {group['id']}, not one of its own")
    return found


def along(s, t):
    """Whether two segments on one line share a stretch, so the two edges read as one there."""
    (a, b), (c, d) = s, t
    same_line = a[0] == b[0] == c[0] == d[0] or a[1] == b[1] == c[1] == d[1]
    return same_line and cross(s, t)


def expect(test, prop, seed, problems):
    """Check that `problems` is empty, or, for a case in KNOWN, that it is not."""
    issue, seeds = KNOWN.get(prop, ("", ()))
    if seed not in seeds:
        test.assertEqual(problems, [], f"{prop}, design({seed})")
    else:
        test.assertNotEqual(problems, [], f"{prop}, design({seed}) is fixed: remove it from KNOWN ({issue})")


def folder_errors(folder: Path, name: str, records) -> list:
    """The errors of `records` as the change folder's file `name`, with the hooks that look at the files around it."""
    if name in architect_records.JSON_FILES:
        text = json.dumps(records[0])
    else:
        text = "".join(json.dumps(record) + "\n" for record in records)
    return schema.check_text(folder / name, text, architect_records.DOCS)


def example_records(data: dict):
    """(file kind, record) for each example of a fixture of the spec pages."""
    for kind, items in data.items():
        for item in items:
            if "line" in item:
                yield kind, json.loads(item["line"])
            elif "record" in item:
                yield kind, item["record"]


class Generator(unittest.TestCase):
    def test_designs_cover_every_kind_of_drawing(self):
        loops, groups = set(), set()
        for seed in range(200):
            design = fuzz.design(seed)
            shape = diagram.logic_layout(design["flows"][0], diagram.layout(design))
            loops |= {loop["kind"] for loop in shape["loops"].values()}
            loops |= {"jump"} if shape["jumps"] else set()
            groups |= {group.get("kind", "boundary") for group in design["containers"]["groups"]}
        self.assertEqual(loops, {"self", "arc", "connector", "jump"})
        self.assertEqual(groups, {"boundary", "trust", "runs"})

    def test_a_seed_gives_the_same_design(self):
        self.assertEqual(fuzz.design(7), fuzz.design(7))
        self.assertEqual(fuzz.change(random.Random(7), fuzz.design(7)), fuzz.change(random.Random(7), fuzz.design(7)))


class Drawings(unittest.TestCase):
    SEEDS = sweep.cases(range(DESIGNS))

    def test_every_logic_flow_draws_clear(self):
        for seed in self.SEEDS:
            design = fuzz.design(seed)
            with self.subTest(seed=seed):
                flow = design["flows"][0]
                expect(self, "logic", seed, unclear(flow, diagram.logic_layout(flow, diagram.layout(design))))
                diagram.drawings(design)

    def test_every_containers_view_keeps_boxes_lines_and_groups_apart(self):
        for seed in self.SEEDS:
            found = containers_problems(diagram.layout(fuzz.design(seed)))
            for prop, problems in found.items():
                with self.subTest(seed=seed, property=prop):
                    expect(self, prop, seed, problems)

    def test_every_known_case_is_in_the_cases(self):
        for prop, (_, seeds) in KNOWN.items():
            self.assertIn(prop, {"logic", "boxes", "along", "groups"})
            self.assertLess(max(seeds), DESIGNS)


class Validators(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = architect_records.make_folder(Path(cls.tmp.name))
        cls.files = {name: architect_records.read(cls.folder, name) for name in architect_records.KINDS}
        for name in architect_records.JSON_FILES:
            cls.files[name] = [cls.files[name]]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def assert_named(self, errors):
        for error in errors:
            self.assertTrue(error.field and error.message, error)
            self.assertNotIn("could not be checked", error.message, error)

    def test_every_random_design_is_valid(self):
        for seed in sweep.cases(range(DESIGNS)):
            design = fuzz.design(seed)
            with self.subTest(seed=seed):
                self.assertEqual(diagram.validate(design), [])
                self.assertEqual(folder_errors(self.folder, "design.json", [design]), [])

    def test_a_changed_design_gives_errors_or_draws(self):
        for seed in sweep.cases(range(CHANGES)):
            design = fuzz.change(random.Random(seed), fuzz.design(seed))
            with self.subTest(seed=seed):
                errors = diagram.validate(design)
                self.assertTrue(all(isinstance(e, str) and e for e in errors), errors)
                if not errors:
                    diagram.drawings(design)
                self.assert_named(folder_errors(self.folder, "design.json", [design]))

    def test_a_changed_record_in_a_change_folder_gives_errors_that_name_a_field(self):
        names = list(self.files)
        for seed in sweep.cases(range(CHANGES)):
            rng = random.Random(seed)
            name = rng.choice(names)
            records = list(self.files[name])
            at = rng.randrange(len(records))
            records[at] = fuzz.change(rng, records[at])
            with self.subTest(seed=seed, file=name):
                self.assert_named(folder_errors(self.folder, name, records))

    def test_a_changed_example_record_gives_errors_that_name_a_field(self):
        cases = []
        for fixture, package in FIXTURES.items():
            docs = schema.load_schemas(*resources.schema_sources(package))
            data = json.loads((HERE / "fixtures" / fixture).read_text(encoding="utf-8"))
            for kind, record in example_records(data):
                name = kind.replace("<agent>", "a").replace("<date>", "2026-11-21").replace("<id>", "x1")
                found = [doc for _, doc in schema._match(Path("/u") / name, docs)]
                self.assertTrue(found, (fixture, kind))
                cases += [(package, kind, record, found, docs, n) for n in range(RECORD_CHANGES)]
        for package, kind, record, found, docs, n in sweep.cases(cases, key=lambda case: (case[0], case[1])):
            changed = fuzz.change(random.Random(n), record)
            with self.subTest(package=package, kind=kind, seed=n):
                self.assert_named(schema.validate_record(changed, found, docs, None))


if __name__ == "__main__":
    unittest.main()
