"""The banner every skill page shares (src/better_ai/page/banner.py): the skill's mark and name, the title and sub-title
each skill's `heading` gives, the figures and buttons, and the tab icon."""

import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

from better_ai import architect, code, design, discover, page, research, show  # noqa: E402
from better_ai.page import banner  # noqa: E402
from better_ai.show import deck  # noqa: E402

assert architect and code and design and discover and research and show  # each registers its page

SKILLS = ("architect-better", "code-better", "design-better", "discover-better", "research-better", "show-better")

# The marks the user chose (Key Frets on a 7 x 7 grid), as they agreed them.
AGREED = {
    "architect-better": ["xxxxxxx", "x     x", "x xxx x", "x x x x", "x x x x", "x x x x", "x x x x"],
    "code-better": ["xxxxxxx", "      x", "xxxxxxx", "x", "xxxxxxx", "    x x", "    xxx"],
    "design-better": ["xxx", "x x x x", "xxx xxx", "x x x x", "x x xxx", "x x x x", "    xxx"],
    "discover-better": ["xxx xxx", "x x x x", "xxx xxx", "x x x x", "  xxx", "  x x", "  xxx"],
    "research-better": ["  xxx", "  x x", "xxxxxxx", "x x x x", "xxxxxxx", "x x x", "xxxxx"],
    "show-better": ["xxxxx", "x x x", "xxxxxxx", "  x x x", "  xxxxx", "    x x", "    xxx"],
}


def cells(svg: str) -> set:
    """The filled cells an SVG mark draws, from its rectangles."""
    found = set()
    for x, y, w in re.findall(r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="1"/>', svg):
        found |= {(int(x) + i, int(y)) for i in range(int(w))}
    return found


def grid_cells(rows) -> set:
    return {(x, y) for y, row in enumerate(rows) for x, c in enumerate(row) if c == "x"}


class Marks(unittest.TestCase):
    def test_each_skill_has_the_mark_the_user_agreed(self):
        self.assertEqual(sorted(banner.MARKS), sorted(SKILLS))
        for skill in SKILLS:
            with self.subTest(skill):
                self.assertEqual(cells(banner.mark(skill)), grid_cells(AGREED[skill]))
                self.assertTrue(all(len(row) == 7 for row in banner.MARKS[skill]))
                self.assertEqual(len(banner.MARKS[skill]), 7)

    def test_every_stroke_is_one_cell_wide(self):
        for skill, rows in banner.MARKS.items():
            filled = grid_cells(rows)
            blocks = [(x, y) for x, y in filled if {(x + 1, y), (x, y + 1), (x + 1, y + 1)} <= filled]
            self.assertEqual(blocks, [], skill)

    def test_the_tab_icon_is_the_mark_in_cream_on_umber(self):
        for skill in SKILLS:
            link = banner.icon_link(skill)
            self.assertTrue(link.startswith('<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,'), skill)
            svg = re.search(r'href="data:image/svg\+xml,([^"]*)"', link).group(1)
            from urllib.parse import unquote

            svg = unquote(svg)
            self.assertIn('fill="#5C4033"', svg)
            self.assertIn('<g fill="#FFFCF7">', svg)
            self.assertEqual(cells(svg), grid_cells(AGREED[skill]), skill)


class Shell(unittest.TestCase):
    def test_every_page_shows_its_mark_its_name_a_title_and_a_subtitle(self):
        for skill in SKILLS:
            with self.subTest(skill):
                spec = page.PAGES[skill]
                text = page.shell(spec)
                header = re.search(r'<header class="bar">.*?</header>', text, re.S).group(0)
                self.assertEqual(cells(header), grid_cells(AGREED[skill]))
                self.assertIn(f'<p class="skill">{skill}</p>', header)
                self.assertIn('<h1 id="title" dir="auto"', header)
                self.assertIn('<p class="subtitle" id="subtitle" dir="auto"', header)
                self.assertIn('<div class="stats" id="status">', header)
                self.assertIn(banner.icon_link(skill), text)
                self.assertEqual(text.count('<header class="bar">'), 1)
                self.assertNotIn("bar--stats", text)

    def test_a_page_must_name_its_skill_and_give_its_heading(self):
        spec = page.PAGES["code-better"]
        import dataclasses

        with self.assertRaises(ValueError):
            page.register(code.SKILL, dataclasses.replace(spec, heading=None))
        with self.assertRaises(ValueError):
            page.register(code.SKILL, dataclasses.replace(spec, skill="research-better"))
        page.register(code.SKILL, spec)

    def test_the_title_and_subtitle_are_escaped_and_carry_their_whole_text(self):
        header = banner.html("show-better", "A <b> & c", 'Why "now"?')
        self.assertIn('<h1 id="title" dir="auto" title="A &lt;b&gt; &amp; c">A &lt;b&gt; &amp; c</h1>', header)
        self.assertIn('title="Why &quot;now&quot;?">Why &quot;now&quot;?</p>', header)


class Headings(unittest.TestCase):
    def heading(self, skill, data):
        return page.page_data(data, page.PAGES[skill])["heading"]

    def test_architect_gives_the_design_title_without_a_prefix_and_its_summary(self):
        self.assertEqual(
            self.heading("architect-better", {"title": "Live dashboard", "summary": "Show each task's state."}),
            {"title": "Live dashboard", "subtitle": "Show each task's state."},
        )

    def test_code_gives_the_goal_first_line_and_the_rest_else_what_it_builds_against(self):
        data = {"name": "Uploads fail loudly", "goal": "Uploads fail loudly\nThe user sees why.", "design": {}}
        self.assertEqual(
            self.heading("code-better", data), {"title": "Uploads fail loudly", "subtitle": "The user sees why."}
        )
        for against, subtitle in (
            ({"type": "request", "text": "Make failed uploads say why"}, "Make failed uploads say why"),
            ({"type": "file", "path": "docs/uploads.md"}, "docs/uploads.md"),
            ({"type": "architect", "folder": ".architect/uploads"}, ".architect/uploads"),
        ):
            data = {"name": "Uploads fail loudly", "goal": "Uploads fail loudly", "design": against}
            self.assertEqual(self.heading("code-better", data)["subtitle"], subtitle)

    def test_a_board_whose_own_field_is_empty_still_gets_a_subtitle(self):
        design = self.heading("design-better", {"title": "Pay screen", "question": ""})
        self.assertEqual(design, {"title": "Pay screen", "subtitle": "Compare the versions side by side"})
        architect = self.heading(
            "architect-better", {"title": "Live dashboard", "summary": "", "request": "Show the tasks live"}
        )
        self.assertEqual(architect, {"title": "Live dashboard", "subtitle": "Show the tasks live"})

    def test_design_gives_the_title_and_the_question(self):
        self.assertEqual(
            self.heading("design-better", {"title": "Pay screen", "question": "Which one?"}),
            {"title": "Pay screen", "subtitle": "Which one?"},
        )

    def test_discover_splits_the_idea_else_gives_the_appetite(self):
        head = {"idea": "A page that shows where an idea stands. Teams lose track.", "appetite": "two weeks"}
        self.assertEqual(
            self.heading("discover-better", {"head": head}),
            {"title": "A page that shows where an idea stands", "subtitle": "Teams lose track."},
        )
        head = {"idea": "A page that shows where an idea stands.", "appetite": "two weeks"}
        self.assertEqual(
            self.heading("discover-better", {"head": head}),
            {"title": "A page that shows where an idea stands", "subtitle": "two weeks"},
        )

    def test_research_gives_the_board_title_else_its_topic_and_the_goal(self):
        brief = {"title": "Why checkout dropped", "topic": "checkout", "goal": "decide whether to roll back"}
        self.assertEqual(
            self.heading("research-better", {"brief": brief}),
            {"title": "Why checkout dropped", "subtitle": "decide whether to roll back"},
        )
        self.assertEqual(self.heading("research-better", {"brief": {**brief, "title": ""}})["title"], "checkout")

    def test_show_gives_the_title_and_the_subtitle(self):
        self.assertEqual(
            self.heading("show-better", {"title": "The answer.", "subtitle": "Why?"}),
            {"title": "The answer.", "subtitle": "Why?"},
        )

    def test_a_rendered_page_carries_its_heading(self):
        spec = page.PAGES["design-better"]
        text = page.static_page(spec, {"title": "Pay screen", "question": "Which one?", "sizes": [], "versions": []})
        data = json.loads(re.search(r'<script type="application/json" id="page-data">(.*?)</script>', text).group(1))
        self.assertEqual(data["heading"], {"title": "Pay screen", "subtitle": "Which one?"})


class ShowSubtitle(unittest.TestCase):
    SPEC = {
        "type": "slides",
        "title": "The answer is yes.",
        "subtitle": "Why conversion dropped",
        "panels": [
            {"headline": "The slide states one clear point.", "source": "test", "kind": "text", "body": ["One."]}
        ],
    }

    def test_the_rendered_deck_has_the_shared_banner_and_the_subtitle_under_the_title(self):
        text = deck.render(self.SPEC)
        self.assertIn(banner.html("show-better", "The answer is yes.", "Why conversion dropped"), text)
        self.assertIn(banner.icon_link("show-better"), text)
        self.assertIn(
            '<h2 class="title">The answer is yes.</h2><p class="subtitle">Why conversion dropped</p>',
            deck.slides_html(self.SPEC),
        )
        self.assertNotIn('class="kicker"', deck.slides_html(self.SPEC))

    def test_an_old_spec_shows_its_question_as_the_subtitle(self):
        old = {k: v for k, v in self.SPEC.items() if k != "subtitle"} | {"question": "Why?"}
        self.assertEqual(deck.subtitle_of(old), "Why?")
        self.assertIn('<p class="subtitle">Why?</p>', deck.slides_html(old))

    def test_a_new_spec_needs_a_subtitle(self):
        spec = {**self.SPEC, "at": "2026-11-28T12:00:00Z", "by": "agent"}
        self.assertNotIn("subtitle", [field for field, _ in deck.spec_problems(spec)])
        without = {k: v for k, v in spec.items() if k != "subtitle"}
        self.assertIn("subtitle", [field for field, _ in deck.spec_problems(without)])


if __name__ == "__main__":
    unittest.main()
