"""Tests for the canvas of show-better (T9): the page data of `/data`, the placement of groups and components, the
user's moves (S16, S32) and boxes (S18, S31), the links and the overlaps the digest names (S27), and the standalone file
of `render` and `/export` (S21).

The kinds are throwaway ones put into the registry for the test: `tests/show_demo_kind.py` and
`tests/show_tall_kind.py`, whose scene returns a frame taller than its preferred size."""

import json
import math
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import show_demo_kind  # noqa: E402
import show_tall_kind  # noqa: E402
import sweep  # noqa: E402
from better import call  # noqa: E402
from test_show_spec import SKILL, UNIT, repository, stamped  # noqa: E402

from better_ai import cli, page, paths, resources, schema  # noqa: E402
from better_ai.show import canvas, commands, docs, registry, spec  # noqa: E402
from better_ai.show import scene as sc  # noqa: E402

KINDS = {"demo": show_demo_kind, "tall": show_tall_kind}
AT = "2026-11-28T10:00:00Z"
LABEL_SIZE = 14  # the size the page writes a link's label in (font-message)


def kinds():
    """The two throwaway kinds in the registry, and the spec schema built with them."""
    real = schema.docs_for

    def docs_for(package=None):
        docs = dict(real(package))
        if (package or "show") == "show":
            docs["spec.schema.json"] = spec.build_schema(registry.KINDS)
        return docs

    patches = [mock.patch.dict(registry.KINDS, KINDS), mock.patch.object(schema, "docs_for", docs_for)]

    class Both:
        def __enter__(self):
            for p in patches:
                p.__enter__()

        def __exit__(self, *exc):
            for p in reversed(patches):
                p.__exit__(*exc)

    return Both()


def demo(cid, group, items=2, **over):
    return {
        "id": cid,
        "group": group,
        "kind": "demo",
        "point": f"Point of {cid}.",
        "source": "report p. 3",
        "data": {"items": [{"label": f"i{n}", "value": n} for n in range(items)]},
        **over,
    }


def tall(cid, group, items=3, **over):
    return {
        "id": cid,
        "group": group,
        "kind": "tall",
        "point": f"Point of {cid}.",
        "source": "the log",
        "data": {"items": [f"v{n}" for n in range(items)]},
        **over,
    }


def canvas_of(components, groups=None, links=None, **over):
    used = list(dict.fromkeys(c["group"] for c in components))
    groups = groups or [{"id": g, "title": f"Group {g}"} for g in used]
    return stamped(groups=groups, components=components, links=links or [], **over)


def placed(record, events=None):
    with kinds():
        return canvas.page_data(record, events or [])


def rect(r):
    return sc.Box(r["x"], r["y"], r["w"], r["h"])


def overlap(a, b, gap=0.0):
    return a.x < b.x + b.w + gap and b.x < a.x + a.w + gap and a.y < b.y + b.h + gap and b.y < a.y + a.h + gap


def inside(a, outer):
    return outer.x <= a.x and outer.y <= a.y and a.x + a.w <= outer.x + outer.w and a.y + a.h <= outer.y + outer.h


def on_edge(point, box, tol=0.5):
    x, y = point
    within_x = box.x - tol <= x <= box.x + box.w + tol
    within_y = box.y - tol <= y <= box.y + box.h + tol
    on_x = abs(x - box.x) <= tol or abs(x - (box.x + box.w)) <= tol
    on_y = abs(y - box.y) <= tol or abs(y - (box.y + box.h)) <= tol
    return within_x and within_y and (on_x or on_y)


def enters(p, q, box):
    """Does the segment p-q go into the box's interior (one unit in from its edges)?"""
    core = sc.Box(box.x + 1, box.y + 1, box.w - 2, box.h - 2)
    return core.w > 0 and core.h > 0 and sc._clip(p, q, core)


def label_box(link):
    return sc.shape_box(sc.Text(link["label_at"][0], link["label_at"][1], link["label"], LABEL_SIZE))


def whole_scene(data):
    """The canvas as one scene: each component and box as a box, each link as a path with its arrowhead, each label as
    text. The geometry checks of scene.py run on it."""
    out = sc.Scene(sc.Box(0, 0, data["size"]["w"], data["size"]["h"]))
    for r in data["components"] + data["boxes"]:
        out.add(sc.Rect(r["x"], r["y"], r["w"], r["h"]))
    for link in data["links"]:
        out.add(sc.Path([tuple(p) for p in link["path"]], arrow=True))
        out.add(sc.Text(link["label_at"][0], link["label_at"][1], link["label"], LABEL_SIZE))
    return out


class PageData(unittest.TestCase):
    """The page data has the shape interfaces.md gives, filled from the spec and the kinds."""

    def test_the_page_data_holds_every_field_of_the_agreed_shape(self):
        record = stamped(
            document={"title": "The report", "address": "https://example.org/report"},
        )
        data = placed(record)
        self.assertEqual(
            set(data),
            {
                "title",
                "subtitle",
                "lang",
                "size",
                "groups",
                "components",
                "links",
                "boxes",
                "box_min",
                "keep_in",
                "errors",
            },
        )
        self.assertIsNone(data["errors"])
        self.assertEqual((data["title"], data["subtitle"], data["lang"]), ("Costs rose.", "What changed?", "en"))
        self.assertEqual([g["id"] for g in data["groups"]], ["g1", "g2"])
        self.assertEqual(set(data["groups"][0]), {"id", "title", "x", "y", "w", "h"})
        first, second = data["components"]
        self.assertEqual(
            set(first),
            {"id", "kind", "name", "point", "x", "y", "w", "h", "moved", "svg", "text", "source", "links"},
        )
        self.assertEqual(first["name"], "Demo list, for a short list of marked values")
        self.assertEqual((first["kind"], first["point"], first["moved"]), ("demo", "Cost doubled.", False))
        self.assertEqual(first["text"], "2023: 4\n2024: 8 (yes)")
        self.assertEqual(first["source"], {"text": "report p. 3", "section": None, "quote": None, "url": None})
        self.assertEqual(
            second["source"],
            {"text": "the log", "section": "2", "quote": None, "url": "https://example.org/report#2"},
        )
        self.assertEqual(first["links"], [{"to": "c2", "label": "drives"}])
        self.assertEqual(second["links"], [])
        self.assertTrue(first["svg"].startswith("<svg"), first["svg"][:40])
        self.assertIn('aria-label="Cost doubled."', first["svg"])
        self.assertIn("2024: 8", first["svg"])
        (link,) = data["links"]
        self.assertEqual((link["from"], link["to"], link["label"]), ("c1", "c2", "drives"))
        self.assertEqual(set(link), {"from", "to", "label", "path", "label_at"})
        self.assertEqual(data["boxes"], [])
        json.dumps(data)  # the page fetches it as JSON

    def test_a_source_with_its_quote_and_url_is_passed_whole(self):
        source = {"text": "Ginns 2006", "section": "Results", "quote": "d = 0.78", "url": "https://example.org/g"}
        data = placed(canvas_of([demo("a", "g", source=source)]))
        self.assertEqual(data["components"][0]["source"], source)

    def test_marker_ids_of_a_drawing_start_with_its_component_id(self):
        def arrow_scene(data, frame, point):
            out = sc.Scene(sc.Box(0, 0, 300, 200))
            out.add(sc.Line(20, 100, 200, 100, arrow=True))
            return out

        with mock.patch.object(show_demo_kind, "scene", arrow_scene):
            data = placed(canvas_of([demo("a", "g"), demo("b", "g")]))
        for c in data["components"]:
            self.assertIn(f'id="{c["id"]}-sb-arrow-ink"', c["svg"])
            self.assertIn(f"url(#{c['id']}-sb-arrow-ink)", c["svg"])

    def test_a_canvas_with_no_components_is_an_empty_map(self):
        data = placed(stamped(groups=[], components=[], links=[]))
        self.assertEqual((data["groups"], data["components"], data["links"], data["boxes"]), ([], [], [], []))
        self.assertGreater(data["size"]["w"], 0)
        self.assertGreater(data["size"]["h"], 0)


class Placement(unittest.TestCase):
    """D4: groups as outlines in spec order, left to right; each component a cell sized from its scene's frame, packed
    in rows inside its group; computed placements never overlap (S27)."""

    def test_groups_run_left_to_right_in_spec_order_and_hold_their_components(self):
        record = canvas_of([demo("a", "g1"), demo("b", "g2"), tall("c", "g1"), demo("d", "g3")])
        data = placed(record)
        groups = {g["id"]: g for g in data["groups"]}
        self.assertEqual(list(groups), ["g1", "g2", "g3"])
        reading = sorted(groups.values(), key=lambda g: (g["y"], g["x"]))  # left to right, then the next row
        self.assertEqual([g["id"] for g in reading], ["g1", "g2", "g3"])
        self.assertLess(groups["g1"]["x"], groups["g2"]["x"])
        for c in data["components"]:
            group = next(x["group"] for x in record["components"] if x["id"] == c["id"])
            self.assertTrue(inside(rect(c), rect(groups[group])), c["id"])
        boxes = [rect(c) for c in data["components"]]
        for i, a in enumerate(boxes):
            for b in boxes[i + 1 :]:
                self.assertFalse(overlap(a, b), (a, b))
        outlines = [rect(g) for g in data["groups"]]
        for i, a in enumerate(outlines):
            for b in outlines[i + 1 :]:
                self.assertFalse(overlap(a, b), (a, b))

    def test_a_cell_is_sized_from_the_frame_the_scene_returns(self):
        data = placed(canvas_of([tall("short", "g", items=1), tall("long", "g", items=8)]))
        short, long = data["components"]
        frame = show_tall_kind.scene({"items": ["v"] * 8}, sc.Box(0, 0, *show_tall_kind.SIZE), []).frame
        self.assertGreater(frame.h, show_tall_kind.SIZE[1])
        self.assertGreaterEqual(long["h"], frame.h)
        self.assertGreater(long["h"], short["h"])
        self.assertGreaterEqual(long["w"], frame.w)
        match = re.search(r'viewBox="0 0 (\S+) (\S+)"', long["svg"])
        self.assertEqual((float(match[1]), float(match[2])), (frame.w, frame.h))

    def test_cells_are_packed_in_rows_inside_a_group(self):
        data = placed(canvas_of([demo(f"c{i}", "g") for i in range(9)]))
        rows = sorted({c["y"] for c in data["components"]})
        self.assertGreater(len(rows), 1)
        self.assertLess(len(rows), 9)
        for y in rows:
            row = sorted((c for c in data["components"] if c["y"] == y), key=lambda c: c["x"])
            self.assertEqual([c["id"] for c in row], sorted((c["id"] for c in row), key=lambda i: int(i[1:])))

    def test_many_groups_wrap_into_rows(self):
        components = [demo(f"c{i}", f"g{i}", items=4) for i in range(8)]
        data = placed(canvas_of(components))
        self.assertGreater(len({g["y"] for g in data["groups"]}), 1)

    def test_the_same_spec_and_log_place_the_same_canvas(self):
        record = canvas_of([demo("a", "g1"), tall("b", "g2")], links=[{"from": "a", "to": "b", "label": "x"}])
        self.assertEqual(placed(record), placed(json.loads(json.dumps(record))))


class Moves(unittest.TestCase):
    """S16 and S32: the latest move per component places it, whatever its size; the others go around it."""

    def record(self, items=2):
        return canvas_of([tall("a", "g", items=items), demo("b", "g"), demo("c", "g")])

    def test_a_moved_component_sits_at_its_move_and_the_others_go_around_it(self):
        computed = placed(self.record())
        b = next(c for c in computed["components"] if c["id"] == "b")
        move = {"type": "move", "component": "a", "x": b["x"] + 10, "y": b["y"] + 10}  # onto b's computed place
        data = placed(self.record(), [move])
        a = next(c for c in data["components"] if c["id"] == "a")
        self.assertEqual((a["x"], a["y"], a["moved"]), (move["x"], move["y"], True))
        for other in data["components"]:
            if other["id"] != "a":
                self.assertFalse(other["moved"])
                self.assertFalse(overlap(rect(other), rect(a)), other["id"])
                for g in data["groups"]:
                    self.assertFalse(overlap(rect(g), rect(a)), g["id"])

    def test_the_move_stays_when_the_spec_changes_the_size_of_the_moved_component(self):
        move = {"type": "move", "component": "a", "x": 900, "y": 1200}
        before = placed(self.record(items=1), [move])
        after = placed(self.record(items=5), [move])
        a0, a1 = (next(c for c in d["components"] if c["id"] == "a") for d in (before, after))
        self.assertEqual((a0["x"], a0["y"]), (900, 1200))
        self.assertEqual((a1["x"], a1["y"]), (900, 1200))
        self.assertGreater(a1["h"], a0["h"])

    def test_the_latest_of_two_moves_is_used(self):
        moves = [
            {"type": "move", "component": "b", "x": 700, "y": 900},
            {"type": "move", "component": "b", "x": 1500, "y": 300},
        ]
        b = next(c for c in placed(self.record(), moves)["components"] if c["id"] == "b")
        self.assertEqual((b["x"], b["y"], b["moved"]), (1500, 300, True))

    def test_with_no_log_every_component_takes_the_computed_layout(self):
        data = placed(self.record(), [])
        self.assertFalse(any(c["moved"] for c in data["components"]))
        self.assertEqual(data, placed(self.record(), None))

    def test_a_move_for_a_component_the_spec_no_longer_holds_is_ignored(self):
        ghost = {"type": "move", "component": "gone", "x": 5000, "y": 5000}
        self.assertEqual(placed(self.record(), [ghost]), placed(self.record(), []))

    def test_the_digest_names_a_moved_component_that_overlaps_another(self):
        computed = placed(self.record())
        b = next(c for c in computed["components"] if c["id"] == "b")
        events = [
            {"type": "move", "component": "a", "x": 2000, "y": 2000},
            {"type": "move", "component": "c", "x": 2010, "y": 2010},
        ]
        with kinds():
            lines = spec.digest(self.record(), events)
        self.assertIn("move puts 'c' over 'a'", lines)
        clear = [{"type": "move", "component": "a", "x": b["x"] + 4000, "y": 100}]
        with kinds():
            self.assertFalse([line for line in spec.digest(self.record(), clear) if "over" in line])


class Boxes(unittest.TestCase):
    """S18 and S31: a component that fills a live box takes its place and size; a deleted box is not drawn."""

    BOX = {"type": "box", "id": "b1", "x": 1800, "y": 200, "w": 700, "h": 500, "note": "show cost against time here"}

    def record(self, fills="b1"):
        return canvas_of([demo("a", "g"), demo("b", "g", fills=fills) if fills else demo("b", "g")])

    def test_a_live_box_no_component_fills_is_listed(self):
        data = placed(self.record(fills=None), [self.BOX])
        self.assertEqual(
            data["boxes"], [{"id": "b1", "x": 1800, "y": 200, "w": 700, "h": 500, "note": self.BOX["note"]}]
        )
        for c in data["components"]:
            self.assertFalse(overlap(rect(c), rect(self.BOX)), c["id"])

    def test_a_component_that_fills_a_box_takes_its_place_and_size_and_the_box_is_not_drawn(self):
        data = placed(self.record(), [self.BOX])
        b = next(c for c in data["components"] if c["id"] == "b")
        self.assertEqual((b["x"], b["y"], b["w"], b["h"]), (1800, 200, 700, 500))
        self.assertEqual(data["boxes"], [])
        a = next(c for c in data["components"] if c["id"] == "a")
        self.assertFalse(overlap(rect(a), rect(b)))

    def test_the_scene_of_a_filling_component_is_laid_out_within_the_box(self):
        seen = []
        real = show_demo_kind.scene

        def spy(data, frame, point):
            seen.append(frame)
            return real(data, frame, point)

        with mock.patch.object(show_demo_kind, "scene", spy):
            placed(canvas_of([demo("b", "g", fills="b1")]), [self.BOX])
        self.assertTrue(seen)
        self.assertTrue(all(f.w <= 700 and f.h < 500 for f in seen[-1:]), seen)

    def test_data_that_collides_only_in_a_small_box_is_refused_naming_the_box(self):
        def cramped(data, frame, point):  # two labels on one spot below 150 units of height
            out = sc.Scene(sc.Box(0, 0, frame.w, max(frame.h, 100)))
            out.add(sc.Text(20, 50, "first", 16))
            out.add(sc.Text(20 if frame.h < 150 else 150, 50, "second", 16))
            return out

        record = canvas_of([demo("b", "g", fills="b1")])
        small = {**self.BOX, "w": 400, "h": 250}
        with mock.patch.object(show_demo_kind, "scene", cramped), kinds():
            self.assertEqual(spec.problems(record, [self.BOX]), [])
            refused = spec.problems(record, [small])
            self.assertEqual(spec.problems(canvas_of([demo("b", "g")]), [small]), [])
            frame = canvas.frame_for(record["components"][0], show_demo_kind, spec.live_boxes([small]))
        self.assertLess(frame.h, 150)
        (problem,) = refused
        self.assertEqual(problem[0], "components[0].data")
        self.assertIn("cannot be drawn in box 'b1' without a collision", problem[1])
        self.assertIn("a larger box, or less data", problem[1])

    def test_a_frame_is_never_narrower_than_the_kind_prefers(self):
        narrow = {**self.BOX, "w": 200, "h": 900}
        component = demo("b", "g", fills="b1")
        frame = canvas.frame_for(component, show_demo_kind, spec.live_boxes([narrow]))
        self.assertGreaterEqual(frame.w, show_demo_kind.SIZE[0])

    def test_a_deleted_box_is_not_drawn_and_its_component_takes_its_computed_place(self):
        events = [self.BOX, {"type": "delete", "to": "b1"}]
        data = placed(self.record(fills=None), events)
        self.assertEqual(data["boxes"], [])
        computed = placed(self.record(fills=None), [])
        self.assertEqual(data["components"], computed["components"])

    def test_a_component_whose_box_was_deleted_falls_back_to_the_computed_layout(self):
        data = placed(self.record(), [self.BOX, {"type": "delete", "to": "b1"}])
        computed = placed(self.record(fills=None), [])
        self.assertEqual(
            [(c["id"], c["x"], c["y"], c["w"], c["h"]) for c in data["components"]],
            [(c["id"], c["x"], c["y"], c["w"], c["h"]) for c in computed["components"]],
        )
        self.assertEqual(data["boxes"], [])


class BoxMin(unittest.TestCase):
    """D24: the page data carries the smallest box every registered kind fits, which New box draws at least."""

    def test_every_kinds_documented_example_fills_a_box_min_box_and_check_passes(self):
        least = canvas.box_min()
        self.assertEqual(set(least), {"w", "h"})
        box = {"type": "box", "id": "b", "x": 100, "y": 100, **least, "note": "here", "by": "user", "at": AT}
        for name, module in registry.KINDS.items():
            with self.subTest(name):
                component = {
                    "id": "c1",
                    "group": "g1",
                    "kind": name,
                    "point": "A short point.",
                    "source": "report p. 3",
                    "fills": "b",
                    "data": docs.example(module),
                }
                record = stamped(groups=[{"id": "g1", "title": "G"}], components=[component], links=[])
                self.assertEqual(spec.problems(record, [box]), [])
        narrower = {"w": least["w"] - 1, "h": least["h"]}
        self.assertTrue([m for m in registry.KINDS.values() if canvas.narrow(m, narrower)], "the width is the least")

    def test_the_stored_box_min_is_what_the_examples_need_A77(self):
        """When this fails, a kind's example or the cell's parts changed: put the pair it shows in canvas.BOX_MIN."""
        examples = [(m, docs.example(m)) for m in registry.KINDS.values()]
        inner = max(max(float(m.SIZE[0]), m.scene(d, sc.Box(0, 0, *m.SIZE), []).frame.w) for m, d in examples)
        height = 0.0
        for module, data in examples:
            tall = float(module.SIZE[1])
            for _ in range(4):  # a drawing given more height may ask for more: draw again at what it asked
                drawn = module.scene(data, sc.Box(0, 0, inner, tall), []).frame
                if drawn.h <= tall + 0.5:
                    break
                tall = drawn.h
            height = max(height, tall + canvas._chrome(inner, {"point": "x", "source": "x"}, module, None))
        self.assertEqual(canvas.BOX_MIN, (math.ceil(inner + 2 * canvas.CELL_EDGE), math.ceil(height)))

    def test_neither_the_page_data_nor_the_exported_file_draws_an_example_A77(self):
        with kinds(), mock.patch.object(docs, "example", side_effect=AssertionError("an example was drawn")):
            record = canvas_of([demo("a", "g")])
            self.assertIn("box_min", placed(record))
            self.assertIn("box_min", canvas.standalone(record, []))

    def test_the_page_data_carries_box_min_and_keep_in(self):
        with kinds():
            least = canvas.box_min()
        data = placed(canvas_of([demo("a", "g")]))
        self.assertEqual(data["box_min"], least)
        self.assertEqual(data["keep_in"], canvas.KEEP_IN)

    def test_the_page_tests_fixture_carries_the_real_box_min(self):
        held = json.loads((HERE / "fixtures" / "show-canvas" / "page-data.json").read_text(encoding="utf-8"))
        self.assertEqual(held["box_min"], canvas.box_min())


TALL = HERE / "fixtures" / "show-canvas" / "tall-matrix.json"


def tall_matrix():
    """The page data of a canvas with one 40-row comparison matrix, as /data gives it from the real matrix kind: the page
    test opens it, taller than the window (lesson L5). `python3 tests/test_show_canvas.py --write` rebuilds the file."""
    rows = [
        {
            "label": f"Requirement {n + 1}",
            "tags": ["ci"] if n % 2 else ["versions"],
            "cells": [{"mark": "yes"}, {"mark": "partly" if n % 3 else "no"}],
        }
        for n in range(40)
    ]
    data = {
        "options": ["Lantern", "Quill"],
        "uses": [{"id": "versions", "label": "Compare skill versions"}, {"id": "ci", "label": "Run in CI"}],
        "groups": [{"title": "Requirements", "rows": rows}],
    }
    matrix = {
        "id": "m1",
        "group": "g1",
        "kind": "matrix",
        "point": "Lantern meets the most requirements.",
        "source": "Made-up data",
        "data": data,
    }
    record = stamped(groups=[{"id": "g1", "title": "Options"}], components=[matrix], links=[])
    return record, canvas.page_data(record, [])


EXAMPLE = HERE / "fixtures" / "show-canvas" / "example-matrix.json"


def example_matrix():
    """The page data of a canvas with the matrix kind's documented example: short and wide, it fits the window, and the
    page test opens it fitted. `python3 tests/test_show_canvas.py --write` rebuilds the file."""
    matrix = {
        "id": "m1",
        "group": "g1",
        "kind": "matrix",
        "point": "Lantern meets the most requirements.",
        "source": "Made-up data",
        "data": docs.example(registry.KINDS["matrix"]),
    }
    record = stamped(groups=[{"id": "g1", "title": "Options"}], components=[matrix], links=[])
    return record, canvas.page_data(record, [])


class TallMatrix(unittest.TestCase):
    def test_the_page_tests_example_matrix_is_the_real_page_data(self):
        record, data = example_matrix()
        self.assertEqual(spec.problems(record, []), [])
        self.assertEqual(json.loads(EXAMPLE.read_text(encoding="utf-8")), data, "rebuild with --write")
        c = data["components"][0]
        self.assertGreater(c["w"] / c["h"], 1000 / 800, "wider than the test's view, for its size")

    def test_the_page_tests_tall_matrix_is_the_real_page_data(self):
        record, data = tall_matrix()
        self.assertEqual(spec.problems(record, []), [])
        held = json.loads(TALL.read_text(encoding="utf-8"))
        self.assertEqual(held, data, "rebuild with python3 tests/test_show_canvas.py --write")
        self.assertGreater(data["components"][0]["h"], 1600, "taller than any window at a readable size")


class NewBoxWalk(unittest.TestCase):
    """D24 and S4 of the design walk, through the path the user and the agent go through, on the real kinds: the page
    reads box_min from /data and sends a New box at that size, centred where the user clicked; the agent fills it with
    a component of the widest kind; check passes and /data draws the component in the box. Moving the box (box_change)
    moves the component, and the move survives a reload of /data."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = repository(tmp.name)
        patch = mock.patch.dict("os.environ", {"BETTER_AI_SKILL": SKILL})
        patch.__enter__()
        self.addCleanup(patch.__exit__, None, None, None)
        self.folder = Path(self.cwd, UNIT)
        figure = registry.KINDS["figure"]
        self.first = {
            "id": "c1",
            "group": "g1",
            "kind": "figure",
            "point": "Costs doubled.",
            "source": "report p. 3",
            "data": docs.example(figure),
        }
        fields = {"title": "Costs rose.", "subtitle": "What changed?", "lang": "en", "links": []}
        fields |= {"groups": [{"id": "g1", "title": "Cost"}], "components": [self.first]}
        done = call(SKILL, "create", UNIT, "--by", "t", stdin=json.dumps(fields), cwd=self.cwd)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.unit = paths.resolve_unit(str(self.folder), cli.load(resources.build_info({"BETTER_AI_SKILL": SKILL})))
        spec_ = page.spec_of(self.unit.skill)
        conv = page.Conversation(self.unit, spec_, page.load_docs(self.unit.skill))
        server = page.make_server(self.unit, spec_, conv, resources.build_info())
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base, self.token = f"http://127.0.0.1:{server.server_address[1]}", server.token

    def data(self):
        request = urllib.request.Request(self.base + "/data", headers={"X-Page-Token": self.token})
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read())

    def send(self, method, params):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        headers = {"Content-Type": "application/json", "Origin": self.base, "X-Page-Token": self.token}
        with urllib.request.urlopen(urllib.request.Request(self.base + "/rpc", body, headers), timeout=10) as r:
            answer = json.loads(r.read())
        self.assertEqual(answer.get("result"), "saved", answer)

    def test_a_new_box_fits_the_widest_kind_and_its_move_survives_a_reload(self):
        least = self.data()["box_min"]
        at = (1400, 1000)  # where the user clicked, in canvas units: the page centres the box there
        box = {"id": "b-new", "x": at[0] - least["w"] // 2, "y": at[1] - least["h"] // 2, **least, "note": "lanes"}
        self.send("box", box)
        self.assertEqual(
            [(b["x"], b["y"], b["w"], b["h"]) for b in self.data()["boxes"]], [(box["x"], box["y"], box["w"], box["h"])]
        )

        widest = max(registry.KINDS.values(), key=lambda m: m.SIZE[0])
        lanes = {
            "id": "c2",
            "group": "g1",
            "kind": widest.KIND,
            "point": "Each team hands over twice.",
            "source": "report p. 4",
            "fills": "b-new",
            "data": docs.example(widest),
        }
        done = call(SKILL, "set", UNIT, "canvas", stdin=json.dumps({"components": [self.first, lanes]}), cwd=self.cwd)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        done = call(SKILL, "check", UNIT, cwd=self.cwd)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        drawn = next(c for c in self.data()["components"] if c["id"] == "c2")
        self.assertEqual((drawn["x"], drawn["y"], drawn["w"], drawn["h"]), (box["x"], box["y"], box["w"], box["h"]))

        moved = {"to": "b-new", "x": box["x"] + 200, "y": box["y"] + 100, "w": box["w"] + 40, "h": box["h"] + 20}
        self.send("box_change", moved)
        again = next(c for c in self.data()["components"] if c["id"] == "c2")  # a reload reads /data again
        self.assertEqual((again["x"], again["y"], again["w"], again["h"]), tuple(moved[k] for k in "xywh"))
        self.assertEqual(call(SKILL, "check", UNIT, cwd=self.cwd).returncode, 0)

    def test_a_box_and_a_move_sent_at_keep_in_are_kept_where_the_page_drew_them(self):
        data = self.data()
        keep, least = data["keep_in"], data["box_min"]
        self.send("box", {"id": "b-edge", "x": keep, "y": keep, **least, "note": "here"})
        self.send("box_change", {"to": "b-edge", "x": keep, "y": keep, "w": least["w"], "h": least["h"]})
        self.send("move", {"component": "c1", "x": keep, "y": keep})
        again = self.data()  # a reload
        (drawn,) = again["boxes"]
        self.assertEqual((drawn["x"], drawn["y"]), (keep, keep))
        c1 = next(c for c in again["components"] if c["id"] == "c1")
        self.assertEqual((c1["x"], c1["y"]), (keep, keep))

    def test_a_moved_box_no_component_fills_is_drawn_where_it_was_dropped(self):
        least = self.data()["box_min"]
        self.send("box", {"id": "b-1", "x": 300, "y": 2000, **least, "note": "here"})
        self.send("box_change", {"to": "b-1", "x": 500, "y": 2100, "w": least["w"], "h": least["h"] + 100})
        (drawn,) = self.data()["boxes"]
        self.assertEqual((drawn["x"], drawn["y"], drawn["w"], drawn["h"]), (500, 2100, least["w"], least["h"] + 100))


class Links(unittest.TestCase):
    """S27: every link ends in an arrowhead at its target and carries its label beside its run."""

    def test_a_link_runs_from_its_source_to_an_arrowhead_on_its_target(self):
        record = canvas_of(
            [demo("a", "g1"), demo("b", "g1"), tall("c", "g2")],
            links=[{"from": "a", "to": "c", "label": "leads to"}, {"from": "c", "to": "b", "label": "back"}],
        )
        data = placed(record)
        where = {c["id"]: rect(c) for c in data["components"]}
        for link in data["links"]:
            path = link["path"]
            self.assertGreaterEqual(len(path), 2)
            self.assertTrue(on_edge(path[0], where[link["from"]]), link)
            self.assertTrue(on_edge(path[-1], where[link["to"]]), link)
            for p, q in zip(path, path[1:], strict=False):
                self.assertTrue(p[0] == q[0] or p[1] == q[1], f"not square: {p} {q}")
        self.assertEqual(sc.problems(whole_scene(data)), [])

    def test_a_label_sits_beside_its_own_link_even_when_long(self):
        # A reader matches a label to its arrow by nearness: a label far from its link reads as belonging to another.
        long = "is confirmed by the pilot results"
        record = canvas_of(
            [demo("a", "g1"), demo("b", "g1"), demo("c", "g2"), demo("d", "g2")],
            links=[{"from": "a", "to": "b", "label": long}, {"from": "c", "to": "d", "label": "produces"}],
        )
        data = placed(record)
        for link in data["links"]:
            box = label_box(link)
            near = min(_gap_to_segment(box, p, q) for p, q in zip(link["path"], link["path"][1:], strict=False))
            with self.subTest(label=link["label"]):
                self.assertLessEqual(near, 12, f"label {near:.0f} units from its link")
        self.assertEqual(sc.problems(whole_scene(data)), [])

    def test_linked_components_of_a_group_are_placed_in_the_links_direction(self):
        # Arrows run with the reading order: a link's target comes after its source, whatever the spec's order.
        record = canvas_of(
            [demo("a", "g1"), demo("b", "g1"), demo("c", "g1")],
            links=[{"from": "c", "to": "a", "label": "feeds"}, {"from": "b", "to": "c", "label": "makes"}],
        )
        data = placed(record)
        at = {c["id"]: (c["y"], c["x"]) for c in data["components"]}
        self.assertLess(at["b"], at["c"])
        self.assertLess(at["c"], at["a"])

    def test_a_cycle_inside_a_group_still_places_every_component(self):
        record = canvas_of(
            [demo("a", "g1"), demo("b", "g1")],
            links=[{"from": "a", "to": "b", "label": "x"}, {"from": "b", "to": "a", "label": "y"}],
        )
        self.assertEqual(sorted(c["id"] for c in placed(record)["components"]), ["a", "b"])


def _gap_to_segment(box, p, q):
    """The distance from a box to a square segment p-q."""
    x0, x1 = min(p[0], q[0]), max(p[0], q[0])
    y0, y1 = min(p[1], q[1]), max(p[1], q[1])
    dx = max(x0 - (box.x + box.w), box.x - x1, 0)
    dy = max(y0 - (box.y + box.h), box.y - y1, 0)
    return max(dx, dy)


class UserPath(unittest.TestCase):
    """S31 and S18 through the path the user goes through: create, the log the page writes, check, and `/data`."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = repository(tmp.name)
        for p in (kinds(), mock.patch.dict("os.environ", {"BETTER_AI_SKILL": SKILL})):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)
        self.folder = Path(self.cwd, UNIT)

    def unit(self, components, log):
        record = {k: v for k, v in canvas_of(components).items() if k not in ("type", "at", "by", "format")}
        done = call(SKILL, "create", UNIT, "--by", "t", stdin=json.dumps(record), cwd=self.cwd)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        (self.folder / "conversation.jsonl").write_text("".join(json.dumps(e) + "\n" for e in log), encoding="utf-8")
        return paths.resolve_unit(str(self.folder), cli.load(resources.build_info({"BETTER_AI_SKILL": SKILL})))

    def fill(self, cid, box):
        path = self.folder / "spec.json"
        head = json.loads(path.read_text())
        for c in head["components"]:
            if c["id"] == cid:
                c["fills"] = box
        path.write_text(json.dumps(head), encoding="utf-8")

    def test_a_component_whose_box_was_deleted_takes_its_computed_place_through_check_and_data(self):
        box = {
            "type": "box",
            "id": "e4",
            "x": 1800,
            "y": 200,
            "w": 700,
            "h": 500,
            "note": "here",
            "by": "user",
            "at": AT,
        }
        unit = self.unit([demo("a", "g"), demo("c3", "g")], [box])
        self.fill("c3", "e4")
        with (self.folder / "conversation.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps({"type": "delete", "to": "e4", "by": "user", "at": AT}) + "\n")
        done = call(SKILL, "check", UNIT, cwd=self.cwd)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("box e4 was deleted; 'c3' takes its computed place", done.stdout)
        data = commands.load(unit)
        self.assertIsNone(data.get("errors"), data.get("errors"))
        computed = placed(canvas_of([demo("a", "g"), demo("c3", "g")]))
        c3 = next(c for c in data["components"] if c["id"] == "c3")
        self.assertEqual((c3["x"], c3["y"]), next((c["x"], c["y"]) for c in computed["components"] if c["id"] == "c3"))

    def test_a_fills_naming_a_box_never_drawn_is_still_refused(self):
        self.unit([demo("a", "g")], [])
        self.fill("a", "zz")
        done = call(SKILL, "check", UNIT, cwd=self.cwd)
        self.assertEqual(done.returncode, 1)
        self.assertIn("components[0].fills: no box 'zz'", done.stdout)

    def test_a_component_too_large_for_the_box_it_fills_is_refused_not_shrunk(self):
        # wide enough for the kind (D21), too short for its drawing
        small = {
            "type": "box",
            "id": "b1",
            "x": 1800,
            "y": 200,
            "w": 400,
            "h": 150,
            "note": "here",
            "by": "user",
            "at": AT,
        }
        unit = self.unit([demo("a", "g")], [small])
        self.fill("a", "b1")
        done = call(SKILL, "check", UNIT, cwd=self.cwd)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertRegex(
            done.stdout,
            r"components\[0\]\.data: needs 358×\d+ units to draw, more than box 'b1' holds; "
            r"a larger box, or less data",
        )
        self.assertTrue(commands.load(unit)["errors"])

    def test_a_box_narrower_than_the_kind_prefers_is_refused_by_check(self):
        narrow = {
            "type": "box",
            "id": "b1",
            "x": 1800,
            "y": 200,
            "w": 250,
            "h": 900,
            "note": "here",
            "by": "user",
            "at": AT,
        }
        unit = self.unit([demo("a", "g")], [narrow])
        self.fill("a", "b1")
        done = call(SKILL, "check", UNIT, cwd=self.cwd)
        self.assertEqual(done.returncode, 1, done.stdout)
        wide = show_demo_kind.SIZE[0] + 2 * canvas.CELL_EDGE
        self.assertIn(
            f"components[0].data: needs at least {wide} units wide; box 'b1' is narrower; a larger box, or less data",
            done.stdout,
        )
        self.assertTrue(commands.load(unit)["errors"])


class Limits(unittest.TestCase):
    def test_a_link_label_is_at_most_60_characters(self):
        record = canvas_of([demo("a", "g"), demo("b", "g")], links=[{"from": "a", "to": "b", "label": "x" * 61}])
        with kinds():
            found = [f"{f}: {m}" for f, m in spec.problems(record, [])]
            self.assertEqual(registry.LIMITS["link_label"], 60)
            self.assertEqual(spec.build_schema()["$defs"]["link"]["properties"]["label"]["maxLength"], 60)
        self.assertEqual(found, [], "the schema bounds it: no second check")
        ok = canvas_of([demo("a", "g"), demo("b", "g")], links=[{"from": "a", "to": "b", "label": "x" * 60}])
        with kinds():
            self.assertEqual(spec.problems(ok, []), [])

    def test_a_group_whose_components_are_all_placed_by_the_user_keeps_its_outline_and_title(self):
        record = canvas_of([demo("a", "g1"), demo("b", "g2")])
        data = placed(record, [{"type": "move", "component": "b", "x": 3000, "y": 100}])
        groups = {g["id"]: g for g in data["groups"]}
        self.assertEqual(list(groups), ["g1", "g2"])
        self.assertEqual(groups["g2"]["title"], "Group g2")
        self.assertFalse(overlap(rect(groups["g2"]), rect(groups["g1"])))

    def test_moves_and_boxes_are_kept_at_the_frame_margin(self):
        events = [
            {"type": "move", "component": "a", "x": 0, "y": 20},
            {"type": "box", "id": "b1", "x": -5, "y": 3, "w": 300, "h": 200, "note": "n"},
        ]
        data = placed(canvas_of([demo("a", "g"), demo("b", "g")]), events)
        a = next(c for c in data["components"] if c["id"] == "a")
        self.assertEqual((a["x"], a["y"]), (12, 20))
        self.assertEqual((data["boxes"][0]["x"], data["boxes"][0]["y"]), (12, 12))


# ---------------------------------------------------------------- random canvases

WORDS = "cost time review round finding source value total share rate model agent page canvas group".split()


def words(rng, most):
    out = rng.choice(WORDS)
    while len(out) < most:
        word = rng.choice(WORDS)
        if len(out) + 1 + len(word) > most:
            break
        out += " " + word
    return out


REAL = [module for name, module in sorted(registry.KINDS.items()) if name not in KINDS]


def random_canvas(seed, modules=(show_demo_kind, show_tall_kind)):
    """A valid canvas and log: up to 12 components in up to 4 groups, up to 10 links, some moves and boxes. Moved
    components and boxes are kept apart from each other, as a person drops them in free space."""
    rng = random.Random(seed)
    group_count = rng.randint(1, 4)
    groups = [{"id": f"g{i}", "title": words(rng, rng.choice((6, 20, 40))).capitalize()} for i in range(group_count)]
    count = rng.randint(group_count, 12)
    components = []
    for i in range(count):
        group = f"g{i}" if i < group_count else f"g{rng.randrange(group_count)}"
        module = rng.choice(modules)
        components.append(
            {
                "id": f"c{i}",
                "group": group,
                "kind": module.KIND,
                "point": words(rng, rng.choice((20, 60, 119))).capitalize() + ".",
                "source": words(rng, 50),
                "data": module.sample(rng),
            }
        )
    links = [
        {"from": f"c{rng.randrange(count)}", "to": f"c{rng.randrange(count)}", "label": words(rng, rng.choice((8, 40)))}
        for _ in range(rng.randint(0, 10))
    ]
    record = stamped(groups=groups, components=components, links=links)
    sizes = {c["id"]: (c["w"], c["h"]) for c in placed(record)["components"]}
    fixed = []
    events = []

    def free_spot(w, h):
        for _ in range(200):
            x, y = rng.randint(12, 4000), rng.randint(12, 3000)
            spot = sc.Box(x, y, w, h)
            if not any(overlap(spot, other, 100) for other in fixed):
                fixed.append(spot)
                return x, y
        return None

    filled = set()
    for b in range(rng.choice((0, 0, 1, 2, 3))):
        # Most boxes are 700-1600 wide, so a real kind that fills one is drawn and reaches the scale-1 checks: a box a
        # component fills is sized from its cell, at least as large, within 700-1600 wide. One in five is narrower than
        # any kind's preferred width, so the refusal of a box too small stays tested.
        free = [c for c in components if c["id"] not in filled]
        chosen = rng.choice(free) if free and rng.random() < 0.5 else None
        if rng.random() < 0.2:
            w, h = rng.randint(200, 550), rng.randint(200, 700)
        elif chosen is not None:
            cw, ch = sizes[chosen["id"]]
            w = min(1600, max(700, math.ceil(cw * rng.uniform(1, 1.3))))
            h = math.ceil(ch * rng.uniform(1, 1.3))
        else:
            w, h = rng.randint(700, 1600), rng.randint(600, 1800)
        spot = free_spot(w, h)
        if spot is None:
            continue
        events.append({"type": "box", "id": f"b{b}", "x": spot[0], "y": spot[1], "w": w, "h": h, "note": "here"})
        if chosen is not None:
            chosen["fills"] = f"b{b}"
            filled.add(chosen["id"])
        if rng.random() < 0.3:
            events.append({"type": "delete", "to": f"b{b}"})  # a filled box too: its component goes back (S31)
    for c in rng.sample(components, rng.choice((0, 0, 1, 2, 3)) if len(components) >= 3 else 0):
        if c["id"] in filled:
            continue
        spot = free_spot(*sizes[c["id"]])
        if spot is not None:
            events.append({"type": "move", "component": c["id"], "x": spot[0], "y": spot[1]})
    if rng.random() < 0.2:
        events.append({"type": "move", "component": "nobody", "x": 10, "y": 10})
    return record, events


class RandomCanvases(unittest.TestCase):
    """200 random canvases (fixed seeds): no overlap of computed placements, every link ending in an arrowhead at its
    target, no link through a component, and the scene checks clean on the whole canvas."""

    # 200 canvases as 20 seeds of 10: a pull request runs every seed at least once (D13), BETTER_AI_SWEEP=full all 200.
    CASES = [(seed, n) for seed in range(20) for n in range(10)]

    def test_random_canvases_place_and_route_cleanly(self):
        for seed, n in sweep.cases(self.CASES, key=lambda c: c[0]):
            record, events = random_canvas(seed * 10 + n)
            with self.subTest(seed=seed * 10 + n):
                self.check(record, events)

    def test_random_canvases_of_the_library_kinds_place_and_route_cleanly(self):
        self.assertGreaterEqual(len(REAL), 10, [m.KIND for m in REAL])
        for seed, n in sweep.cases(self.CASES, key=lambda c: c[0]):
            record, events = random_canvas(seed * 10 + n, REAL)
            with self.subTest(seed=seed * 10 + n):
                self.check(record, events)

    def test_most_boxes_are_wide_enough_for_real_kinds_and_a_few_are_refused(self):
        """Most boxes are 700-1600 wide, so that a real kind that fills one reaches the drawn-at-scale-1 assertions; a
        narrow minority keeps the refusal path tested."""
        widths, accepted, refused = [], 0, 0
        for seed in range(200):
            record, events = random_canvas(seed, REAL)
            widths += [e["w"] for e in events if e["type"] == "box"]
            boxes = spec.live_boxes(events)
            if any(c.get("fills") in boxes for c in record["components"]):
                if spec.problems(record, events):
                    refused += 1
                else:
                    accepted += 1
        wide = sum(700 <= w <= 1600 for w in widths)
        self.assertGreaterEqual(wide / len(widths), 0.7, f"{wide} of {len(widths)} boxes are 700-1600 wide")
        self.assertTrue(any(w < 560 for w in widths), "no narrow box")
        self.assertGreaterEqual(accepted, refused, f"{accepted} filled canvases accepted, {refused} refused")
        self.assertGreaterEqual(refused, 1)

    def check(self, record, events):
        """Every case ends in a refusal of a component too large for the box it fills, or in a clean canvas whose
        drawings are all at scale 1 or more."""
        boxes = spec.live_boxes(events)
        with kinds():
            refused = spec.problems(record, events)
            if refused:
                for field, message in refused:
                    index = int(re.match(r"components\[(\d+)\]\.data$", field)[1])
                    self.assertIn(record["components"][index].get("fills"), boxes, (field, message))
                    self.assertIn("a larger box, or less data", message)
                return
            data = canvas.page_data(record, events)
            for c in data["components"]:
                component = next(x for x in record["components"] if x["id"] == c["id"])
                module = registry.KINDS[component["kind"]]
                vw, vh = (float(v) for v in re.search(r'viewBox="\S+ \S+ (\S+) (\S+)"', c["svg"]).groups())
                inner = c["w"] - 2 * canvas.CELL_EDGE
                body = c["h"] - canvas._chrome(inner, component, module, None)
                self.assertLessEqual(vw, inner + 0.5, f"{c['id']} drawn below scale 1 across")
                self.assertLessEqual(vh, body + 0.5, f"{c['id']} drawn below scale 1 down")
        by_id = {c["id"]: c for c in record["components"]}
        filling = {c["id"] for c in record["components"] if c.get("fills") in boxes}
        computed = [c for c in data["components"] if not c["moved"] and c["id"] not in filling]
        fixed = [c for c in data["components"] if c["moved"] or c["id"] in filling] + data["boxes"]
        groups = {g["id"]: rect(g) for g in data["groups"]}
        for i, a in enumerate(computed):
            group = by_id[a["id"]]["group"]
            self.assertTrue(inside(rect(a), groups[group]), a["id"])
            for b in computed[i + 1 :]:
                self.assertFalse(overlap(rect(a), rect(b)), (a["id"], b["id"]))
            for b in fixed:
                self.assertFalse(overlap(rect(a), rect(b)), (a["id"], b.get("id")))
            for gid, outline in groups.items():
                if gid != group:
                    self.assertFalse(overlap(rect(a), outline), (a["id"], gid))
        for g in groups.values():
            for b in fixed:
                self.assertFalse(overlap(g, rect(b)), b.get("id"))
        where = {c["id"]: rect(c) for c in data["components"]}
        solid = [rect(r) for r in data["components"] + data["boxes"]]
        self.assertEqual(len(data["links"]), len(record["links"]))
        for link in data["links"]:
            path = [tuple(p) for p in link["path"]]
            self.assertTrue(on_edge(path[0], where[link["from"]]), link)
            self.assertTrue(on_edge(path[-1], where[link["to"]]), link)
            for p, q in zip(path, path[1:], strict=False):
                self.assertTrue(p[0] == q[0] or p[1] == q[1], f"not square: {p} {q}")
                for box in solid:
                    self.assertFalse(enters(p, q, box), (link, box))
            label = label_box(link)
            for box in solid:
                self.assertFalse(overlap(label, box), (link["label"], box))
        self.assertEqual(sc.problems(whole_scene(data)), [])
        for r in data["components"] + data["boxes"] + data["groups"]:
            self.assertLessEqual(r["x"] + r["w"], data["size"]["w"])
            self.assertLessEqual(r["y"] + r["h"], data["size"]["h"])


# ---------------------------------------------------------------- the standalone file and /export

TEMPLATE = (
    '<html lang="{{LANG}}"><title>{{TITLE}}</title><style>{{CSS}}</style><main>{{MAIN}}</main>'
    '<script type="application/json" id="show-data">{{DATA}}</script><script>{{SHOW_JS}}</script></html>'
)


def bundled_template():
    return resources.read_text("show/page.html")


def with_template(text):
    real = resources.read_text
    return mock.patch.object(resources, "read_text", lambda name: text if name == "show/page.html" else real(name))


def data_in(html):
    found = re.search(r'<script type="application/json" id="show-data">(.*?)</script>', html, re.S)
    return json.loads(found[1])


class Standalone(unittest.TestCase):
    """S21: the standalone file holds the canvas alone, with styles, script and data inline."""

    def test_the_file_carries_the_page_data_its_styles_and_its_script(self):
        record = stamped(title="Costs <rose> & fell", lang="fr")
        events = [{"type": "move", "component": "c1", "x": 3000, "y": 100}]
        with kinds(), with_template(TEMPLATE):
            html = canvas.standalone(record, events)
            data = canvas.page_data(record, events)
        self.assertIn('<html lang="fr">', html)
        self.assertIn("<title>Costs &lt;rose&gt; &amp; fell</title>", html)
        self.assertEqual(data_in(html), data)
        carried = re.search(r'id="show-data">(.*?)</script>', html, re.S)[1]
        self.assertNotIn("<", carried)
        css = html.split("<style>", 1)[1].split("</style>", 1)[0]
        page_css, show_css = resources.read_text("page/page.css"), resources.read_text("show/show.css")
        self.assertTrue(css.startswith(page_css), "page.css first")
        self.assertIn(show_css, css)
        self.assertIn(resources.read_text("show/show.js"), html)
        self.assertIn(resources.read_text("show/main.html"), html)
        self.assertNotIn("{{", html)
        self.assertNotIn(resources.read_text("page/page.js"), html)  # no conversation
        self.assertNotIn("<script src=", html)

    def test_a_value_that_holds_a_marker_is_not_filled_in_again(self):
        with kinds(), with_template(TEMPLATE):
            html = canvas.standalone(stamped(title="{{DATA}} and {{CSS}}"), [])
        self.assertIn("<title>{{DATA}} and {{CSS}}</title>", html)

    def test_the_bundled_template_has_every_mark_the_file_fills(self):
        template = bundled_template()
        for mark in ("LANG", "TITLE", "CSS", "MAIN", "DATA", "SHOW_JS"):
            self.assertIn("{{" + mark + "}}", template)
        with kinds():
            html = canvas.standalone(stamped(), [])
            self.assertEqual(data_in(html), canvas.page_data(stamped(), []))


class ExportedFile(unittest.TestCase):
    """S21: the file `standalone` writes opens from disk in the page harness: show.js reads the inline data, fits the
    whole canvas, opens a component in place, and makes no request."""

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_file_opens_with_no_server(self):
        record = canvas_of(
            [demo("a", "g1"), tall("b", "g2"), demo("c", "g2")],
            links=[{"from": "a", "to": "b", "label": "leads to"}],
        )
        events = [
            {"type": "move", "component": "c", "x": 2400, "y": 200},
            {"type": "box", "id": "b1", "x": 2400, "y": 1200, "w": 500, "h": 400, "note": "show cost here"},
        ]
        with kinds():
            text = canvas.standalone(record, events)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "deck.html")
            path.write_text(text, encoding="utf-8")
            done = subprocess.run(
                ["node", str(HERE / "render-show-export.js"), str(path)], capture_output=True, text=True, timeout=60
            )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("3 components drawn from the file", done.stdout)


class Export(unittest.TestCase):
    """S21: `/export` answers the standalone file behind the page token, as an attachment named after the unit; it is
    the file `render` writes, with the same moves."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = repository(tmp.name)
        for p in (kinds(), mock.patch.dict("os.environ", {"BETTER_AI_SKILL": SKILL})):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)
        folder = Path(self.cwd, UNIT)
        folder.mkdir(parents=True)
        head = {**stamped(), "components": [demo("c1", "g1"), tall("c2", "g2")]}
        (folder / "spec.json").write_text(json.dumps(head), encoding="utf-8")
        log = [{"type": "move", "component": "c1", "x": 2600, "y": 300, "at": "2026-11-28T10:00:00Z", "by": "user"}]
        (folder / "conversation.jsonl").write_text("".join(json.dumps(e) + "\n" for e in log), encoding="utf-8")
        self.folder = folder
        self.unit = paths.resolve_unit(str(folder), cli.load(resources.build_info({"BETTER_AI_SKILL": SKILL})))

    def serve(self):
        spec_ = page.spec_of(self.unit.skill)
        conv = page.Conversation(self.unit, spec_, page.load_docs(self.unit.skill))
        server = page.make_server(self.unit, spec_, conv, resources.build_info())
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}", server.token

    def get(self, url, token=None):
        request = urllib.request.Request(url, headers={"X-Page-Token": token} if token else {})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, dict(response.headers), response.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers), error.read().decode()

    def test_export_needs_the_page_token(self):
        base, _ = self.serve()
        for token in (None, "wrong"):
            status, _, body = self.get(base + "/export", token)
            self.assertEqual(status, 401, body)

    def test_export_is_the_file_render_writes_with_the_same_moves_as_an_attachment(self):
        base, token = self.serve()
        status, headers, body = self.get(base + "/export", token)
        self.assertEqual(status, 200, body)
        self.assertEqual(headers["Content-Disposition"], 'attachment; filename="deck.html"')
        self.assertTrue(headers["Content-Type"].startswith("text/html"))
        done = call(SKILL, "render", UNIT, cwd=self.cwd)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(body, (self.folder / "page.html").read_text(encoding="utf-8"))
        with kinds():
            record = spec.without_nulls(json.loads((self.folder / "spec.json").read_text()))
            moved = canvas.page_data(record, commands.read_events(self.unit))
        c1 = next(c for c in moved["components"] if c["id"] == "c1")
        self.assertEqual((c1["x"], c1["y"]), (2600, 300))
        self.assertEqual(data_in(body), moved)  # the move is in the file

    def test_export_of_a_spec_with_errors_is_refused_with_them(self):
        head = json.loads((self.folder / "spec.json").read_text())
        head["components"][0]["kind"] = "svg"
        (self.folder / "spec.json").write_text(json.dumps(head), encoding="utf-8")
        base, token = self.serve()
        status, _, body = self.get(base + "/export", token)
        self.assertEqual(status, 409, body)
        self.assertIn("components[0].kind", body)


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        TALL.write_text(json.dumps(tall_matrix()[1], ensure_ascii=False) + "\n", encoding="utf-8")
        EXAMPLE.write_text(json.dumps(example_matrix()[1], ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        unittest.main()
