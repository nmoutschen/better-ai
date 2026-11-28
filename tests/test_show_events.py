"""show-better's page events: what show-events.schema.json accepts and refuses (S30), and which of the canvas's events
`pending` lists (S14, S15): a box is a tracked item until the agent's reply marks it done; a move is not tracked.

Run with `python3 tests/run.py tests/test_show_events.py`.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from better_ai import page, resources, schema  # noqa: E402
from better_ai import show as package  # noqa: E402  (registers the page)

AT = "2026-11-28T10:00:00Z"
DOCS = schema.load_schemas(*resources.schema_sources("show"))
NAMES = ["conversation.schema.json", "show-events.schema.json"]


def problems(event):
    """The fields the shared conversation schema and show's own schema find wrong in EVENT."""
    found = [p.field for name in NAMES for p in schema.validate_instance(event, DOCS[name], DOCS)]
    return list(dict.fromkeys(found))


def user(kind, **fields):
    return {"type": kind, "at": AT, "by": "user", **fields}


MOVE = user("move", component="c1", x=250, y=184)
BOX = user("box", id="b-1", x=1400, y=1000, w=600, h=400, note="show cost against time here")
ON = {
    "component": "c1",
    "part": "drawing",
    "target": {"tag": "text", "text": "14", "value": "14"},
    "spot": {"fx": 0.5, "fy": 0.5},
}
COMMENT = user("comment", id="c1-x", n=1, text="show this by severity", on=ON)


class Events(unittest.TestCase):
    """S30: move and box with additionalProperties false, a comment's on, a note's on."""

    def test_a_move_holds_the_component_and_its_place_and_nothing_else(self):
        self.assertEqual(problems(MOVE), [])
        self.assertTrue(problems({k: v for k, v in MOVE.items() if k != "y"}))
        self.assertTrue(problems({**MOVE, "x": "250"}))
        self.assertTrue(problems({**MOVE, "w": 10}), "a move has no size")
        self.assertTrue(problems({**MOVE, "component": ""}))

    def test_a_box_holds_its_id_place_size_and_note_and_nothing_else(self):
        self.assertEqual(problems(BOX), [])
        for field in ("id", "x", "y", "w", "h", "note"):
            with self.subTest(field):
                self.assertTrue(problems({k: v for k, v in BOX.items() if k != field}), field)
        self.assertTrue(problems({**BOX, "note": ""}), "an empty note")
        self.assertTrue(problems({**BOX, "w": 0}), "no width")
        self.assertTrue(problems({**BOX, "colour": "red"}), "an extra field")

    def test_a_comment_is_on_a_component_part_target_and_spot(self):
        self.assertEqual(problems(COMMENT), [])
        for field in ON:
            with self.subTest(field):
                self.assertIn("on", " ".join(problems({**COMMENT, "on": {k: v for k, v in ON.items() if k != field}})))
        self.assertTrue(problems({**COMMENT, "on": {**ON, "slide": 1}}), "the slide's field is gone")
        self.assertTrue(
            problems({**COMMENT, "on": {"slide": 1, "part": "p", "headline": "H", "target": {}, "spot": {}}})
        )

    def test_a_note_is_on_a_component_or_on_none(self):
        # The shared conversation schema holds `on` to an object, so a note written with no component open has none.
        note = user("note", id="m-1", text="hi", to=None)
        self.assertEqual(problems({**note, "on": {"component": "c2"}}), [])
        self.assertEqual(problems(note), [])
        self.assertTrue(problems({**note, "on": {"slide": 1, "part": None}}))
        self.assertTrue(problems({**note, "on": {"component": "c2", "part": "x"}}))

    def test_the_page_sends_moves_and_boxes_and_tracks_boxes(self):
        spec = page.spec_of(package.SKILL)
        self.assertEqual(set(spec.sendable()), {"note", "comment", "delete", "accept", "reopen", "move", "box"})
        self.assertEqual(set(spec.tracked()), {"note", "comment", "box"})


class Pending(unittest.TestCase):
    """S14, S15: what `pending` lists."""

    def listed(self, log):
        spec = page.spec_of(package.SKILL)
        return [event.get("id") or event["type"] for event, _, _ in page.open_items(log, spec.tracked(), spec.agent)]

    def test_a_move_is_not_listed_and_needs_no_reply(self):
        self.assertEqual(self.listed([MOVE]), [])

    def test_a_box_is_listed_until_the_agent_replies_done_under_it(self):
        self.assertEqual(self.listed([BOX, MOVE]), ["b-1"])
        replied = [
            BOX,
            {"type": "reply", "at": AT, "by": "agent", "id": "r1", "to": "b-1", "text": "Filled: cost against time."},
            {"type": "status", "at": AT, "by": "agent", "to": "b-1", "status": "done", "read": 0},
        ]
        self.assertEqual(self.listed(replied), [])

    def test_a_deleted_box_is_not_listed(self):
        self.assertEqual(self.listed([BOX, user("delete", to="b-1")]), [])


if __name__ == "__main__":
    unittest.main()
