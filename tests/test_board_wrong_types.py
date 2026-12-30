"""The research board's wrong-type sweeps: every record and conversation event it reads, each field given each wrong value.
A module of their own, apart from test_board_formats, whose helpers they use, so that the two run side by side."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sweep  # noqa: E402
import wrong_types  # noqa: E402
from research_records import EXAMPLES  # noqa: E402
from test_board_formats import FILES, support, survives, unit, unit_folder, write_json, write_lines  # noqa: E402

from better_ai.research import board  # noqa: E402


class WrongTypes(unittest.TestCase):
    """For every field of every kind of record the board reads, each wrong type, one at a time, and the field
    deleted, and an extra field: `check` and `load` do not fail, the payload is JSON, and the page draws it."""

    WRONG = [[1], [[1]], {"k": 1}, 5, True, None, "x"]

    def records(self) -> dict:
        """One file for each example, as (records, written as one JSON record)."""
        files: dict = {}
        for file, items in EXAMPLES.items():
            for item in items:
                record = item["record"]
                where = FILES[file]
                if where == "brief.json":
                    files["brief.json"] = ([record], True)
                elif where == "decisions.jsonl":
                    files.setdefault("decisions.jsonl", ([], False))[0].append(record)
                elif where == "logs":
                    files.setdefault(f"logs/{record['by']}.jsonl", ([], False))[0].append(record)
                else:
                    files[f"{where}/{record['id']}.json"] = ([record], True)
        note = {"type": "note", "at": "2026-11-21T10:00:00Z", "by": "user", "id": "m-1", "text": "hi", "to": None}
        answer = {"type": "answer", "at": "2026-11-21T10:05:00Z", "by": "user", "id": "a-lq3z", "decision": "D1"}
        comment = {**note, "id": "c-1", "type": "comment", "on": {"kind": "question", "id": "Q-w2-4", "title": "t"}}
        files["conversation.jsonl"] = ([{**answer, "text": "go on", "default": False}, note, comment], False)
        return files

    def test_no_wrong_type_breaks_check_load_or_the_page(self):
        """Each file on a board of its own (the records its pointers need, and that file), so a scan reads few files."""
        files = self.records()
        boards: dict = {}  # file name -> its board folder, made when the file is first written

        def put_file(name, records):
            if name not in boards:
                root = tempfile.TemporaryDirectory()
                self.addCleanup(root.cleanup)
                boards[name] = unit_folder(root.name)
                support(boards[name])
            as_json = files[name][1]
            (write_json if as_json else write_lines)(boards[name], name, records[0] if as_json else records)
            self.current = boards[name]

        payloads, total = wrong_types.fuzz(
            self,
            {name: records for name, (records, _) in files.items()},
            put_file,
            lambda label: survives(self.current),
            wrong=self.WRONG,
        )
        pairs = [(relative, raw) for relative in files for raw in wrong_types.RAW_LINES]
        for relative, raw in sweep.cases(pairs, key=lambda pair: pair[1]):  # each raw line once, across the files
            records, as_json = files[relative]
            with self.subTest(f"{relative}: raw {raw[:10]}"):
                # a single-JSON file holds the raw text alone; a JSONL file, the raw line before its records
                body = raw + "\n" + ("" if as_json else "".join(json.dumps(r) + "\n" for r in records))
                (boards[relative] / relative).write_text(body)
                self.current = boards[relative]
                payloads.append({"label": f"{relative}: raw {raw[:10]}", "data": survives(boards[relative])})
        self.assertGreater(total + len(pairs), 1000)
        wrong_types.render("render-board-payloads.js", payloads, self)


class ConversationEvents(unittest.TestCase):
    """Every kind of event the board's conversation holds (the verifier of the strip fix found events of some kinds
    never tried), each field given each wrong value: `load` and `check` do not fail and the page's thread draws it."""

    AT = "2026-11-21T10:00:00Z"

    def events(self) -> list:
        at = self.AT
        return [
            {"type": "note", "at": at, "by": "user", "id": "m-1", "text": "hi", "to": None},
            {"type": "comment", "at": at, "by": "user", "id": "c-1", "text": "t", "on": {"kind": "question", "id": "Q-w2-4", "title": "t"}},
            {"type": "reply", "at": at, "by": "coordinator", "id": "r-1", "text": "ok", "to": "m-1"},
            {"type": "status", "at": at, "by": "coordinator", "to": "m-1", "status": "done"},
            {"type": "status", "at": at, "by": "coordinator", "to": "c-1", "status": "asked"},
            {"type": "accepted", "at": at, "by": "coordinator", "to": "c-1", "text": "fine"},
            {"type": "closed", "at": at, "by": "w2", "id": "x-1", "question": "Q-w2-4", "status": "answered"},
            {"type": "answer", "at": at, "by": "user", "id": "a-lq3z", "decision": "D1", "text": "go on", "default": False},
        ]  # fmt: skip

    def test_the_events_are_valid_as_written(self):
        with tempfile.TemporaryDirectory() as d:
            folder = unit_folder(d)
            support(folder)
            write_lines(folder, "conversation.jsonl", self.events())
            board.SCANS.clear()
            data = board.load(unit(folder))
        self.assertEqual([e["line"] for e in data["errors"] if e["file"] == "conversation.jsonl"], [])
        self.assertEqual([e["type"] for e in data["conversation"]], [e["type"] for e in self.events()])

    def test_no_wrong_type_in_any_event_breaks_load_check_or_the_thread(self):
        with tempfile.TemporaryDirectory() as d:
            folder = unit_folder(d)
            support(folder)

            payloads, total = wrong_types.fuzz(
                self,
                {"conversation.jsonl": self.events()},
                lambda n, r: write_lines(folder, n, r),
                lambda label: survives(folder),
            )
        self.assertGreater(total, 500)
        wrong_types.render("render-board-thread.js", payloads, self)


if __name__ == "__main__":
    unittest.main()
