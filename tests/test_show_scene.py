"""Tests for show-better's scene model: shapes with bounding boxes, `to_svg`, text widths and the geometry checks.

`problems(scene)` is what the fuzz suite runs on every kind's scene. Each property has a scene that breaks it and a
scene that does not: text within 4 units of text, a line or path through a box or a text it does not start or end at,
a shape outside the frame (6-unit margin), a link running backward in the layout direction, a last straight run
before an arrowhead shorter than twice the arrowhead.
"""

import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from better_ai.show import scene as sc  # noqa: E402

SVG = "{http://www.w3.org/2000/svg}"
FRAME = sc.Box(0, 0, 400, 300)


def make(*shapes, direction=None):
    s = sc.Scene(FRAME, direction=direction)
    for shape in shapes:
        s.add(shape)
    return s


def text(x, y, s="Label", size=16, **kw):
    return sc.Text(x, y, s, size, **kw)


class TextWidths(unittest.TestCase):
    def test_width_scales_with_size_and_text(self):
        w16 = sc.text_width("Hello world", 16)
        self.assertAlmostEqual(sc.text_width("Hello world", 32), 2 * w16, places=6)
        self.assertGreater(w16, sc.text_width("Hello", 16))
        self.assertEqual(sc.text_width("", 16), 0)

    def test_widths_are_measured_not_a_flat_rate(self):
        self.assertGreater(sc.text_width("WWWW", 16), 1.5 * sc.text_width("iiii", 16))
        self.assertGreater(sc.text_width("Hello", 16, weight=700), sc.text_width("Hello", 16, weight=400))
        self.assertGreater(sc.text_width("Hello", 16, font="serif"), sc.text_width("Hello", 16, font="sans"))

    def test_reference_widths_match_the_browser(self):
        # Measured in headless Chromium at 100px: "Hello" in Space Grotesk 400 is 235.6 units wide, within a few percent.
        w = sc.text_width("Hello", 100)
        self.assertTrue(228 < w < 243, w)

    def test_unknown_character_uses_the_average_width(self):
        avg = sc.text_width("é", 16)
        self.assertGreater(avg, 4)
        self.assertLess(avg, 14)
        self.assertEqual(sc.text_width("é", 16), sc.text_width("ж", 16))
        self.assertEqual(sc.text_width("中", 16), 16)  # a full-width character

    def test_other_weights_use_the_nearest_measured_weight(self):
        self.assertEqual(sc.text_width("Hello", 16, weight=600), sc.text_width("Hello", 16, weight=700))
        self.assertEqual(sc.text_width("Hello", 16, weight=300), sc.text_width("Hello", 16, weight=400))


class Boxes(unittest.TestCase):
    def test_each_shape_has_a_box(self):
        s = make(
            sc.Rect(10, 20, 30, 40),
            sc.Circle(100, 100, 10),
            sc.Mark(200, 100, 12, "yes"),
            sc.Line(10, 10, 50, 90),
            sc.Path([(20, 30), (20, 80), (90, 80)]),
            text(50, 200, "Hi", 20),
        )
        boxes = {type(sh).__name__: b for sh, b in s.boxes()}
        self.assertEqual(boxes["Rect"], sc.Box(10, 20, 30, 40))
        self.assertEqual(boxes["Circle"], sc.Box(90, 90, 20, 20))
        self.assertEqual(boxes["Mark"], sc.Box(188, 88, 24, 24))
        self.assertEqual(boxes["Line"], sc.Box(10, 10, 40, 80))
        self.assertEqual(boxes["Path"], sc.Box(20, 30, 70, 50))

    def test_text_box_follows_anchor(self):
        w = sc.text_width("Hello", 20)
        (b1,) = [b for _, b in make(text(100, 50, "Hello", 20)).boxes()]
        (b2,) = [b for _, b in make(text(100, 50, "Hello", 20, anchor="middle")).boxes()]
        (b3,) = [b for _, b in make(text(100, 50, "Hello", 20, anchor="end")).boxes()]
        self.assertAlmostEqual(b1.x, 100)
        self.assertAlmostEqual(b2.x, 100 - w / 2)
        self.assertAlmostEqual(b3.x, 100 - w)
        self.assertAlmostEqual(b1.w, w)
        self.assertLess(b1.y, 50)  # the baseline is inside the box, with the ascent above it
        self.assertGreater(b1.y + b1.h, 50)

    def test_add_returns_the_shape(self):
        s = sc.Scene(FRAME)
        r = sc.Rect(10, 10, 20, 20)
        self.assertIs(s.add(r), r)


class Svg(unittest.TestCase):
    def render(self, scene, label="A drawing"):
        return ET.fromstring(sc.to_svg(scene, label))

    def test_root_carries_viewbox_role_and_label(self):
        root = self.render(make(sc.Rect(10, 10, 20, 20)), 'Bars "A" & <B>')
        self.assertEqual(root.tag, SVG + "svg")
        self.assertEqual(root.get("viewBox"), "0 0 400 300")
        self.assertEqual(root.get("role"), "img")
        self.assertEqual(root.get("aria-label"), 'Bars "A" & <B>')

    def test_frame_origin_goes_into_the_viewbox(self):
        s = sc.Scene(sc.Box(5, 7, 100, 50))
        self.assertEqual(self.render(s).get("viewBox"), "5 7 100 50")

    def test_palette_names_become_design_values(self):
        s = make(
            sc.Rect(10, 10, 20, 20, fill="background", stroke="border"),
            sc.Rect(40, 10, 20, 20, fill="surface", stroke="ink"),
            sc.Circle(100, 100, 10, fill="series-1"),
            sc.Circle(130, 100, 10, fill="highlight-text"),
            sc.Circle(160, 100, 10, fill="done"),
            text(10, 200, "t", 16, fill="muted"),
            text(30, 200, "t", 16, fill="heading"),
            sc.Line(10, 250, 90, 250, stroke="rule"),
            sc.Line(10, 260, 90, 260, stroke="highlight"),
        )
        svg = sc.to_svg(s, "x")
        for value in (
            "#FFFCF7",
            "#C4B69C",
            "#F2EDE5",
            "#33302B",
            "#5C4033",
            "#AA5141",
            "#66795A",
            "#78736B",
            "#1C1A17",
            "#DDD6CA",
            "#E8725C",
        ):
            self.assertIn(value, svg)
        self.assertNotRegex(svg, r'fill="(background|ink|series-1|border)"')

    def test_unknown_colour_is_refused(self):
        with self.assertRaises(ValueError):
            sc.Rect(0, 0, 10, 10, fill="grey")
        with self.assertRaises(ValueError):
            sc.Text(0, 0, "x", 16, fill="#333")
        with self.assertRaises(ValueError):
            sc.Line(0, 0, 10, 10, stroke="red")

    def test_text_is_escaped_and_styled(self):
        s = make(text(10, 40, "a < b & c", 18, weight=700, font="serif", anchor="middle", role="point"))
        root = self.render(s)
        (t,) = root.iter(SVG + "text")
        self.assertEqual(t.text, "a < b & c")
        self.assertEqual(t.get("font-size"), "18")
        self.assertEqual(t.get("font-weight"), "700")
        self.assertEqual(t.get("text-anchor"), "middle")
        self.assertIn("Libre Baskerville", t.get("font-family"))
        self.assertEqual(t.get("data-role"), "point")

    def test_sans_font_family(self):
        (t,) = self.render(make(text(10, 40))).iter(SVG + "text")
        self.assertIn("Space Grotesk", t.get("font-family"))

    def test_role_and_data_attributes_are_written(self):
        s = make(text(10, 40, "0.78", 16, role="value", attrs={"data-value": "0.78", "data-source": "s1"}))
        (t,) = self.render(s).iter(SVG + "text")
        self.assertEqual(t.get("data-role"), "value")
        self.assertEqual(t.get("data-value"), "0.78")
        self.assertEqual(t.get("data-source"), "s1")

    def test_rect_circle_line_path_attributes(self):
        s = make(
            sc.Rect(10, 20, 30, 40, fill=None, stroke="ink", width=2, dash="6 4"),
            sc.Circle(100, 100, 10, fill="series-1", stroke="border", width=1.5),
            sc.Line(10, 250, 90, 250, stroke="ink", width=2, dash="3 3"),
            sc.Path([(10, 200), (10, 220), (60, 220)], fill=None),
        )
        root = self.render(s)
        (rect,) = root.iter(SVG + "rect")
        self.assertEqual(rect.get("fill"), "none")
        self.assertEqual(rect.get("stroke-dasharray"), "6 4")
        self.assertEqual(rect.get("width"), "30")
        (circle,) = root.iter(SVG + "circle")
        self.assertEqual(circle.get("r"), "10")
        (line,) = root.iter(SVG + "line")
        self.assertEqual(line.get("stroke-dasharray"), "3 3")
        (path,) = root.iter(SVG + "path")
        self.assertEqual(path.get("d"), "M10 200 L10 220 L60 220")
        self.assertEqual(path.get("fill"), "none")

    def test_arrowhead_is_a_fixed_size_marker(self):
        s = make(sc.Line(10, 100, 100, 100, arrow=True), sc.Path([(10, 150), (100, 150), (100, 250)], arrow=True))
        root = self.render(s)
        markers = list(root.iter(SVG + "marker"))
        self.assertTrue(markers)
        for m in markers:
            self.assertEqual(m.get("markerWidth"), "12")
            self.assertEqual(m.get("markerHeight"), "12")
            self.assertEqual(m.get("markerUnits"), "userSpaceOnUse")
        ids = {m.get("id") for m in markers}
        for el in list(root.iter(SVG + "line")) + list(root.iter(SVG + "path")):
            ref = el.get("marker-end")
            if ref:
                self.assertIn(re.fullmatch(r"url\(#(.+)\)", ref).group(1), ids)
        self.assertEqual(len([e for e in root.iter() if e.get("marker-end")]), 2)

    def test_no_arrowhead_marker_without_arrows(self):
        self.assertEqual(list(self.render(make(sc.Line(10, 10, 90, 10))).iter(SVG + "marker")), [])

    def test_arrow_markers_follow_the_stroke_colour(self):
        s = make(sc.Line(10, 10, 90, 10, arrow=True), sc.Line(10, 50, 90, 50, arrow=True, stroke="border"))
        root = self.render(s)
        fills = {m.get("id"): next(iter(m)).get("fill") for m in root.iter(SVG + "marker")}
        self.assertEqual(sorted(fills.values()), ["#33302B", "#C4B69C"])

    def test_arrows_are_never_text_glyphs(self):
        s = make(sc.Line(10, 10, 90, 10, arrow=True))
        self.assertNotRegex(sc.to_svg(s, "x"), "[→←↑↓▶▷►]")

    def test_marks_are_drawn_as_paths(self):
        for mark, fill, glyph in (
            ("yes", "#66795A", "path"),
            ("partly", "#C4B69C", "path"),
            ("no", "#AA5141", "path"),
            ("unknown", "#FFFCF7", "text"),
        ):
            root = self.render(make(sc.Mark(100, 100, 15, mark)))
            (circle,) = root.iter(SVG + "circle")
            self.assertEqual(circle.get("fill"), fill, mark)
            self.assertEqual(circle.get("r"), "15")
            if glyph == "path":
                self.assertEqual(len(list(root.iter(SVG + "path"))), 1, mark)
                self.assertEqual(list(root.iter(SVG + "text")), [], mark)
            else:
                self.assertTrue(circle.get("stroke-dasharray"))
                self.assertEqual(circle.get("stroke"), "#78736B")
                (t,) = root.iter(SVG + "text")
                self.assertEqual(t.text, "?")

    def test_mark_glyph_colours(self):
        yes = self.render(make(sc.Mark(100, 100, 15, "yes")))
        self.assertEqual(next(yes.iter(SVG + "path")).get("stroke"), "#FFFCF7")
        no = self.render(make(sc.Mark(100, 100, 15, "no")))
        self.assertEqual(next(no.iter(SVG + "path")).get("stroke"), "#FFFCF7")
        partly = self.render(make(sc.Mark(100, 100, 15, "partly")))
        self.assertEqual(next(partly.iter(SVG + "path")).get("stroke"), "#1C1A17")

    def test_unknown_mark_kind_is_refused(self):
        with self.assertRaises(ValueError):
            sc.Mark(0, 0, 10, "maybe")

    def test_output_is_well_formed_with_every_shape(self):
        s = make(
            sc.Rect(10, 10, 50, 50),
            sc.Circle(100, 100, 10),
            sc.Mark(200, 100, 12, "unknown"),
            sc.Line(10, 150, 90, 150, arrow=True),
            sc.Path([(10, 200), (10, 250), (80, 250)], arrow=True, dash="4 3"),
            text(200, 250, "a & b", 16),
        )
        ET.fromstring(sc.to_svg(s, "all"))


class Problems(unittest.TestCase):
    def test_empty_and_clean_scene_has_none(self):
        self.assertEqual(sc.problems(make()), [])
        s = make(
            sc.Rect(20, 20, 160, 60),
            text(30, 50, "Inside the box", 16),
            text(30, 120, "Another line far below", 16),
            sc.Line(30, 150, 130, 150),
        )
        self.assertEqual(sc.problems(s), [])

    # text within 4 units of text

    def test_text_overlapping_text(self):
        s = make(text(20, 100, "Overlap"), text(25, 104, "Overlap"))
        (p,) = sc.problems(s)
        self.assertIn("text", p)
        self.assertIn("Overlap", p)

    def test_text_within_four_units(self):
        size = 16
        top = text(20, 100, "Top", size)
        # The second text starts 3 units below the box of the first.
        _, b = make(top).boxes()[0]
        near = text(20, b.y + b.h + 3 + 0.8 * size, "Next", size)
        self.assertEqual(len(sc.problems(make(top, near))), 1)
        far = text(20, b.y + b.h + 5 + 0.8 * size, "Next", size)
        self.assertEqual(sc.problems(make(top, far)), [])

    def test_text_side_by_side(self):
        w = sc.text_width("Left", 16)
        self.assertEqual(len(sc.problems(make(text(20, 100, "Left"), text(20 + w + 2, 100, "Right")))), 1)
        self.assertEqual(sc.problems(make(text(20, 100, "Left"), text(20 + w + 6, 100, "Right"))), [])

    # a line or path through a box or a text it does not start or end at

    def test_line_through_text(self):
        w = sc.text_width("Label", 16)
        s = make(text(100, 100, "Label"), sc.Line(100 - 30, 95, 100 + w + 30, 95))
        (p,) = sc.problems(s)
        self.assertIn("Label", p)

    def test_line_ending_at_text_is_fine(self):
        s = make(text(100, 100, "Label"), sc.Line(30, 95, 101, 95))
        self.assertEqual(sc.problems(s), [])

    def test_line_starting_at_text_is_fine(self):
        s = make(text(100, 100, "Label"), sc.Line(104, 95, 250, 95))
        self.assertEqual(sc.problems(s), [])

    def test_line_beside_text_is_fine(self):
        s = make(text(100, 100, "Label"), sc.Line(30, 130, 250, 130))
        self.assertEqual(sc.problems(s), [])

    def test_line_through_a_box(self):
        s = make(sc.Rect(100, 100, 80, 60), sc.Line(20, 130, 300, 130))
        (p,) = sc.problems(s)
        self.assertIn("box", p)

    def test_line_ending_on_a_box_is_fine(self):
        s = make(sc.Rect(100, 100, 80, 60), sc.Line(20, 130, 100, 130), sc.Line(180, 130, 300, 130))
        self.assertEqual(sc.problems(s), [])

    def test_line_leaving_a_box_from_inside_is_fine(self):
        s = make(sc.Rect(100, 100, 80, 60), sc.Line(140, 130, 300, 130))
        self.assertEqual(sc.problems(s), [])

    def test_line_inside_a_box_is_fine(self):
        s = make(sc.Rect(20, 20, 300, 200), sc.Line(40, 100, 280, 100))
        self.assertEqual(sc.problems(s), [])

    def test_path_through_a_box_between_its_ends(self):
        s = make(sc.Rect(100, 100, 80, 60), sc.Path([(20, 40), (140, 40), (140, 220), (300, 220)]))
        self.assertEqual(len(sc.problems(s)), 1)

    def test_path_between_two_boxes_is_fine(self):
        s = make(
            sc.Rect(20, 20, 80, 40),
            sc.Rect(20, 200, 80, 40),
            sc.Path([(60, 60), (60, 130), (200, 130), (200, 220), (100, 220)]),
        )
        self.assertEqual(sc.problems(s), [])

    def test_path_through_text(self):
        s = make(text(90, 100, "Label"), sc.Path([(20, 40), (110, 40), (110, 200), (200, 200)]))
        self.assertEqual(len(sc.problems(s)), 1)

    # shape outside the frame, 6-unit margin

    def test_shape_inside_the_margin(self):
        self.assertEqual(sc.problems(make(sc.Rect(6, 6, 388, 288))), [])

    def test_shape_closer_than_six_to_the_frame(self):
        for shape in (
            sc.Rect(5, 50, 20, 20),
            sc.Rect(50, 50, 346, 20),
            sc.Circle(50, 8, 4),
            sc.Line(50, 100, 50, 295),
            sc.Mark(395, 100, 12, "yes"),
        ):
            self.assertEqual(len(sc.problems(make(shape))), 1, shape)

    def test_text_outside_the_frame(self):
        w = sc.text_width("Wide label", 16)
        self.assertEqual(len(sc.problems(make(text(400 - w / 2, 100, "Wide label", anchor="start")))), 1)
        self.assertEqual(len(sc.problems(make(text(2, 100, "x")))), 1)
        self.assertEqual(sc.problems(make(text(20, 100, "Wide label"))), [])

    def test_frame_with_an_origin(self):
        s = sc.Scene(sc.Box(100, 100, 200, 100))
        s.add(sc.Rect(106, 106, 188, 88))
        self.assertEqual(sc.problems(s), [])
        s.add(sc.Rect(102, 150, 20, 20))
        self.assertEqual(len(sc.problems(s)), 1)

    # links running forward in the layout direction

    def test_backward_link_down(self):
        s = make(sc.Path([(100, 200), (100, 150), (200, 150), (200, 100)], arrow=True), direction="down")
        self.assertEqual(len(sc.problems(s)), 1)

    def test_forward_link_down(self):
        s = make(sc.Path([(100, 50), (100, 100), (200, 100), (200, 200)], arrow=True), direction="down")
        self.assertEqual(sc.problems(s), [])

    def test_backward_link_right(self):
        s = make(sc.Line(300, 100, 100, 100, arrow=True), direction="right")
        self.assertEqual(len(sc.problems(s)), 1)

    def test_forward_link_right(self):
        s = make(sc.Line(100, 100, 300, 100, arrow=True), direction="right")
        self.assertEqual(sc.problems(s), [])

    def test_a_route_that_steps_back_in_the_middle(self):
        s = make(sc.Path([(100, 50), (100, 120), (160, 120), (160, 90), (160, 200)], arrow=True), direction="down")
        self.assertEqual(len(sc.problems(s)), 1)

    def test_sideways_step_is_not_backward(self):
        s = make(sc.Path([(100, 50), (100, 100), (60, 100), (60, 200)], arrow=True), direction="down")
        self.assertEqual(sc.problems(s), [])

    def test_a_loop_is_allowed_to_run_back(self):
        s = make(sc.Path([(100, 200), (150, 200), (150, 50), (100, 50)], arrow=True, role="loop"), direction="down")
        self.assertEqual(sc.problems(s), [])

    def test_no_direction_no_check(self):
        s = make(sc.Line(300, 100, 100, 100, arrow=True))
        self.assertEqual(sc.problems(s), [])

    def test_lines_without_arrows_are_not_links(self):
        s = make(sc.Line(300, 100, 100, 100), direction="right")
        self.assertEqual(sc.problems(s), [])

    # last straight run before an arrowhead: at least twice 12 units

    def test_last_run_too_short(self):
        s = make(sc.Path([(100, 50), (100, 120), (200, 120), (200, 140)], arrow=True))
        (p,) = sc.problems(s)
        self.assertIn("arrowhead", p)

    def test_last_run_long_enough(self):
        s = make(sc.Path([(100, 50), (100, 120), (200, 120), (200, 144)], arrow=True))
        self.assertEqual(sc.problems(s), [])

    def test_last_run_merges_collinear_points(self):
        s = make(sc.Path([(100, 50), (100, 120), (200, 120), (200, 130), (200, 150)], arrow=True))
        self.assertEqual(sc.problems(s), [])

    def test_short_line_with_arrow(self):
        self.assertEqual(len(sc.problems(make(sc.Line(100, 100, 120, 100, arrow=True)))), 1)
        self.assertEqual(sc.problems(make(sc.Line(100, 100, 130, 100, arrow=True))), [])

    def test_runs_without_arrowheads_may_be_short(self):
        self.assertEqual(sc.problems(make(sc.Path([(100, 50), (100, 60), (110, 60)]))), [])

    def test_every_problem_is_a_string_naming_the_shape(self):
        s = make(text(20, 100, "Overlap"), text(25, 104, "Overlap"), sc.Line(20, 20, 30, 20, arrow=True))
        out = sc.problems(s)
        self.assertEqual(len(out), 2)
        self.assertTrue(all(isinstance(p, str) and p for p in out))


if __name__ == "__main__":
    unittest.main()


class DrawingLines(unittest.TestCase):
    """Lines that belong to a drawing are not crossings: gridlines and axes behind the data, and a series' own dots."""

    def test_gridline_behind_a_bar_is_not_a_crossing(self):
        s = make(sc.Rect(110, 66, 200, 48), sc.Line(240, 56, 240, 280, stroke="rule", role="grid"))
        self.assertEqual(sc.problems(s), [])

    def test_axis_line_behind_a_bar_is_not_a_crossing(self):
        s = make(sc.Rect(110, 66, 200, 48), sc.Line(150, 20, 150, 280, role="axis"))
        self.assertEqual(sc.problems(s), [])

    def test_an_untagged_line_through_a_bar_still_crosses(self):
        s = make(sc.Rect(110, 66, 200, 48), sc.Line(240, 20, 240, 280))
        self.assertTrue(any("crosses" in p for p in sc.problems(s)))

    def test_a_series_dot_at_its_own_point_is_not_a_crossing(self):
        pts = [(20, 200), (120, 150), (220, 160), (320, 100)]
        s = make(sc.Path(pts), *[sc.Circle(x, y, 5) for x, y in pts])
        self.assertEqual(sc.problems(s), [])

    def test_a_dot_off_the_path_is_still_crossed(self):
        s = make(sc.Path([(20, 150), (380, 150)]), sc.Circle(200, 152, 8))
        self.assertTrue(any("crosses" in p for p in sc.problems(s)))

    def test_a_line_that_misses_a_circle_but_cuts_its_square_is_clean(self):
        # passes about 25 units from the centre of an r=20 circle, through its bounding square's corner
        s = make(sc.Line(150, 120, 230, 200), sc.Circle(210, 150, 20))
        self.assertEqual(sc.problems(s), [])

    def test_an_arrowhead_counts_in_the_frame_margin(self):
        s = make(sc.Line(8, 50, 8, 200, arrow=True))
        self.assertTrue(any("frame" in p for p in sc.problems(s)))

    def test_markers_take_the_id_prefix(self):
        svg = sc.to_svg(make(sc.Line(20, 50, 20, 200, arrow=True)), "x", prefix="c7")
        self.assertIn('id="c7-sb-arrow-ink"', svg)
        self.assertIn("url(#c7-sb-arrow-ink)", svg)


# The brute-force geometry check as it was before the spatial index: the index must find exactly the same problems.
def slow_problems(scene):
    """The brute-force reference: the geometry problems of one scene, each a sentence; empty when the scene is clean.

    Checks: text within 4 units of other text; a line or path through a box or a text it does not start or end at;
    a shape closer than 6 units to the frame; a link (a line or path with an arrowhead) running against the scene's
    direction, unless its role is "loop"; a last straight run before an arrowhead under twice the arrowhead.
    """
    out = []
    boxes = scene.boxes()
    f = scene.frame
    inner = sc.Box(f.x + sc.FRAME_MARGIN, f.y + sc.FRAME_MARGIN, f.w - 2 * sc.FRAME_MARGIN, f.h - 2 * sc.FRAME_MARGIN)
    for shape, b in boxes:
        if isinstance(shape, (sc.Line, sc.Path)) and shape.arrow:
            # The arrowhead spreads half its size either side of the last point.
            ex, ey = sc._points(shape)[-1]
            h = sc.ARROW / 2
            x0, y0 = min(b.x, ex - h), min(b.y, ey - h)
            b = sc.Box(x0, y0, max(b.x + b.w, ex + h) - x0, max(b.y + b.h, ey + h) - y0)
        if b.x < inner.x or b.y < inner.y or b.x + b.w > inner.x + inner.w or b.y + b.h > inner.y + inner.h:
            out.append(f"{sc._describe(shape)} is closer than {sc.FRAME_MARGIN} units to the frame or outside it")

    texts = [(s, b) for s, b in boxes if isinstance(s, sc.Text)]
    for i, (s1, a) in enumerate(texts):
        for s2, b in texts[i + 1 :]:
            gap_x = max(a.x - (b.x + b.w), b.x - (a.x + a.w))
            gap_y = max(a.y - (b.y + b.h), b.y - (a.y + a.h))
            if max(gap_x, gap_y) < sc.TEXT_GAP:
                out.append(f"{sc._describe(s1)} is within {sc.TEXT_GAP} units of {sc._describe(s2)}")

    for shape, _ in boxes:
        if not isinstance(shape, (sc.Line, sc.Path)):
            continue
        pts = sc._points(shape)
        ends = (pts[0], pts[-1])
        for other, b in boxes:
            if shape.role in sc.BACKGROUND:
                break
            if other is shape or not isinstance(other, (sc.Text, sc.Rect, sc.Circle, sc.Mark)):
                continue
            if any(sc._inside(e, b, sc.TOUCH) for e in ends):
                continue
            if isinstance(other, (sc.Circle, sc.Mark)):
                # A series' own dot sits on one of its points; otherwise test the real circle, not its square.
                if any(sc._inside(p, b, sc.TOUCH) for p in pts):
                    continue
                if any(sc._distance(other.cx, other.cy, p, q) < other.r - sc.INSET for p, q in sc._segments(pts)):
                    out.append(f"{sc._describe(shape)} crosses {sc._describe(other)}")
                    break
                continue
            core = sc._shrunk(b)
            if core.w <= 0 or core.h <= 0:
                continue
            for p, q in sc._segments(pts):
                if not sc._clip(p, q, core):
                    continue
                if isinstance(other, sc.Rect) and sc._inside(p, b) and sc._inside(q, b):
                    continue  # inside a container
                out.append(f"{sc._describe(shape)} crosses {sc._describe(other)}")
                break

        if not shape.arrow:
            continue
        if scene.direction and shape.role != "loop":
            for (x1, y1), (x2, y2) in sc._segments(pts):
                dx, dy = {"down": (0, 1), "right": (1, 0), "up": (0, -1), "left": (-1, 0)}[scene.direction]
                if (x2 - x1) * dx + (y2 - y1) * dy < -0.5:
                    out.append(f"{sc._describe(shape)} runs backward, against the layout direction ({scene.direction})")
                    break
        run = sc._last_run(pts)
        if run < sc.MIN_LAST_RUN - 1e-6:
            out.append(
                f"{sc._describe(shape)} has a last straight run of {sc._n(run)} units before its arrowhead; "
                f"needs at least {sc.MIN_LAST_RUN}"
            )
    return out


def random_scene(rng, n):
    s = sc.Scene(sc.Box(0, 0, 900, 700), direction=rng.choice([None, "down", "right"]))
    for _ in range(n):
        k = rng.random()
        x, y = rng.uniform(-10, 890), rng.uniform(-10, 690)
        if k < 0.35:
            s.add(
                sc.Text(
                    x,
                    y,
                    "W" * rng.randint(1, 12),
                    rng.choice([12, 16, 20]),
                    anchor=rng.choice(["start", "middle", "end"]),
                )
            )
        elif k < 0.55:
            s.add(sc.Rect(x, y, rng.uniform(4, 120), rng.uniform(4, 80)))
        elif k < 0.65:
            s.add(sc.Circle(x, y, rng.uniform(3, 20)))
        elif k < 0.7:
            s.add(sc.Mark(x, y, rng.uniform(8, 16), rng.choice(["yes", "no", "partly", "unknown"])))
        elif k < 0.85:
            s.add(
                sc.Line(
                    x,
                    y,
                    x + rng.uniform(-200, 200),
                    y + rng.uniform(-200, 200),
                    arrow=rng.random() < 0.5,
                    role=rng.choice([None, None, "grid", "loop"]),
                )
            )
        else:
            pts = [(x, y)]
            for _ in range(rng.randint(1, 4)):
                px, py = pts[-1]
                pts.append(
                    (px + rng.uniform(-150, 150), py) if rng.random() < 0.5 else (px, py + rng.uniform(-150, 150))
                )
            s.add(sc.Path(pts, arrow=rng.random() < 0.5))
    return s


class Speed(unittest.TestCase):
    def test_the_index_finds_exactly_what_the_brute_force_finds(self):
        import random

        rng = random.Random(4711)
        for i in range(120):
            s = random_scene(rng, rng.randint(1, 80))
            self.assertEqual(sorted(sc.problems(s)), sorted(slow_problems(s)), f"scene {i}")

    def test_a_scene_of_6000_shapes_is_checked_in_under_a_second_of_cpu(self):
        """CPU time, so a loaded machine does not fail it: about 0.05 s with the grid, over 2 s without."""
        import time

        s = sc.Scene(sc.Box(0, 0, 3000, 4000))
        for r in range(100):
            for c in range(20):
                x, y = 20 + c * 140, 20 + r * 38
                s.add(sc.Rect(x, y, 120, 30, fill=None))
                s.add(sc.Text(x + 6, y + 20, "Weekly users", 14))
                s.add(sc.Mark(x + 104, y + 15, 8, "yes"))
            s.add(sc.Line(10, 20 + r * 38 + 34, 2900, 20 + r * 38 + 34, stroke="rule"))
            s.add(sc.Line(10, 20 + r * 38 + 2, 30, 20 + r * 38 + 2))
        for c in range(20):
            s.add(sc.Line(20 + c * 140 + 130, 10, 20 + c * 140 + 130, 3900, stroke="rule"))
        start = time.process_time()
        sc.problems(s)
        self.assertLess(time.process_time() - start, 1.0)
