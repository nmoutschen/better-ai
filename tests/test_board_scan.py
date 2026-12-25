"""The live board's scan: it reads only what changed, and shows what a scan of the whole board shows."""

import json
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sweep  # noqa: E402
import test_board_formats as B  # noqa: E402

from better_ai import schema  # noqa: E402
from better_ai.research import board  # noqa: E402

SEEDS, STEPS = 100, 25


class Writer:
    """Random writes to a small board, some of which no agent should make: broken files, wrong names, deleted records.
    Each write replaces the file, as the commands do, and gets a time of its own."""

    def __init__(self, folder: Path, seed: int):
        self.folder, self.random, self.clock = folder, random.Random(seed), 1_800_000_000

    def write(self, name: str, text: str) -> str:
        path = self.folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.clock += 1
        os.utime(path, (self.clock, self.clock))
        return name

    def one(self, prefix: str) -> str:
        return f"{prefix}-w1-{self.random.randint(1, 4)}"

    def record(self) -> dict:
        kind = self.random.choice(("question", "question", "claim", "claim", "source"))
        if kind == "claim":
            return B.claim(self.one("C"), question=self.one("Q"), source=self.one("S"))
        if kind == "source":
            return B.source(self.one("S"), repeats=self.random.choice((None, self.one("S"))))
        if self.random.random() < 0.6:
            return B.seeded(self.one("Q"), status="merged", merged_into=self.one("Q"))
        return B.seeded(self.one("Q"))

    def entry(self) -> str:
        record = self.record()
        return self.write(f"{B.FOLDER_OF[record['type']]}/{record['id']}.json", json.dumps(record))

    def misplaced(self) -> str:
        record = self.record()
        folder = self.random.choice(board.FOLDERS)
        return self.write(f"{folder}/{self.one('Q')}.json", json.dumps(record))

    def broken(self) -> str:
        return self.write(f"{self.random.choice(board.FOLDERS)}/{self.one('Q')}.json", "{not json")

    def delete(self) -> str:
        files = sorted(p for f in board.FOLDERS for p in (self.folder / f).glob("*.json"))
        if not files:
            return "nothing to delete"
        gone = self.random.choice(files)
        gone.unlink()
        return f"delete {gone.name}"

    def answer(self) -> str:
        event = {"type": "answer", "at": "2026-11-21T10:05:00Z", "by": "user", "id": "a-lq3z", "text": "go on"}
        event |= {"decision": self.random.choice(("D1", "D2")), "default": False}
        return self.write("conversation.jsonl", json.dumps(event) + "\n")

    def decision(self) -> str:
        return self.write("decisions.jsonl", json.dumps(B.example("decisions.jsonl", "answered on the page")) + "\n")

    def log(self) -> str:
        line = {**B.example("logs/<agent>.jsonl", "search"), "question": self.one("Q")}
        return self.write("logs/w1.jsonl", json.dumps(line) + "\n")

    def step(self) -> str:
        actions = (self.entry, self.misplaced, self.broken, self.delete, self.answer, self.decision, self.log)
        return self.random.choices(actions, (12, 1, 1, 2, 2, 1, 2))[0]()


class Kept(unittest.TestCase):
    def test_after_any_writes_it_equals_a_scan_of_the_whole_board(self):
        for seed in sweep.cases(range(SEEDS)):
            # No pause before a broken file is read again: nobody is writing it.
            with mock.patch.object(schema, "PAUSE", 0), tempfile.TemporaryDirectory() as d:
                folder = B.unit_folder(d)
                unit, writer, done = B.unit(folder), Writer(folder, seed), []
                for _ in range(STEPS):
                    done.append(writer.step())
                    if writer.random.random() < 0.3:  # two writes between two scans
                        done.append(writer.step())
                    self.assertEqual(board.scan_cached(unit), board.scan(unit).data, f"seed {seed}: {done}")

    def test_a_changed_claim_is_read_and_the_other_records_are_not(self):
        with tempfile.TemporaryDirectory() as d:
            folder = B.unit_folder(d)
            for n in range(1, 101):
                B.write_entry(folder, B.seeded(f"Q-w1-{n}"))
                B.write_entry(folder, B.source(f"S-w1-{n}"))
                B.write_entry(folder, B.claim(f"C-w1-{n}", question=f"Q-w1-{n}", source=f"S-w1-{n}"))
            unit = B.unit(folder)
            self.assertEqual(board.scan_cached(unit)["errors"], [])
            read, real = [], schema.read_text
            with mock.patch.object(schema, "read_text", lambda path: read.append(Path(path).name) or real(path)):
                B.write_entry(folder, B.claim("C-w1-7", question="Q-w1-7", source="S-w1-7", claim="A new wording."))
                claims = {c["id"]: c["claim"] for c in board.scan_cached(unit)["claims"]}
                self.assertEqual(claims["C-w1-7"], "A new wording.")
                self.assertLessEqual(set(read), {"C-w1-7.json", "Q-w1-7.json", "S-w1-7.json"})
                read.clear()
                B.write_entry(folder, B.claim("C-w1-101", question="Q-w1-8", source="S-w1-8"))
                self.assertEqual(len(board.scan_cached(unit)["claims"]), 101)
                self.assertLessEqual(set(read), {"C-w1-101.json", "Q-w1-8.json", "S-w1-8.json"})
                read.clear()
                board.old_count(unit)  # what the page asks every five seconds
                self.assertFalse(board.board_stopped(unit))  # and the server every second
                self.assertEqual(read, ["brief.json"])

    def test_an_answered_decision_is_checked_again_when_the_conversation_changes(self):
        with tempfile.TemporaryDirectory() as d:
            folder = B.unit_folder(d)
            B.support(folder)
            unit, decision = B.unit(folder), B.example("decisions.jsonl", "answered on the page")
            B.write_lines(folder, "decisions.jsonl", [decision])
            self.assertEqual(board.scan_cached(unit)["errors"], [])
            answer = json.loads((folder / "conversation.jsonl").read_text())
            B.write_lines(folder, "conversation.jsonl", [{**answer, "decision": "D27"}])
            self.assertEqual([e["file"] for e in board.scan_cached(unit)["errors"]], ["decisions.jsonl"])

    def test_the_page_takes_its_count_of_old_records_from_the_scan(self):
        self.assertIs(board.SPEC.old_count, board.old_count)


if __name__ == "__main__":
    unittest.main()
