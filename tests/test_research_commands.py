"""research-better's own commands, `take` and `list`, and the owner a `set` may not replace."""

import json
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import better  # noqa: E402
from test_record_batches import SKILL, Board  # noqa: E402

from better_ai import records  # noqa: E402

TAKEN = 6


class Take(Board):
    def take(self, ident, by):
        return self.run_("take", ident, "--by", by)

    def test_a_question_gets_its_owner_and_status(self):
        self.assertEqual(self.ok(self.take("Q-w1-1", "w2")).stdout, "Q-w1-1\n")
        question = self.read("Q-w1-1")
        self.assertEqual((question["owner"], question["status"], question["by"]), ("w2", "in progress", "w1"))

    def test_a_claim_gets_its_checker_and_status(self):
        self.ok(self.add("claim", self.claim()))
        self.ok(self.take("C-w1-1", "v1"))
        claim = self.read("C-w1-1")
        self.assertEqual((claim["checker"], claim["status"]), ("v1", "checking"))

    def test_a_record_another_agent_took_is_not_free(self):
        self.ok(self.take("Q-w1-1", "w2"))
        done = self.take("Q-w1-1", "w3")
        self.assertEqual(done.returncode, TAKEN, done)
        self.assertIn("w2", done.stderr)
        self.assertEqual(self.read("Q-w1-1")["owner"], "w2")

    def test_taking_it_again_is_done(self):
        self.ok(self.take("Q-w1-1", "w2"))
        self.assertEqual(self.ok(self.take("Q-w1-1", "w2")).stdout, "Q-w1-1\n")

    def test_a_question_that_is_not_open_is_not_free(self):
        self.ok(self.add("question", self.question(status="proposed")))
        self.assertEqual(self.take("Q-w1-2", "w2").returncode, TAKEN)
        self.assertEqual(self.read("Q-w1-2")["status"], "proposed")

    def test_an_agent_cannot_take_the_claim_it_added(self):
        self.ok(self.add("claim", self.claim()))
        self.assertEqual(self.take("C-w1-1", "w1").returncode, 1)
        self.assertEqual(self.read("C-w1-1")["status"], "unchecked")

    def test_other_records_are_not_taken(self):
        for ident in ("S-w1-1", "brief", "Q-w1-9"):
            self.assertEqual(self.take(ident, "w2").returncode, 1, ident)

    def test_one_that_lost_the_race_between_the_read_and_the_write_is_told_so(self):
        original = records._before_write
        raced = []

        def other_first(unit, relative):
            if not raced:
                raced.append(relative)
                path = self.board / relative
                path.write_text(json.dumps(json.loads(path.read_text()) | {"owner": "w2", "status": "in progress"}))
            original(unit, relative)

        with mock.patch.object(records, "_before_write", other_first):
            done = self.take("Q-w1-1", "w3")
        self.assertEqual(done.returncode, TAKEN, done)
        self.assertEqual(self.read("Q-w1-1")["owner"], "w2")

    def test_of_agents_that_take_it_at_once_one_succeeds(self):
        names = [f"w{n}" for n in range(2, 10)]
        with ThreadPoolExecutor(len(names)) as pool:
            codes = list(
                pool.map(lambda by: better.run(SKILL, "take", str(self.board), "Q-w1-1", "--by", by).returncode, names)
            )
        self.assertEqual(sorted(codes), [0] + [TAKEN] * (len(names) - 1))
        self.assertEqual(self.read("Q-w1-1")["owner"], names[codes.index(0)])


class ListByQuestion(Board):
    def test_it_keeps_every_record_that_names_the_question(self):
        self.ok(self.add("claim", self.claim()))
        named = [
            self.question(kind="gap", raised_in="Q-w1-1"),
            self.question(status="merged", merged_into="Q-w1-1"),
            self.question(origin={"type": "question", "question": "Q-w1-1"}),
        ]
        for record in named:
            self.ok(self.add("question", record))
        self.ok(self.add("question", self.question()))  # names no question
        done = self.ok(self.run_("list", "--question", "Q-w1-1"))
        self.assertEqual(done.stdout.split(), ["C-w1-1", "Q-w1-2", "Q-w1-3", "Q-w1-4"])
        log = {"type": "empty_lenses", "after": "Q-w1-1", "empty_lenses": ["people"]}
        self.ok(self.run_("add", "log", "--for", "w1", stdin=json.dumps(log)))
        done = self.ok(self.run_("list", "empty_lenses", "--question", "Q-w1-1"))
        self.assertEqual(done.stdout, "logs/w1.jsonl:1\n")


class Owner(Board):
    def setUp(self):
        super().setUp()
        self.ok(self.run_("take", "Q-w1-1", "--by", "w2"))

    def set_(self, stdin, *args):
        return self.run_("set", "Q-w1-1", *args, stdin=stdin)

    def test_another_agent_cannot_replace_or_remove_it(self):
        for args, stdin in (
            (("--by", "w3"), {"owner": "w3"}),
            ((), {"owner": "w3"}),
            (("--by", "w3", "--unset", "owner"), {"status": "open"}),
            (("--by", "w3"), {"status": "open", "owner": None}),
        ):
            done = self.set_(stdin, *args)
            self.assertEqual(done.returncode, 1, done)
            self.assertIn("w2", done.stderr)
            self.assertEqual(self.read("Q-w1-1")["owner"], "w2")

    def test_the_owner_and_the_coordinator_can(self):
        self.ok(self.set_({"owner": "w4"}, "--by", "coordinator"))
        self.ok(self.set_({"status": "open"}, "--by", "w4", "--unset", "owner"))
        self.assertNotIn("owner", self.read("Q-w1-1"))

    def test_a_change_that_keeps_the_owner_needs_no_name(self):
        self.ok(self.set_({"note": "x", "owner": "w2"}))


class List(Board):
    def setUp(self):
        super().setUp()
        self.ok(self.add("source", self.source()))
        self.ok(self.add("question", self.question(priority="low"), by="w2"))
        self.ok(self.add("claim", [self.claim("a"), self.claim("b", source="S-w1-2"), self.claim("c")]))
        self.ok(self.add("claim", self.claim("d", question="Q-w2-1"), by="w2"))
        self.ok(self.run_("take", "C-w1-3", "--by", "v1"))
        search = {"query": "form steps", "question": "Q-w1-1", "new_terms": []}
        self.ok(self.run_("add", "search", "--for", "w1", stdin=search))

    def ids(self, *args):
        return self.ok(self.run_("list", *args)).stdout.split()

    def test_the_filters(self):
        for args, wanted in (
            (("claim",), ["C-w1-1", "C-w1-2", "C-w1-3", "C-w2-1"]),
            (("claim", "--status", "unchecked"), ["C-w1-1", "C-w1-2", "C-w2-1"]),
            (
                ("claim", "--status", "unchecked", "--status", "checking", "--agent", "w1"),
                ["C-w1-1", "C-w1-2", "C-w1-3"],
            ),
            (("claim", "--agent", "v1"), ["C-w1-3"]),
            (("--question", "Q-w2-1"), ["C-w2-1"]),
            (("claim", "--source", "S-w1-2"), ["C-w1-2"]),
            (("question", "--status", "open", "--priority", "low"), ["Q-w2-1"]),
            (("claim", "--status", "verified"), []),
        ):
            with self.subTest(args):
                self.assertEqual(self.ids(*args), wanted)

    def test_ids_are_in_the_order_of_their_numbers(self):
        self.ok(self.add("claim", [self.claim(str(n)) for n in range(8)]))
        self.assertEqual(self.ids("claim", "--agent", "w1")[-2:], ["C-w1-10", "C-w1-11"])

    def test_grouped_by_source(self):
        done = self.ok(self.run_("list", "claim", "--group-by", "source"))
        self.assertEqual(done.stdout, "S-w1-1: C-w1-1 C-w1-3 C-w2-1\nS-w1-2: C-w1-2\n")
        done = self.ok(self.run_("list", "claim", "--group-by", "source", "--fields", "id,claim"))
        self.assertEqual(
            [json.loads(line) for line in done.stdout.splitlines()][1],
            {"source": "S-w1-2", "records": [{"id": "C-w1-2", "claim": "b"}]},
        )

    def test_json_prints_the_records_and_fields_only_those_named(self):
        done = self.ok(self.run_("list", "claim", "--source", "S-w1-2", "--json"))
        self.assertEqual(json.loads(done.stdout), self.read("C-w1-2"))
        done = self.ok(self.run_("list", "question", "--fields", "id,title,owner"))
        self.assertEqual({tuple(json.loads(line)) for line in done.stdout.splitlines()}, {("id", "title")})

    def test_log_lines_print_their_place(self):
        self.assertEqual(self.ids("search"), ["logs/w1.jsonl:1"])
        done = self.ok(self.run_("list", "search", "--fields", "query"))
        self.assertEqual(json.loads(done.stdout), {"query": "form steps"})

    def test_an_unknown_type_or_field_is_refused(self):
        self.assertIn("claim", self.run_("list", "claims").stderr)
        self.assertEqual(self.run_("list", "claims").returncode, 1)
        done = self.run_("list", "claim", "--fields", "id,claims")
        self.assertEqual(done.returncode, 1)
        self.assertIn("claims", done.stderr)

    def test_a_file_it_cannot_read_is_named_and_the_others_are_listed(self):
        (self.board / "claims" / "C-w1-1.json").write_text("{broken")
        (self.board / "claims" / "C-w1-2.json").unlink()
        (self.board / "claims" / "C-w1-2.json").symlink_to(self.board / "claims" / "C-w1-3.json")
        done = self.ok(self.run_("list", "claim"))
        self.assertEqual(done.stdout.split(), ["C-w1-3", "C-w2-1"])
        self.assertIn("C-w1-1.json", done.stderr)
        self.assertIn("C-w1-2.json", done.stderr)

    def test_a_record_without_a_type_is_named(self):
        record = self.read("C-w1-1")
        del record["type"]
        (self.board / "claims" / "C-w1-1.json").write_text(json.dumps(record))
        done = self.ok(self.run_("list", "claim"))
        self.assertNotIn("C-w1-1", done.stdout.split())
        self.assertIn("C-w1-1.json", done.stderr)


if __name__ == "__main__":
    unittest.main()
