"""Fuzz tests for architect-better's drawings and validators (#177): random valid designs and random small changes to
designs and records, all from fixed seeds (`architect_fuzz`).

- Logic flows: every random logic flow draws clear, as `test_logic_flows.unclear` checks: no line crosses another or
  runs through a node it does not join, a connector or a label, and no label overlaps a node, a connector or another
  label. #174 was found this way. The same designs with long words in their labels, such as identifiers and addresses,
  draw clear too.
- Containers: in every grouping (systems, trust, where it runs), no two boxes overlap, no line runs through a box it does
  not join, no two lines run along one another, no line runs through another edge's label, and a group's outline holds
  its own boxes and no other.
- Validators: every random design passes `diagram.validate` and the checks of a change folder, hooks included. A design
  or an example record of architect-better, code-better or research-better with one to three random changes passes or
  gives errors that name a field, never a traceback or "could not be checked"; a changed design that passes draws.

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
import xml.etree.ElementTree as ET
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
KNOWN: dict[str, tuple[str, tuple[int, ...]]] = {}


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


def containers_label_problems(layout: dict) -> list[str]:
    """Where a line of a Containers drawing runs through the label of another edge, in any grouping, from the text the
    drawing holds."""
    found = []
    for overlay, geometry in layout["overlays"].items():
        root = ET.fromstring(diagram.svg_containers(layout, "after", overlay))
        labels = []
        for edge in layout["edges"]:
            group = root.find(f".//*[@id='{diagram.container_prefix('after', overlay)}-edge-{edge['id']}']")
            for text in group.findall("{http://www.w3.org/2000/svg}text"):
                if text.text:
                    w = diagram.width(text.text, diagram.LABEL)
                    labels.append((edge["id"], (float(text.get("x")) - w, float(text.get("y")) - 12, w, 13)))
        for edge in layout["edges"]:
            for other, box in labels:
                if other != edge["id"] and any(through(s, box) for s in segments(geometry["routes"][edge["id"]])):
                    found.append(f"{overlay}: line {edge['id']} runs through the label of {other}")
    return list(dict.fromkeys(found))


def tops_drawn(flow: dict, shape: dict) -> dict[str, float]:
    """How high above each logic node its connectors, its loops and their labels reach, from what is drawn."""
    tops = {node: 0.0 for node in shape["boxes"]}
    ends = {edge["id"]: (edge["from"], edge["to"]) for edge in flow["edges"]}
    for ident, loop in {**shape["loops"], **shape["jumps"]}.items():
        if loop["kind"] == "arc":
            continue
        parts = [(ends[ident][0], shape["label_boxes"][ident][1])] if ident in shape["label_boxes"] else []
        parts += [(node, cy - 9) for node, (_, cy) in zip(ends[ident], loop.get("circles", []), strict=False)]
        if loop["kind"] == "self":
            parts += [(ends[ident][0], y) for path in loop["paths"] for _, y in path]
        for node, y in parts:
            tops[node] = max(tops[node], shape["boxes"][node][1] - y)
    return tops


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

    def test_labels_with_long_words_draw_clear(self):
        """Identifiers, addresses and text without spaces are cut to the room a label has, never over another part."""
        for seed in self.SEEDS:
            design = fuzz.design(seed, long_words=True)
            with self.subTest(seed=seed):
                flow = design["flows"][0]
                expect(self, "long words", seed, unclear(flow, diagram.logic_layout(flow, diagram.layout(design))))
                diagram.drawings(design)

    def test_a_node_reserves_the_room_its_top_takes(self):
        """The room a logic node keeps above it is how high its connectors, loops and their labels are drawn: never
        less, and more only where a loop's label, drawn wider than planned, takes fewer lines."""
        for seed in self.SEEDS:
            design = fuzz.design(seed)
            flow = design["flows"][0]
            shape = diagram.logic_layout(flow, diagram.layout(design))
            with self.subTest(seed=seed):
                for node, height in tops_drawn(flow, shape).items():
                    loops = any(e["from"] == e["to"] == node for e in flow["edges"])
                    self.assertLessEqual(height, shape["tops"][node] + 1e-6, node)
                    if not loops:
                        self.assertAlmostEqual(height, shape["tops"][node], msg=node)

    def test_every_containers_view_keeps_boxes_lines_and_groups_apart(self):
        for seed in self.SEEDS:
            layout = diagram.layout(fuzz.design(seed, long_words=seed % 2 == 1))
            found = {**containers_problems(layout), "labels": containers_label_problems(layout)}
            for prop, problems in found.items():
                with self.subTest(seed=seed, property=prop):
                    expect(self, prop, seed, problems)

    def test_a_box_between_a_groups_columns_stays_outside_it(self):
        """Issue #190: in a chain a -> b -> c -> d with a group of a and d, b and c were centred inside its outline."""
        nodes = [{"id": n, "label": n, "kind": "service"} for n in "abcd"]
        edges = [{"id": f"{a}{b}", "from": a, "to": b} for a, b in ("ab", "bc", "cd")]
        group = {"id": "g", "label": "system", "members": ["a", "d"]}
        design = {**fuzz.design(0), "containers": {"nodes": nodes, "edges": edges, "groups": [group]}}
        self.assertEqual(containers_problems(diagram.layout(design))["groups"], [])

    def test_lines_that_meet_a_gap_at_one_height_keep_apart(self):
        """Issue #191: one line left a column at the height another entered the next one, and both ran along one line
        in the gap between their tracks; design(10) and design(18) were two of 85 such designs."""
        for seed in (10, 18):
            with self.subTest(seed=seed):
                self.assertEqual(containers_problems(diagram.layout(fuzz.design(seed)))["along"], [])

    def test_every_known_case_is_in_the_cases(self):
        for prop, (_, seeds) in KNOWN.items():
            self.assertIn(prop, {"logic", "long words", "boxes", "along", "groups", "labels"})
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
