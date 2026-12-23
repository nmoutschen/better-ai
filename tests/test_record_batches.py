"""`add` and `set` with many records on stdin, and `set` on a large board: it opens the record and what it points to."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import better  # noqa: E402
from better import call  # noqa: E402
from research_records import SKILL, example, made_board  # noqa: E402

from better_ai import records  # noqa: E402

STAMPED = ("type", "at", "by", "id")
OPENED: list[str] | None = None  # the paths opened while a test records them


def _audit(event, args):
    if event == "open" and OPENED is not None and isinstance(args[0], (str, os.PathLike)):
        OPENED.append(os.fspath(args[0]))


sys.addaudithook(_audit)


def opened(board: Path, function) -> list[str]:
    """The files of the board that `function` opened, relative to it, without the temporary files of a write."""
    global OPENED
    OPENED = []
    try:
        function()
        seen = {os.path.realpath(p) for p in OPENED if p.endswith((".json", ".jsonl"))}
    finally:
        OPENED = None
    base = os.path.realpath(board)
    return sorted(os.path.relpath(p, base) for p in seen if p.startswith(base + os.sep))


class Board(unittest.TestCase):
    """A board with one source, one open question and, on demand, claims."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(os.path.realpath(tmp.name))
        self.board = made_board(self.root)
        self.ok(self.add("source", self.source()))
        self.ok(self.add("question", self.question()))

    def source(self):
        record = example("sources/<id>.json", "source, a page with no identifier")
        return {k: v for k, v in record.items() if k not in STAMPED}

    def question(self, **over):
        record = example("questions/<id>.json", "in progress")
        dropped = (*STAMPED, "raised_in", "lens", "owner")
        return {k: v for k, v in record.items() if k not in dropped} | {"kind": "seed", "status": "open"} | over

    def claim(self, text="A step was added.", **over):
        fields = {"claim": text, "question": "Q-w1-1", "source": "S-w1-1", "quote": "a step", "status": "unchecked"}
        return fields | over

    def run_(self, verb, *args, stdin=""):
        return call(SKILL, verb, self.board, *args, stdin=stdin if isinstance(stdin, str) else json.dumps(stdin))

    def add(self, kind, stdin, by="w1"):
        return self.run_("add", kind, "--by", by, stdin=stdin)

    def ok(self, done):
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done

    def read(self, ident):
        folder = {"C": "claims", "Q": "questions", "S": "sources"}[ident[0]]
        return json.loads((self.board / folder / f"{ident}.json").read_text())


class OneRecordRead(Board):
    def setUp(self):
        super().setUp()
        text = json.dumps(self.read("S-w1-1"))
        question = json.dumps(self.read("Q-w1-1"))
        for n in range(2, 60):
            (self.board / "sources" / f"S-w1-{n}.json").write_text(text.replace('"S-w1-1"', f'"S-w1-{n}"'))
            (self.board / "questions" / f"Q-w1-{n}.json").write_text(question.replace('"Q-w1-1"', f'"Q-w1-{n}"'))
        self.ok(self.add("claim", [self.claim(f"claim {n}") for n in range(20)]))

    def test_set_opens_the_record_and_what_it_points_to_only(self):
        seen = opened(
            self.board,
            lambda: self.ok(self.run_("set", "C-w1-7", "--by", "v1", stdin={"status": "checking", "checker": "v1"})),
        )
        others = [p for p in seen if p != "brief.json"]
        self.assertEqual(others, ["claims/C-w1-7.json", "questions/Q-w1-1.json", "sources/S-w1-1.json"])
        self.assertEqual(self.read("C-w1-7")["checker"], "v1")

    def test_add_opens_what_the_record_points_to_only(self):
        seen = opened(self.board, lambda: self.ok(self.add("claim", self.claim())))
        others = [p for p in seen if p not in ("brief.json", "claims/C-w1-21.json")]
        self.assertEqual(others, ["questions/Q-w1-1.json", "sources/S-w1-1.json"])

    def test_set_on_a_jsonl_record_opens_no_folder_entry(self):
        waiting = {"raised_by": "coordinator", "about": {"type": "board"}, "asked": "Use it?", "status": "waiting"}
        waiting |= {"default": "Skip it", "deadline": None}
        self.ok(self.add("decision", waiting, by="coordinator"))
        change = {"asked": "Use the archive?"}
        seen = opened(self.board, lambda: self.ok(self.run_("set", "D1", "--by", "coordinator", stdin=change)))
        self.assertEqual([p for p in seen if "/" in p], [])

    def test_a_record_in_a_file_with_another_name_is_still_found(self):
        os.rename(self.board / "claims" / "C-w1-3.json", self.board / "claims" / "stray.json")
        done = self.run_("set", "C-w1-3", "--by", "w1", stdin={"claim": "x"})
        self.assertEqual(done.returncode, 1)
        self.assertIn("must equal the file name", done.stdout)

    def test_an_id_in_two_files_is_reported_by_check(self):
        (self.board / "claims" / "copy.json").write_text((self.board / "claims" / "C-w1-3.json").read_text())
        done = self.run_("check")
        self.assertEqual(done.returncode, 1)
        self.assertIn("claims/copy.json:1: id:", done.stdout)

    def test_an_id_that_is_no_file_name_is_an_unknown_id(self):
        for ident in ("../brief", "claims/C-w1-3", "x" * 400, "..", "C-w1-3\n"):
            done = self.run_("set", ident, "--by", "w1", stdin={"claim": "x"})
            self.assertEqual(done.returncode, 1, (ident, done))
            self.assertIn("no record with id", done.stderr)

    def test_a_pointer_to_a_missing_record_is_dangling(self):
        done = self.add("claim", self.claim(question="Q-w9-1"))
        self.assertEqual(done.returncode, 1)
        self.assertIn("dangling", done.stdout)


class AddMany(Board):
    def test_forty_claims_in_one_command_and_an_invalid_one_loses_no_other(self):
        claims = [self.claim(f"claim {n}") for n in range(40)]
        claims[17]["source"] = "S-none-1"
        for name, stdin in (
            ("array", json.dumps(claims)),
            ("lines", "".join(json.dumps(c) + "\n" for c in claims)),
        ):
            with self.subTest(name):
                before = len(list((self.board / "claims").iterdir()))
                done = self.add("claim", stdin)
                self.assertEqual(done.returncode, 1, done.stderr)
                lines = done.stdout.splitlines()
                self.assertEqual(len(lines), 40)
                self.assertEqual(len(list((self.board / "claims").iterdir())) - before, 39)
                self.assertIn("18: not written: source: dangling", lines[17])
                self.assertIn("1 of 40", done.stderr)
                for number, line in enumerate(lines, 1):
                    if number != 18:
                        place, ident = line.split(": ")
                        self.assertEqual((place, self.read(ident)["claim"]), (str(number), f"claim {number - 1}"))

    def test_a_batch_with_no_problem_exits_0(self):
        done = self.ok(self.add("claim", [self.claim("a"), self.claim("b")]))
        self.assertEqual((done.stdout, done.stderr), ("1: C-w1-1\n2: C-w1-2\n", ""))

    def test_a_line_that_is_not_an_object_loses_no_other(self):
        good = json.dumps(self.claim())
        done = self.add("claim", f"{good}\n{{broken\n\n[1]\n{good}\n")
        self.assertEqual(done.returncode, 1)
        lines = done.stdout.splitlines()
        self.assertEqual([lines[0], lines[3]], ["1: C-w1-1", "4: C-w1-2"])
        self.assertIn("2: not written: ", lines[1])
        self.assertIn("3: not written: ", lines[2])

    def test_a_refusal_of_one_record_loses_no_other(self):
        done = self.add("claim", [self.claim(), self.claim(status="verified"), self.claim(id="C-w1-9"), self.claim()])
        lines = done.stdout.splitlines()
        self.assertEqual([lines[0], lines[3]], ["1: C-w1-1", "4: C-w1-2"])
        self.assertIn("unchecked", lines[1])
        self.assertIn("'id'", lines[2])

    def test_a_broken_object_over_several_lines_is_one_bad_record(self):
        text = json.dumps(self.source() | {"ids": [{"type": "doi", "doi": "10.1/x"}]}, indent=2)
        done = self.add("source", text.replace('"title"', '"title', 1))
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn("stdin is not JSON", done.stderr)

    def test_a_broken_array_is_refused_whole(self):
        text = "[\n" + ",\n".join(json.dumps(self.claim(str(n))) for n in range(4)) + "\n]"
        wrapped = (f"```json\n{text}\n```", "\ufeff" + text, '{"records": ' + text)
        rows = [json.dumps(self.claim(str(n))) for n in range(3)]
        wrapped += (f'{{"records": [{rows[0]},\n{rows[1]}\n{rows[2]}\n]}}',)
        for broken in (text.replace("},\n", "}\n", 1), text.replace('"a step"', '"a "step"', 1), text[:-1], *wrapped):
            done = self.add("claim", broken)
            self.assertEqual((done.returncode, done.stdout), (1, ""))
            self.assertIn("stdin is not JSON", done.stderr)
        self.assertEqual(list((self.board / "claims").iterdir()), [])

    def test_a_reader_that_closes_early_stops_no_write(self):
        claims = "".join(json.dumps(self.claim(str(n))) + "\n" for n in range(10))
        env = {**os.environ, "BETTER_AI_SKILL": SKILL}
        argv = better.command("add", str(self.board), "claim", "--by", "w1")
        read, write = os.pipe()
        os.close(read)  # every print fails, as after `| head`
        try:
            done = subprocess.run(argv, input=claims, stdout=write, stderr=-1, text=True, env=env, timeout=60)
        finally:
            os.close(write)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(len(list((self.board / "claims").iterdir())), 10)

    def test_a_batch_that_is_stopped_has_named_what_it_wrote(self):
        source = self.root / "claims.json"
        source.write_text(json.dumps([self.claim(str(n)) for n in range(400)]))
        env = {**os.environ, "BETTER_AI_SKILL": SKILL}
        argv = better.command("add", str(self.board), "claim", "--by", "w1")
        with source.open() as stdin, subprocess.Popen(argv, stdin=stdin, stdout=-1, text=True, env=env) as process:
            first = process.stdout.readline()
            process.kill()
            printed = [first, *process.stdout.read().splitlines()]
        written = len(list((self.board / "claims").iterdir()))
        self.assertLess(written, 400)
        self.assertIn(written - len(printed), (0, 1))  # the one it was writing when it was stopped

    def busy(self, times):
        """Add three log lines while another writer changes the log just before each of the first `times` writes."""
        self.ok(self.run_("add", "stop", "--for", "w1", stdin={"text": "first"}))
        log, calls = self.board / "logs" / "w1.jsonl", []

        def other_writer(_unit, _relative):
            calls.append(1)
            if len(calls) <= times:
                os.utime(log, ns=(len(calls), len(calls)))

        with mock.patch.object(records, "_before_write", other_writer):
            done = self.run_("add", "stop", "--for", "w1", stdin=[{"text": t} for t in "abc"])
        return done, [json.loads(line)["text"] for line in log.read_text().splitlines()]

    def test_a_record_that_meets_another_writer_is_tried_again(self):
        done, texts = self.busy(1)
        self.ok(done)
        self.assertEqual(texts, ["first", "a", "b", "c"])

    def test_a_record_that_stays_busy_is_named_and_the_others_are_written(self):
        done, texts = self.busy(records.BATCH_TRIES)
        self.assertEqual(done.returncode, 1)
        self.assertIn("1: not written: busy", done.stdout)
        self.assertNotIn("run the command again", done.stdout)
        self.assertEqual(texts, ["first", "b", "c"])

    def test_an_empty_array_is_refused(self):
        self.assertEqual(self.add("claim", "[]").returncode, 1)

    def test_log_lines_and_types_without_an_id(self):
        lines = [{"query": q, "question": "Q-w1-1", "new_terms": []} for q in ("a", "b")]
        done = self.ok(self.run_("add", "search", "--for", "w1", stdin=lines))
        self.assertEqual(done.stdout, "1: logs/w1.jsonl\n2: logs/w1.jsonl\n")
        stored = [json.loads(line)["query"] for line in (self.board / "logs" / "w1.jsonl").read_text().splitlines()]
        self.assertEqual(stored, ["a", "b"])


class SetMany(Board):
    def setUp(self):
        super().setUp()
        self.ok(self.add("claim", [self.claim(f"claim {n}") for n in range(3)]))

    def test_each_record_names_its_id_and_a_bad_one_loses_no_other(self):
        changes = [{"id": "C-w1-1", "claim": "x"}, {"id": "C-w1-9", "claim": "y"}, {"claim": "z"}]
        changes += [{"id": "C-w1-2", "status": "nope"}, {"id": "C-w1-3", "claim": "w"}]
        done = self.run_("set", "--by", "w1", stdin="".join(json.dumps(c) + "\n" for c in changes))
        self.assertEqual(done.returncode, 1)
        lines = done.stdout.splitlines()
        self.assertEqual([lines[0], lines[4]], ["1: C-w1-1", "5: C-w1-3"])
        self.assertIn("no record with id 'C-w1-9'", lines[1])
        self.assertIn('"id"', lines[2])
        self.assertIn("status", lines[3])
        self.assertEqual([self.read(f"C-w1-{n}")["claim"] for n in (1, 2, 3)], ["x", "claim 1", "w"])

    def test_unset_applies_to_every_record(self):
        taken = [{"id": f"C-w1-{n}", "status": "checking", "checker": "v1"} for n in (1, 2)]
        self.ok(self.run_("set", "--by", "v1", stdin=taken))
        back = [{"id": f"C-w1-{n}", "status": "unchecked"} for n in (1, 2)]
        self.ok(self.run_("set", "--by", "coordinator", "--unset", "checker", stdin=back))
        self.assertNotIn("checker", self.read("C-w1-1") | self.read("C-w1-2"))

    def test_an_id_on_the_command_takes_one_object(self):
        done = self.run_("set", "C-w1-1", "--by", "w1", stdin=[{"claim": "x"}])
        self.assertEqual(done.returncode, 1)
        self.assertEqual(self.read("C-w1-1")["claim"], "claim 0")

    def test_no_id_anywhere_is_refused(self):
        for stdin in ({"claim": "x"}, ""):
            self.assertEqual(self.run_("set", "--by", "w1", stdin=stdin).returncode, 1)


if __name__ == "__main__":
    unittest.main()
