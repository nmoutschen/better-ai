"""Tests for the architecture diagram renderer."""

import copy
import json
import sys
import unittest
import xml.etree.ElementTree as ET
from itertools import pairwise
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from better_ai.architect import diagram  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"

NS = {"svg": "http://www.w3.org/2000/svg"}


def content(svg, element_id):
    group = ET.fromstring(svg).find(f".//*[@id='{element_id}']")
    return [] if group is None else [text.text for text in group.findall("svg:text", NS)]


def shared_lanes(layout):
    """Pairs of different edges whose vertical segments overlap on one x."""
    segments = [
        (ident, x1, min(y1, y2), max(y1, y2))
        for ident, points in layout["routes"].items()
        for (x1, y1), (x2, y2) in pairwise(points)
        if abs(x1 - x2) < 0.5 and abs(y1 - y2) > 0.5
    ]
    return [
        (a[0], b[0])
        for i, a in enumerate(segments)
        for b in segments[i + 1 :]
        if a[0] != b[0] and abs(a[1] - b[1]) < 4 and a[2] < b[3] and b[2] < a[3]
    ]


def services(names, edges):
    return {
        "containers": {
            "nodes": [{"id": name, "kind": "service", "label": name} for name in names],
            "edges": [{"id": f"{a}-{b}", "from": a, "to": b} for a, b in edges],
        }
    }


class DiagramTests(unittest.TestCase):
    def setUp(self):
        self.design = json.loads((FIXTURES / "architect-example" / "design.json").read_text(encoding="utf-8"))

    def test_check_refuses_unknown_kind(self):
        errors = diagram.validate(
            {"containers": {"nodes": [{"id": "x", "label": "X", "kind": "unknown-widget"}]}, "flows": []}
        )
        self.assertTrue(any("unknown-widget" in error for error in errors), errors)

    def test_check_reports_references_and_duplicate_ids(self):
        self.design["containers"]["edges"][0]["to"] = "missing-node"
        flow = self.design["flows"][0]
        flow["participants"][0]["box"] = "missing-box"
        flow["steps"][0]["from"] = "missing-participant"
        flow["steps"].append(copy.deepcopy(flow["steps"][0]))
        with self.assertRaises(ValueError) as error:
            diagram.layout(self.design)
        for message in ("missing-node", "missing-box", "missing-participant", "Duplicate id"):
            self.assertIn(message, str(error.exception))

    def test_ids_and_marker_references_across_views(self):
        self.design["flows"].append(copy.deepcopy(self.design["flows"][0]))
        layout = diagram.layout(self.design)
        ids = []
        for state in ("before", "after"):
            views = [diagram.svg_containers(layout, state)]
            views.extend(
                diagram.svg_flow(flow, state, layout, f"flow{i}") for i, flow in enumerate(self.design["flows"], 1)
            )
            for svg in views:
                root = ET.fromstring(svg)
                local = [element.attrib["id"] for element in root.iter() if "id" in element.attrib]
                ids.extend(local)
                for element in root.iter():
                    if marker := element.get("marker-end"):
                        self.assertIn(marker.removeprefix("url(#").removesuffix(")"), local)
        self.assertEqual(len(ids), len(set(ids)))

    def test_steps_keep_numbers_and_new_flow_counts_from_one(self):
        layout = diagram.layout(self.design)
        flow, new_flow = self.design["flows"]
        before = diagram.svg_flow(flow, "before", layout, "flow1")
        after = diagram.svg_flow(flow, "after", layout, "flow1")
        self.assertEqual(ET.fromstring(before).get("viewBox"), ET.fromstring(after).get("viewBox"))
        for state, svg in (("before", before), ("after", after)):
            self.assertIn("1", content(svg, f"flow1-{state}-step-s1"))
            self.assertIn("2", content(svg, f"flow1-{state}-step-s3"))
        self.assertIn("1a", content(after, "flow1-after-step-s2"))
        svg = diagram.svg_flow(new_flow, "after", layout, "flow2")
        for i in range(1, 6):
            self.assertIn(str(i), content(svg, f"flow2-after-step-f2s{i}"))

    def test_removed_parts_show_plain_in_before_and_marked_in_after(self):
        layout = diagram.layout(self.design)
        for render, prefix, ids in (
            (lambda state: diagram.svg_containers(layout, state), "c", ("box-notes", "edge-e13")),
            (lambda state: diagram.svg_flow(self.design["flows"][0], state, layout, "flow1"), "flow1", ("step-s8",)),
        ):
            for part in ids:
                before = content(render("before"), f"{prefix}-before-{part}")
                self.assertTrue(before, part)
                self.assertNotIn("REMOVED", before)
                self.assertIn("REMOVED", content(render("after"), f"{prefix}-after-{part}"))

    def test_new_parts_only_show_in_after(self):
        layout = diagram.layout(self.design)
        self.assertEqual(content(diagram.svg_containers(layout, "before"), "c-before-box-page"), [])
        self.assertIn("NEW", content(diagram.svg_containers(layout, "after"), "c-after-box-page"))

    def test_group_bands_exclude_non_members(self):
        root = ET.fromstring(diagram.svg_containers(diagram.layout(self.design), "after"))

        def bounds(part):
            rect = root.find(f".//*[@id='c-after-{part}']/svg:rect", NS)
            x, y, w, h = (float(rect.attrib[k]) for k in ("x", "y", "width", "height"))
            return x, y, x + w, y + h

        for group in self.design["containers"]["groups"]:
            left, top, right, bottom = bounds(f"group-{group['id']}")
            for node in self.design["containers"]["nodes"]:
                x1, y1, x2, y2 = bounds(f"box-{node['id']}")
                intersects = x1 < right and x2 > left and y1 < bottom and y2 > top
                self.assertEqual(intersects, node["id"] in group["members"])

    def test_return_edge_label_has_room_inside_viewbox(self):
        design = {
            "containers": {
                "nodes": [{"id": name, "kind": "service", "label": name} for name in ("a", "b")],
                "edges": [
                    {"id": "send", "from": "a", "to": "b"},
                    {"id": "reply", "from": "b", "to": "a", "label": "Returns the result", "in": ["before"]},
                ],
            }
        }
        root = ET.fromstring(diagram.svg_containers(diagram.layout(design), "after"))
        left = float(root.get("viewBox").split()[0])
        labels = root.findall(".//*[@id='c-after-edge-reply']/svg:text", NS)
        self.assertEqual([label.text for label in labels], ["Returns the result", "REMOVED"])
        for label in labels:
            self.assertGreater(float(label.get("x")) - left, diagram.width(label.text, diagram.LABEL))

    def test_edges_going_up_and_down_through_one_gap_take_separate_lanes(self):
        design = services(["a", "b", "c", "d", "e"], [("e", "c"), ("d", "b"), ("d", "a"), ("a", "c")])
        self.assertEqual(shared_lanes(diagram.layout(design)), [])

    def test_return_edges_from_one_box_take_separate_lanes_inside_the_viewbox(self):
        design = services(["a", "b", "c"], [("a", "b"), ("b", "c"), ("c", "a"), ("c", "b")])
        layout = diagram.layout(design)
        self.assertEqual(shared_lanes(layout), [])
        xs = [x for points in layout["routes"].values() for x, _ in points]
        self.assertGreaterEqual(min(xs), layout["left"])
        self.assertLessEqual(max(xs), layout["left"] + layout["width"])

    def test_example_design_has_no_shared_lanes(self):
        self.assertEqual(shared_lanes(diagram.layout(self.design)), [])

    def test_participant_uses_the_containers_box_style(self):
        flow = self.design["flows"][0]
        flow["participants"][0]["in"] = ["after"]
        positions = diagram.layout(self.design)
        before = diagram.svg_flow(flow, "before", positions, "flow1")
        after = diagram.svg_flow(flow, "after", positions, "flow1")
        self.assertEqual(content(before, "flow1-before-box-user"), [])
        self.assertEqual(
            content(after, "flow1-after-box-user"),
            content(diagram.svg_containers(positions, "after"), "c-after-box-user"),
        )

    def test_flow_boxes_keep_their_text_height_when_many_arrows_reach_the_container(self):
        design = {
            "containers": {
                "nodes": [{"id": name, "kind": "service", "label": name} for name in ("a", "b", "c", "d", "hub")],
                "edges": [
                    {"id": f"to-{name}", "from": name, "to": "hub", "label": "sends a fairly long message label"}
                    for name in ("a", "b", "c", "d")
                ],
            },
            "flows": [
                {
                    "id": "f",
                    "name": "Flow",
                    "participants": [{"id": "a", "box": "a"}, {"id": "hub", "box": "hub"}],
                    "steps": [{"id": "s1", "from": "a", "to": "hub", "label": "sends"}],
                }
            ],
        }
        layout = diagram.layout(design)

        def height(svg, ident):
            return float(ET.fromstring(svg).find(f".//*[@id='{ident}']/svg:rect", NS).get("height"))

        containers = diagram.svg_containers(layout, "after")
        self.assertGreater(height(containers, "c-after-box-hub"), height(containers, "c-after-box-a"))
        flow = diagram.svg_flow(design["flows"][0], "after", layout, "flow1")
        self.assertEqual(height(flow, "flow1-after-box-hub"), height(flow, "flow1-after-box-a"))

    def test_step_findings_can_target_one_of_two_flows_with_the_same_step_id(self):
        first = self.design["flows"][0]
        second = copy.deepcopy(first)
        self.design["flows"].append(second)
        self.design["findings"] = {
            "flow1:step:s6": [("S1", "Check the first flow", "security")],
        }
        positions = diagram.layout(self.design)
        for flow, view, expected in ((first, "flow1", ["security"]), (second, "flow3", [])):
            root = ET.fromstring(diagram.svg_flow(flow, "after", positions, view))
            self.assertEqual([mark.get("data-p") for mark in root.findall(".//svg:g[@class='mark']", NS)], expected)

    def test_check_names_unknown_finding_targets(self):
        targets = ("missing-box", "edge:missing-edge", "step:missing-step", "flow1:step:missing-step")
        self.design["findings"] = dict.fromkeys(targets, [])
        errors = diagram.validate(self.design)
        for target in targets:
            with self.subTest(target=target):
                self.assertIn(f"Finding target {target!r}: missing or ambiguous diagram part", errors)

    def test_check_names_string_participant(self):
        self.design["flows"][0]["participants"].append("missing-participant")
        errors = diagram.validate(self.design)
        self.assertTrue(
            any(e.startswith("flows[0].participants[") and "expected object, got string" in e for e in errors), errors
        )

    def test_findings_are_hidden_and_follow_parts_across_views(self):
        self.design["findings"] = {
            "page": [("S1", "Browser trust boundary", "security")],
            "edge:e3": [("O1", "Track failed posts", "observability")],
            "step:s6": [("O1", "Track failed posts", "observability")],
        }
        layout = diagram.layout(self.design)
        for svg in (
            diagram.svg_containers(layout, "after"),
            diagram.svg_flow(self.design["flows"][0], "after", layout, "flow1"),
        ):
            marks = ET.fromstring(svg).findall(".//svg:g[@class='mark']", NS)
            self.assertEqual([mark.get("data-p") for mark in marks], ["security", "observability"])
            self.assertTrue(all(mark.get("hidden") == "hidden" for mark in marks))
            self.assertIn(".mark[hidden] { display: none; }", svg)

    def test_a_full_width_character_is_about_one_em_wide(self):
        """Chinese, Japanese and Korean characters and emoji are as wide as the type is tall; a mark that joins the
        character before it adds no width."""
        for text, ems in (("支払い", 3), ("주문", 2), ("🚀", 1), ("e\u0301", 0.56), ("支払 ok", 2 + 3 * 0.56)):
            with self.subTest(text=text):
                self.assertAlmostEqual(diagram.width(text, 10), ems * 10)
        self.assertEqual(diagram.width("plain", 16, True), 5 * 16 * 0.6)

    def test_text_wraps_by_its_width_and_breaks_long_words_at_their_parts(self):
        lines = diagram.wrap("支払い方法が有効化されていません", 12.5, 100)
        self.assertEqual("".join(lines), "支払い方法が有効化されていません")
        self.assertTrue(all(diagram.width(line, 12.5) <= 100 for line in lines), lines)
        self.assertGreater(len(lines), 1)
        self.assertEqual(diagram.wrap("PAYMENT_METHOD_UNACTIVATED", 12.5, 120), ["PAYMENT_METHOD_", "UNACTIVATED"])
        self.assertEqual(diagram.wrap("on PaymentMethodFailed", 12.5, 100), ["on Payment", "MethodFailed"])
        self.assertEqual(diagram.wrap("a" * 20, 12.5, 100), ["a" * 14, "a" * 6])
        self.assertEqual(diagram.wrap("", 12.5, 100), [""])

    def marked(self, design, state):
        """The perspectives marked in the Containers drawing and in the first flow of one version."""
        layout = diagram.layout(design)
        drawings = (diagram.svg_containers(layout, state), diagram.svg_flow(design["flows"][0], state, layout, "flow1"))
        return [
            [mark.get("data-p") for mark in ET.fromstring(svg).findall(".//svg:g[@class='mark']", NS)]
            for svg in drawings
        ]

    def test_findings_are_marked_in_each_version_after_the_change_or_in_before_alone(self):
        findings = {
            "server": [("S1", "Trust boundary", "security")],
            "edge:e3": [("O1", "Track failed posts", "observability")],
            "step:s6": [("O1", "Track failed posts", "observability")],
        }
        both = [["security", "observability"], ["security", "observability"]]
        self.design["findings"] = findings
        self.assertEqual(self.marked(self.design, "after"), both)
        self.assertEqual(self.marked(self.design, "before"), [[], []])  # the page hides the findings there

        alternatives = copy.deepcopy(self.design)
        alternatives["alternatives"] = [
            {"id": ident, "name": ident, "summary": "s", "strengths": ["s"], "drawbacks": ["d"]}
            for ident in ("one", "two")
        ]
        for state in ("one", "two"):
            self.assertEqual(self.marked(alternatives, state), both, state)

        def unversioned(value):
            if isinstance(value, dict):
                return {k: unversioned(v) for k, v in value.items() if k != "in"}
            return [unversioned(v) for v in value] if isinstance(value, list) else value

        alone = unversioned(self.design)
        self.assertEqual(diagram.versions(alone), [("before", "Before")])
        self.assertEqual(self.marked(alone, "before"), both)

        logic = json.loads((FIXTURES / "architect-logic" / "design.json").read_text(encoding="utf-8"))
        logic["flows"] = [flow for flow in logic["flows"] if flow.get("kind") == "logic"]
        logic["findings"] = {
            "flow1:step:ok": [("S1", "tip", "security")],
            "flow1:step:e-yes": [("S2", "tip", "security")],
        }
        self.assertEqual(self.marked(logic, "before")[1], [])
        self.assertEqual(self.marked(unversioned(logic), "before")[1], ["security", "security"])

    def test_steps_are_numbered_without_the_ones_whose_box_a_version_does_not_draw(self):
        nodes = [{"id": i, "kind": "service", "label": i} for i in ("a", "b")]
        nodes.append({"id": "c", "kind": "cache", "label": "c", "in": ["after"]})
        flow = {
            "id": "f",
            "name": "Flow",
            "participants": [{"id": i, "box": i} for i in "abc"],
            "steps": [
                {"id": "s1", "from": "a", "to": "b", "label": "asks"},
                {"id": "s2", "from": "b", "to": "c", "label": "looks up"},
                {"id": "s3", "from": "b", "to": "a", "label": "answers"},
            ],
        }
        design = {"containers": {"nodes": nodes}, "flows": [flow]}
        for hide in ("box", "participant"):
            with self.subTest(hide=hide):
                nodes[2]["in"] = ["after"] if hide == "box" else ["before", "after"]
                flow["participants"][2]["in"] = ["after"] if hide == "participant" else ["before", "after"]
                layout = diagram.layout(design)
                numbers = {
                    state: [
                        next((text for text in content(svg, f"flow1-{state}-step-{i}") if text[0].isdigit()), "")
                        for i in ("s1", "s2", "s3")
                    ]
                    for state in ("before", "after")
                    for svg in [diagram.svg_flow(flow, state, layout, "flow1")]
                }
                # A step keeps its number in both versions, as when the step itself is new.
                self.assertEqual(numbers, {"before": ["1", "", "2"], "after": ["1", "1a", "2"]})


if __name__ == "__main__":
    unittest.main()
