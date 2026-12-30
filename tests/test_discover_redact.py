"""discover-better: the `redact` verb removes a person's words from a discovery (S48, S49, S50, S51, S52, S86).

Run with `python3 tests/run.py test_discover_redact`. The unit is built by `discover_populated.populated`, and every
brief is made by the `brief` verb, as it is in use.
"""

import hashlib
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import discover_populated as P  # noqa: E402
import discover_records as R  # noqa: E402

from better_ai import discover, page, paths  # noqa: E402
from better_ai.discover import brief  # noqa: E402

CHAT = "E-coord-1"
PAGE = "E-coord-2"


def lines_of(path):
    return [json.loads(x) for x in path.read_text().splitlines()]


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.unit = P.populated(self.root)

    def verb(self, *args, root=None, unit=None):
        root, unit = root or self.root, unit or self.unit
        return R.run(root, *args[:1], str(unit.relative_to(root)), *args[1:])

    def redact(self, evidence=CHAT, request="d1", **kw):
        return self.verb("redact", evidence, "--request", request, **kw)

    def ask_on_the_page(self, evidence=CHAT, ident="d1"):
        with (self.unit / "conversation.jsonl").open("a") as log:
            log.write(json.dumps(R.event("redact", id=ident, evidence=evidence)) + "\n")

    def ask_in_the_chat(self, evidence=CHAT, text=None, ident="D2"):
        decisions = self.unit / "decisions.jsonl"
        with decisions.open("a") as log:
            log.write(
                json.dumps(
                    R.record(
                        R.DECISION,
                        id=ident,
                        about={"type": "evidence", "evidence": evidence},
                        asked=f"Remove {evidence}?",
                        status="answered",
                        answer={"type": "chat", "text": text or f"remove {evidence}"},
                        answered_at=R.AT,
                    )
                )
                + "\n"
            )

    def brief_final(self):
        done = self.verb("brief", "v1")
        self.assertEqual(done.returncode, 0, done.stderr)

    def everything(self, unit=None):
        unit = unit or self.unit
        return "\n".join(p.read_bytes().decode("utf-8", "replace") for p in sorted(unit.rglob("*")) if p.is_file())


class Request(Fixture):
    def test_S48_no_request_the_wrong_request_or_a_missing_one_refuses_and_writes_nothing(self):
        self.brief_final()
        before = P.files_under(self.unit)
        no_flag = self.verb("redact", CHAT)
        self.assertEqual(no_flag.returncode, 2)  # argparse: --request is required
        for request in ("d1", "nothing"):
            with self.subTest(request=request):
                done = self.redact(request=request)
                self.assertEqual(done.returncode, 1)
                self.assertIn("--request", done.stderr)
                self.assertEqual(P.files_under(self.unit), before)
        self.ask_on_the_page(evidence=PAGE)  # a request about other evidence
        before = P.files_under(self.unit)
        self.assertEqual(self.redact().returncode, 1)
        self.assertEqual(P.files_under(self.unit), before)

    def test_S48_a_request_must_come_from_the_user_not_from_an_agent(self):
        event = R.event("redact", by="coordinator")
        (self.unit / "conversation.jsonl").write_text(json.dumps(event) + "\n")
        before = P.files_under(self.unit)
        self.assertEqual(self.redact().returncode, 1)
        self.assertEqual(P.files_under(self.unit), before)

    def test_S48_a_decision_that_is_waiting_or_answered_in_other_words_is_not_a_request(self):
        for text in ("Keep it.", "remove E-a1-1"):
            self.ask_in_the_chat(text=text, ident="D2")
            self.assertEqual(self.redact(request="D2").returncode, 1)
            (self.unit / "decisions.jsonl").write_text(
                "".join(x for x in (self.unit / "decisions.jsonl").read_text().splitlines(True) if '"D2"' not in x)
            )
        waiting = R.record(
            R.DECISION, id="D3", about={"type": "evidence", "evidence": CHAT}, asked="Remove it?", status="waiting"
        )
        with (self.unit / "decisions.jsonl").open("a") as log:
            log.write(json.dumps(waiting) + "\n")
        self.assertEqual(self.redact(request="D3").returncode, 1)

    def test_S48_a_page_that_answers_must_be_closed_first_and_the_refusal_names_the_pid(self):
        self.ask_on_the_page()

        class Quiet(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Quiet)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        address = f"http://127.0.0.1:{server.server_address[1]}/"
        (self.unit / ".server").write_text(address)
        before = P.files_under(self.unit)
        done = self.redact()
        self.assertEqual(done.returncode, 1)
        self.assertIn("close the page, then run again", done.stderr)
        self.assertIn(f"pid {os.getpid()}" if shutil.which("lsof") else "pid not known", done.stderr)
        self.assertEqual(P.files_under(self.unit), before)
        server.shutdown()  # the page is closed; the file it leaves behind does not stop a redact
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_S52_a_request_made_in_the_chat_is_the_fixed_text_remove_and_the_id(self):
        self.ask_in_the_chat()
        record = lines_of(self.unit / "decisions.jsonl")[-1]
        self.assertEqual(record["answer"], {"type": "chat", "text": f"remove {CHAT}"})
        self.assertEqual(R.run(self.root, "check", str(self.unit.relative_to(self.root))).returncode, 0)
        done = self.redact(request="D2")
        self.assertEqual(done.returncode, 0, done.stderr)


class Removal(Fixture):
    def test_S49_the_words_and_the_name_are_gone_from_the_whole_unit(self):
        self.brief_final()
        self.assertIn(P.GIVEN, self.everything())
        self.ask_on_the_page(evidence=CHAT)
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        text = self.everything()
        for words in (P.GIVEN, "Dana from payments"):
            self.assertNotIn(words, text)
        evidence = json.loads((self.unit / "evidence" / f"{CHAT}.json").read_text())
        self.assertEqual(evidence["status"], "removed")
        self.assertIn("d1", evidence["reason"])
        self.assertEqual(evidence["words"], {"type": "quote", "text": "[removed]"})
        self.assertEqual(evidence["summary"], "[removed]")
        for key in ("checked_read", "span", "sha256", "since"):
            self.assertNotIn(key, evidence)
        source = json.loads((self.unit / "sources" / "S-coord-1.json").read_text())
        self.assertEqual(source["origin"]["given"], {"type": "chat", "text": "[removed]"})
        self.assertEqual(source["said_by_role"], "a teammate on payments")  # a role is not a person's words
        self.assertEqual(R.run(self.root, "check", str(self.unit.relative_to(self.root))).returncode, 0)

    def test_S49_the_event_that_holds_the_words_is_emptied_and_its_line_stays(self):
        self.ask_on_the_page(evidence=PAGE)
        with (self.unit / "conversation.jsonl").open("a") as log:
            log.write(
                json.dumps({"type": "note", "at": R.AT, "by": "user", "id": "n1", "text": "hello", "to": None}) + "\n"
            )
        before = lines_of(self.unit / "conversation.jsonl")
        done = self.redact(evidence=PAGE)
        self.assertEqual(done.returncode, 0, done.stderr)
        after = lines_of(self.unit / "conversation.jsonl")
        self.assertEqual(len(after), len(before))
        self.assertEqual(after[0]["id"], "a1")
        self.assertEqual((after[0]["text"], after[0]["source"]), ("[removed]", "[removed]"))
        self.assertEqual(after[1:], before[1:])
        raw = (self.unit / "conversation.jsonl").read_text()
        self.assertNotIn("Dana", raw)
        self.assertEqual(R.run(self.root, "check", str(self.unit.relative_to(self.root))).returncode, 0)

    def test_S49_words_held_by_a_result_event_are_emptied_too(self):
        """A source of the user's points to the add_result event that holds the words; check accepts every record."""
        source = json.loads((self.unit / "sources" / "S-coord-2.json").read_text())
        source["origin"]["given"]["event"] = "r1"
        P.write_json(self.unit / "sources" / "S-coord-2.json", source)
        evidence = json.loads((self.unit / "evidence" / f"{PAGE}.json").read_text())
        evidence["words"] = {"type": "event", "event": "r1"}
        P.write_json(self.unit / "evidence" / f"{PAGE}.json", evidence)
        with (self.unit / "conversation.jsonl").open("a") as log:
            log.write(json.dumps(R.event("add_result", text="Dana's team found it fast.")) + "\n")
            log.write(json.dumps(R.event("redact", id="d1", evidence=PAGE)) + "\n")
        self.assertEqual(R.run(self.root, "check", str(self.unit.relative_to(self.root))).returncode, 0)
        self.assertEqual(self.redact(evidence=PAGE).returncode, 0)
        self.assertNotIn("Dana's team", self.everything())
        self.assertEqual(R.run(self.root, "check", str(self.unit.relative_to(self.root))).returncode, 0)

    def result(self, evidence=(CHAT,), text="Dana's team found it fast."):
        done = {"text": text, "outcome": "holds", "evidence": list(evidence)}
        P.write_lines(self.unit / "tests.jsonl", [R.record(R.TEST, status="done", result=done)])

    def test_D16_the_text_of_a_result_that_cites_the_evidence_is_emptied_in_the_tests(self):
        self.result()
        self.brief_final()
        self.assertIn("Dana's team", (self.unit / "brief" / "v1.md").read_text())
        self.ask_on_the_page()
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("Dana's team", self.everything())
        (test,) = lines_of(self.unit / "tests.jsonl")
        self.assertEqual(test["result"], {"text": "[removed]", "outcome": "holds", "evidence": [CHAT]})
        self.assertIn("tests.jsonl:1", done.stdout)
        self.assertEqual(R.run(self.root, "check", str(self.unit.relative_to(self.root))).returncode, 0)

    def test_D16_redacting_either_of_two_evidence_a_result_cites_removes_its_text_from_the_brief(self):
        for evidence in (CHAT, "E-a1-1"):
            with self.subTest(evidence=evidence):
                self.setUp()
                self.result(evidence=("E-a1-1", CHAT))
                self.brief_final()
                self.assertIn("Dana's team", (self.unit / "brief" / "v1.md").read_text())
                self.ask_on_the_page(evidence=evidence)
                done = self.redact(evidence=evidence)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNotIn("Dana's team", self.everything())
                self.assertEqual(self.verb("brief", "v1").returncode, 0)

    def test_D16_a_result_that_cites_other_evidence_is_left_alone(self):
        self.result(evidence=("E-a1-1",))
        self.ask_on_the_page()
        self.assertEqual(self.redact().returncode, 0)
        self.assertIn("Dana's team", (self.unit / "tests.jsonl").read_text())

    def test_D21_evidence_from_a_file_or_a_tool_is_redactable_in_an_external_discovery(self):
        for origin in (
            {"type": "file", "path": "notes/call.md", "read": "raw"},
            {"type": "tool", "tool": "tickets", "ref": "T-1", "read": "raw"},
        ):
            with self.subTest(origin=origin["type"]):
                self.setUp()
                P.write_json(
                    self.unit / "sources" / "S-a1-2.json",
                    R.record(R.SOURCE, id="S-a1-2", origin=origin, said_by_role="a customer"),
                )
                found = R.record(
                    R.COUNTING,
                    id="E-a1-2",
                    source="S-a1-2",
                    words={"type": "quote", "text": "Acme Corp told us it took a week."},
                    summary="a customer lost a week",
                )
                P.write_json(self.unit / "evidence" / "E-a1-2.json", found)
                self.brief_final()
                self.assertNotIn("Acme", (self.unit / "brief" / "v1.md").read_text())  # shown by role, not as quoted
                self.ask_on_the_page(evidence="E-a1-2")
                self.assertEqual(self.redact(evidence="E-a1-2").returncode, 0)
                self.assertNotIn("Acme", self.everything())
                self.assertEqual(json.loads((self.unit / "evidence" / "E-a1-2.json").read_text())["status"], "removed")

    def test_S49_a_leftover_draft_file_and_an_orphan_temporary_file_do_not_keep_the_block(self):
        self.brief_final()
        text = (self.unit / "brief" / "v1.md").read_text()
        (self.unit / "brief" / "v2.md").write_text(text)  # a draft whose run stopped after it linked the file
        (self.unit / "brief" / ".v3.md.0123456789abcdef.tmp").write_text(text)  # a run that stopped before it linked
        (self.unit / "brief" / "notes.md").write_text("nothing about the evidence\n")
        self.ask_on_the_page()
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn(P.GIVEN, self.everything())
        self.assertEqual((self.unit / "brief" / "notes.md").read_text(), "nothing about the evidence\n")
        self.assertIn("brief/v2.md", done.stdout)
        self.assertIn("brief/.v3.md.0123456789abcdef.tmp", done.stdout)

    def test_L3_an_evidence_id_with_a_trailing_newline_is_refused(self):
        self.assertEqual(self.redact(evidence=CHAT + "\n").returncode, 1)

    def test_S49_each_final_brief_gets_the_block_replaced_in_place_and_a_new_hash(self):
        self.brief_final()
        path = self.unit / "brief" / "v1.md"
        old = path.read_text()
        old_hash = hashlib.sha256(old.encode()).hexdigest()
        self.ask_on_the_page()
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        new = path.read_text()
        self.assertNotIn(f"<!-- {CHAT} -->", new)
        self.assertIn("[removed]", new)
        start = old.index(f"<!-- {CHAT} -->")
        end = old.index(f"<!-- /{CHAT} -->") + len(f"<!-- /{CHAT} -->")
        self.assertEqual(new, old[:start] + "[removed]" + old[end:])  # in place, nothing else re-rendered
        (record,) = lines_of(self.unit / "briefs.jsonl")
        self.assertEqual(record["sha256"], hashlib.sha256(new.encode()).hexdigest())
        self.assertEqual(record["redacted"], [old_hash])
        self.assertEqual(self.verb("brief", "v1").returncode, 0)  # the version is still final and its hash matches

    def test_S49_the_output_names_each_file_and_line_and_the_stale_states_it_caused(self):
        self.brief_final()
        self.ask_on_the_page(evidence="E-a1-1")
        done = self.redact(evidence="E-a1-1")
        self.assertEqual(done.returncode, 0, done.stderr)
        out = done.stdout
        for place in ("brief/v1.md:", "briefs.jsonl:1", "evidence/E-a1-1.json:"):
            self.assertIn(place, out)
        self.assertIn("P1", out.split("stale", 1)[1] if "stale" in out else "")
        self.assertIn("add a change for P1", out)

    def test_S49_evidence_that_was_removed_before_is_still_emptied(self):
        evidence = json.loads((self.unit / "evidence" / f"{CHAT}.json").read_text())
        evidence["status"] = "removed"
        evidence["reason"] = "Wrong person."
        P.write_json(self.unit / "evidence" / f"{CHAT}.json", evidence)
        self.ask_on_the_page()
        self.assertEqual(self.redact().returncode, 0)
        self.assertNotIn(P.GIVEN, self.everything())

    def test_S86_the_end_names_where_copies_may_remain(self):
        discover = json.loads((self.unit / "discover.json").read_text())
        discover["handed"] = {"brief": "brief/v1.md", "to": "design-better", "at": R.AT}
        P.write_json(self.unit / "discover.json", discover)
        self.brief_final()
        self.ask_on_the_page()
        out = self.redact().stdout
        tail = out[out.index("Copies may remain") :]
        for place in ("brief/v1.md", "design-better", "git history", "session transcripts", "model provider"):
            self.assertIn(place, tail)

    def test_S86_without_a_handed_brief_the_list_still_names_the_other_places(self):
        self.ask_on_the_page()
        out = self.redact().stdout
        self.assertIn("git history", out)
        self.assertIn("none recorded", out)


class Reworded(Fixture):
    """A reworded quote and the correction that quotes its page's words: redact removes the words from both."""

    WORDS = "Over half said they mute the alerts."

    def setUp(self):
        super().setUp()
        P.set_setting(self.unit, "internal")
        reworded = R.record(
            R.EVIDENCE,
            id="E-a1-2",
            status="reworded",
            verifier="v1",
            tries=["v1"],
            reason="reworded",
            words={"type": "quote", "text": "People ignore the alerts."},
            page_words=self.WORDS,
        )
        fix = R.record(
            R.COUNTING,
            id="E-coord-9",
            by=R.COORD,
            corrects="E-a1-2",
            words={"type": "quote", "text": self.WORDS},
            span=self.WORDS,
            verifier="v2",
            tries=["v2"],
        )
        P.write_json(self.unit / "evidence" / "E-a1-2.json", reworded)
        P.write_json(self.unit / "evidence" / "E-coord-9.json", fix)

    def test_redacting_reworded_evidence_finishes_and_drops_its_page_words(self):
        self.ask_on_the_page(evidence="E-a1-2")
        done = self.redact(evidence="E-a1-2")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        record = json.loads((self.unit / "evidence" / "E-a1-2.json").read_text())
        self.assertEqual(record["status"], "removed")
        self.assertNotIn("page_words", record)

    ANALYST = "People ignore the alerts."

    def status(self, ident):
        return json.loads((self.unit / "evidence" / f"{ident}.json").read_text())["status"]

    def test_redacting_a_correction_removes_the_quote_it_corrects_too(self):
        # the user's decision: the analyst's wording of a reworded quote is the person's words as well
        self.ask_on_the_page(evidence="E-coord-9")
        done = self.redact(evidence="E-coord-9")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn(self.WORDS, self.everything())
        self.assertNotIn(self.ANALYST, self.everything())
        self.assertEqual((self.status("E-coord-9"), self.status("E-a1-2")), ("removed", "removed"))

    def test_redacting_the_reworded_quote_removes_its_correction_too(self):
        self.ask_on_the_page(evidence="E-a1-2")
        done = self.redact(evidence="E-a1-2")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn(self.WORDS, self.everything())
        self.assertNotIn(self.ANALYST, self.everything())
        self.assertEqual((self.status("E-coord-9"), self.status("E-a1-2")), ("removed", "removed"))

    def test_a_brief_written_before_the_correction_loses_the_analysts_wording(self):
        fix = self.unit / "evidence" / "E-coord-9.json"
        kept = fix.read_text()
        fix.unlink()  # the brief is written while the quote waits for its correction
        self.brief_final()
        self.assertIn(self.ANALYST, (self.unit / "brief" / "v1.md").read_text())
        fix.write_text(kept)
        self.ask_on_the_page(evidence="E-coord-9")
        done = self.redact(evidence="E-coord-9")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn(self.ANALYST, (self.unit / "brief" / "v1.md").read_text())

    def test_a_chain_of_corrections_is_redacted_whole_from_either_end(self):
        # a correction can itself be found reworded and corrected again: every link holds the same person's words
        chain = R.record(
            R.EVIDENCE,
            id="E-coord-10",
            by=R.COORD,
            corrects="E-coord-9",
            status="counts",
            verifier="v3",
            tries=["v3"],
            checked_read="raw",
            span="Over half mute alerts.",
            sha256="a" * 64,
            words={"type": "quote", "text": "Over half mute alerts."},
        )
        middle = json.loads((self.unit / "evidence" / "E-coord-9.json").read_text())
        for key in ("checked_read", "span", "sha256"):
            middle.pop(key)
        middle.update(status="reworded", reason="reworded", page_words="Over half mute alerts.")
        for end in ("E-coord-10", "E-a1-2"):
            with self.subTest(end=end):
                self.setUp()
                P.write_json(self.unit / "evidence" / "E-coord-9.json", middle)
                P.write_json(self.unit / "evidence" / "E-coord-10.json", chain)
                self.ask_on_the_page(evidence=end)
                done = self.redact(evidence=end)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertEqual([self.status(i) for i in ("E-a1-2", "E-coord-9", "E-coord-10")], ["removed"] * 3)
                for words in (self.ANALYST, self.WORDS, "Over half mute alerts."):
                    self.assertNotIn(words, self.everything())


class Stopping(Fixture):
    def expected(self):
        clean = self.root / "clean"
        clean.mkdir()
        unit = P.populated(clean)
        self.assertEqual(R.run(clean, "brief", str(unit.relative_to(clean)), "v1").returncode, 0)
        with (unit / "conversation.jsonl").open("a") as log:
            log.write(json.dumps(R.event("redact", id="d1", evidence=PAGE)) + "\n")
        done = R.run(clean, "redact", str(unit.relative_to(clean)), PAGE, "--request", "d1")
        self.assertEqual(done.returncode, 0, done.stderr)
        return P.files_under(unit), done.stdout

    def start(self):
        self.brief_final()
        self.ask_on_the_page(evidence=PAGE)

    def test_S50_a_kill_after_each_place_and_a_rerun_finish_the_same_result(self):
        files, out = self.expected()
        self.start()
        places = []

        def spy(place):
            places.append(place)

        with mock.patch.object(brief, "_after_place", spy):
            self.assertEqual(self.redact(evidence=PAGE).returncode, 0)
        self.assertGreaterEqual(len(places), 5)
        for number in range(len(places)):
            with self.subTest(place=places[number]):
                self.setUp()
                self.start()
                count = [0]

                def killed(place, number=number, count=count):
                    if count[0] == number:
                        raise KeyboardInterrupt
                    count[0] += 1

                with mock.patch.object(brief, "_after_place", killed):
                    self.assertEqual(self.redact(evidence=PAGE).returncode, 130)
                self.assertTrue((self.unit / brief.STATE).exists())
                rerun = self.redact(evidence=PAGE)
                self.assertEqual(rerun.returncode, 0, rerun.stderr)
                self.assertFalse((self.unit / brief.STATE).exists())
                self.assertEqual(rerun.stdout, out)  # a rerun prints each place, also those the killed run did
                self.assertEqual(P.files_under(self.unit), files)

    def test_S50_a_failure_part_way_exits_non_zero_until_a_rerun_finishes(self):
        self.start()

        def fails(place):
            raise OSError("disk full")

        with mock.patch.object(brief, "_after_place", fails):
            done = self.redact(evidence=PAGE)
        self.assertEqual(done.returncode, 1)
        self.assertIn("partly done: run redact again", done.stderr)
        self.assertTrue((self.unit / brief.STATE).exists())
        self.assertEqual(self.redact(evidence=PAGE).returncode, 0)
        self.assertFalse((self.unit / brief.STATE).exists())

    def test_S50_a_state_file_for_other_evidence_must_be_finished_first(self):
        self.start()
        with mock.patch.object(brief, "_after_place", mock.Mock(side_effect=KeyboardInterrupt)):
            self.redact(evidence=PAGE)
        self.ask_on_the_page(evidence=CHAT, ident="d9")
        done = self.redact(request="d9")
        self.assertEqual(done.returncode, 1)
        self.assertIn(PAGE, done.stderr)
        self.assertIn("partly done: run redact again", done.stderr)

    def test_S51_serve_refuses_while_a_redact_state_file_exists_and_not_after(self):
        self.start()
        with mock.patch.object(brief, "_after_place", mock.Mock(side_effect=KeyboardInterrupt)):
            self.redact(evidence=PAGE)
        stopped = self.verb("serve", "--once")
        self.assertEqual(stopped.returncode, 1)
        self.assertIn("redact", stopped.stderr)
        self.assertIn(PAGE, stopped.stderr)
        self.assertEqual(self.redact(evidence=PAGE).returncode, 0)
        for guard in page.SERVE_GUARDS[
            discover.SKILL.name
        ]:  # `serve` would now start the page and wait, so ask its guards
            guard(paths.resolve_unit(str(self.unit), discover.SKILL))


class Copies(Fixture):
    """A2: the words are gone from every record, log line and brief, not only from the places made to hold them."""

    SAID = "I lost a WEEK to this -\u00a0and Dana, from payments, did  too"  # GIVEN with other case, space and marks

    def lines(self, name, records):
        P.write_lines(self.unit / name, records)

    def test_A2_every_free_text_field_that_holds_the_words_loses_them(self):
        said = f"They told us: {self.SAID}, twice."
        (problem, behaviour) = lines_of(self.unit / "items.jsonl")
        problem["text"] = said
        problem["risks"][0]["text"] = said
        behaviour["testable"]["text"] = said
        behaviour["ambiguity"] = said
        self.lines("items.jsonl", [problem, behaviour])
        changes = lines_of(self.unit / "changes.jsonl")
        changes[0]["cause"]["reasoning"] = said
        appetite = R.stamped(
            type="change",
            about={"type": "discovery"},
            field="appetite",
            to=said,
            cause={"answer": {"type": "chat", "text": said}},
        ) | {"from": said}
        self.lines("changes.jsonl", [*changes, appetite])
        (option,) = lines_of(self.unit / "options.jsonl")
        self.lines("options.jsonl", [{**option, **{k: said for k in ("text", "cost", "speed", "upkeep", "undo")}}])
        (move,) = lines_of(self.unit / "moves.jsonl")
        self.lines("moves.jsonl", [{**move, "why": said, "answer": {"type": "chat", "text": said}}])
        (record,) = lines_of(self.unit / "briefs.jsonl")
        self.lines("briefs.jsonl", [{**record, "decision": said, "why": said, "questions": ["Who?", said]}])
        (test,) = lines_of(self.unit / "tests.jsonl")
        self.lines("tests.jsonl", [{**test, "what": said, "rule": said, "cost": said}])
        (decision,) = lines_of(self.unit / "decisions.jsonl")
        self.lines("decisions.jsonl", [{**decision, "asked": said, "answer": {"type": "chat", "text": said}}])
        head = json.loads((self.unit / "discover.json").read_text())
        P.write_json(self.unit / "discover.json", {**head, "idea": said, "appetite": said, "brought": said})
        source = json.loads((self.unit / "sources" / "S-a1-1.json").read_text())
        P.write_json(self.unit / "sources" / "S-a1-1.json", {**source, "title": said})
        with (self.unit / "conversation.jsonl").open("a") as log:
            for event in (
                {"type": "reply", "at": R.AT, "by": R.COORD, "id": "p1", "to": "a1", "text": said},
                R.event("edit", value=said),
                R.event("remove", record="X1", reason=said),
                {"type": "note", "at": R.AT, "by": "user", "id": "n1", "text": said, "to": None},
            ):
                log.write(json.dumps(event) + "\n")
        self.brief_final()
        self.assertEqual(self.verb("check").returncode, 0)
        self.ask_on_the_page()
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotRegex(self.everything(), r"(?i)lost\W+a\W+week\W+to\W+this\W+and")
        self.assertEqual(lines_of(self.unit / "items.jsonl")[0]["text"], "They told us: [removed], twice.")
        self.assertIn("They told us: [removed], twice.", (self.unit / "brief" / "v1.md").read_text())
        for place in (
            "discover.json:",
            "items.jsonl:1",
            "items.jsonl:2",
            "changes.jsonl:1",
            "changes.jsonl:3",
            "options.jsonl:1",
            "moves.jsonl:1",
            "briefs.jsonl:1",
            "decisions.jsonl:1",
            "tests.jsonl:1",
            "conversation.jsonl:2",
            "conversation.jsonl:3",
            "conversation.jsonl:4",
            "conversation.jsonl:5",
            "sources/S-a1-1.json:",
            "brief/v1.md:",
        ):
            self.assertIn(place, done.stdout)
        checked = self.verb("check")
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertNotIn("also occur in", checked.stderr)
        self.assertEqual(self.verb("brief", "v1").returncode, 0)  # the final brief has its new hash

    def test_A2_text_that_only_shares_some_words_is_untouched(self):
        near = [
            "I lost a week to this, and Dana from sales did too.",
            "I lost a week to this.",
            "Dana from payments did too, she said.",
            "A teammate lost a day.",
        ]
        (problem, behaviour) = lines_of(self.unit / "items.jsonl")
        problem["risks"] = [{"id": f"R{n}", "kind": "value", "text": text} for n, text in enumerate(near, 1)]
        self.lines("items.jsonl", [problem, behaviour])
        self.brief_final()
        self.ask_on_the_page()
        before = P.files_under(self.unit)
        self.assertEqual(self.redact().returncode, 0)
        after = P.files_under(self.unit)
        changed = sorted(name for name in before if before[name] != after.get(name))
        self.assertEqual(changed, ["brief/v1.md", "briefs.jsonl", "evidence/E-coord-1.json", "sources/S-coord-1.json"])
        self.assertEqual(sorted(before), sorted(after))

    def one_word(self, word, **item):
        """The chat evidence says only this word; P1 has the given fields, and the request is made."""
        path = self.unit / "evidence" / f"{CHAT}.json"
        record = json.loads(path.read_text())
        P.write_json(path, {**record, "words": {"type": "quote", "text": word}, "summary": word})
        source = json.loads((self.unit / "sources" / "S-coord-1.json").read_text())
        source["origin"]["given"]["text"] = word
        P.write_json(self.unit / "sources" / "S-coord-1.json", source)
        (problem, behaviour) = lines_of(self.unit / "items.jsonl")
        self.lines("items.jsonl", [{**problem, **item}, behaviour])
        self.ask_on_the_page()

    def risks(self, texts):
        return [{"id": f"R{n}", "kind": "value", "text": text} for n, text in enumerate(texts, 1)]

    def test_D14_one_word_inside_other_text_is_left_and_its_place_is_named(self):
        for word, text in (
            ("No.", "Would they pay? No, they would not."),
            ("no", "E-coord-1: no one replied."),
            ("value", "It has value (E-coord-1)."),
            ("Don't", "They don't pay."),
            ("Removed", "The step was removed."),
        ):
            with self.subTest(word=word):
                self.setUp()
                self.one_word(word, text=text)
                self.assertNotIn("also occur in items.jsonl P1", self.verb("check").stderr)
                done = self.redact()
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(lines_of(self.unit / "items.jsonl")[0]["text"], text)
                tail = done.stdout[done.stdout.index("inside other text") :]
                self.assertIn("- items.jsonl:1: text", tail)
                checked = self.verb("check")
                self.assertEqual(checked.returncode, 0, checked.stderr)
                self.assertNotIn("also occur in", checked.stderr)

    def test_D14_one_word_is_replaced_as_a_whole_field_and_as_a_quotation(self):
        quoted = {
            "No": "[removed]",
            " no! ": " [removed]! ",
            'They said "No." twice.': 'They said "[removed]." twice.',
            "They said \u201cno\u201d to it.": "They said \u201c[removed]\u201d to it.",
            "See E-coord-1: No.": "See E-coord-1: [removed].",
            "Would they pay? No (E-coord-1).": "Would they pay? [removed] (E-coord-1).",
        }
        for text, wanted in quoted.items():
            with self.subTest(text=text):
                self.setUp()
                self.one_word("No.", text=text)
                self.assertIn("also occur in items.jsonl P1", self.verb("check").stderr)
                self.assertEqual(self.redact().returncode, 0)
                item = lines_of(self.unit / "items.jsonl")[0]
                self.assertEqual(item["text"], wanted)
                self.assertEqual(item["risks"][0]["kind"], "value")
                self.assertNotIn("also occur in", self.verb("check").stderr)

    def test_D14_a_fixed_value_that_is_the_word_is_not_changed_and_check_does_not_ask_for_it(self):
        self.one_word("value")
        self.assertNotIn("also occur in", self.verb("check").stderr)
        self.assertEqual(self.redact().returncode, 0)
        self.assertEqual(lines_of(self.unit / "items.jsonl")[0]["risks"][0]["kind"], "value")

    def test_D14_the_same_word_of_another_person_is_theirs(self):
        other = R.record(R.COUNTING, id="E-a1-2", words={"type": "quote", "text": "No"}, span="No", summary="No")
        P.write_json(self.unit / "evidence" / "E-a1-2.json", other)
        self.one_word("No")
        self.brief_final()
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads((self.unit / "evidence" / "E-a1-2.json").read_text()), other)
        self.assertIn('- "No" (', (self.unit / "brief" / "v1.md").read_text())
        self.assertIn("- evidence/E-a1-2.json: words.text, span, summary", done.stdout)
        self.assertNotIn("also occur in", self.verb("check").stderr)

    def test_D14_a_brief_loses_the_quotations_of_the_word_and_its_other_lines_are_named(self):
        self.one_word("No", text='They said "No" to it.', risks=self.risks(["There is no budget."]))
        self.brief_final()
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        text = (self.unit / "brief" / "v1.md").read_text()
        self.assertIn('They said "[removed]" to it.', text)
        self.assertIn("There is no budget.", text)
        line = next(n for n, x in enumerate(text.split("\n"), 1) if "no budget" in x)
        named = next(x for x in done.stdout.split("\n") if x.startswith("- brief/v1.md: line"))
        self.assertIn(str(line), re.findall(r"\d+", named.split(":", 1)[1]))
        self.assertEqual(self.verb("check").returncode, 0)

    def answers(self, text):
        """The user's answers to a decision, a move and a change are this text."""
        said = {"type": "chat", "text": text}
        (decision,) = lines_of(self.unit / "decisions.jsonl")
        self.lines("decisions.jsonl", [{**decision, "answer": said}])
        (move,) = lines_of(self.unit / "moves.jsonl")
        self.lines("moves.jsonl", [{**move, "answer": said}])
        (first, *rest) = lines_of(self.unit / "changes.jsonl")
        self.lines("changes.jsonl", [{**first, "cause": {"answer": said}}, *rest])

    def answered(self):
        return [
            lines_of(self.unit / "decisions.jsonl")[0]["answer"]["text"],
            lines_of(self.unit / "moves.jsonl")[0]["answer"]["text"],
            lines_of(self.unit / "changes.jsonl")[0]["cause"]["answer"]["text"],
        ]

    def test_D17_the_users_own_one_word_answers_are_kept_and_named(self):
        self.answers("No")
        self.one_word("No")
        self.assertNotIn("also occur in", self.verb("check").stderr)
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.answered(), ["No"] * 3)
        tail = done.stdout[done.stdout.index("inside other text") :]
        for place in ("decisions.jsonl:1: answer.text", "moves.jsonl:1: answer.text"):
            self.assertIn(f"- {place}", tail)
        self.assertIn("- changes.jsonl:1: cause.answer.text", tail)
        self.assertNotIn("also occur in", self.verb("check").stderr)

    def test_D17_answers_still_lose_evidence_of_two_or_more_words(self):
        self.answers(P.GIVEN)
        self.ask_on_the_page()
        self.assertIn("also occur in decisions.jsonl", self.verb("check").stderr)
        self.assertEqual(self.redact().returncode, 0)
        for text in self.answered():
            self.assertTrue(text.startswith("[removed]"), text)
        self.assertNotIn("also occur in", self.verb("check").stderr)

    def log(self, *events):
        with (self.unit / "conversation.jsonl").open("a") as log:
            log.writelines(json.dumps(event) + "\n" for event in events)

    def test_D20_what_the_user_wrote_on_the_page_is_kept_and_named(self):
        note = {"type": "note", "at": R.AT, "by": "user", "id": "n1", "text": "No", "to": None}
        answer = {"type": "answer", "at": R.AT, "by": "user", "id": "an1", "decision": "D1", "text": "No"}
        users = [
            {**answer, "default": False},
            R.event("edit", value="No"),
            note,
            R.event("remove", record="X1", reason="No"),
        ]
        self.log(*users, {"type": "reply", "at": R.AT, "by": R.COORD, "id": "p1", "to": "n1", "text": "No"})
        self.one_word("No")
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        after = lines_of(self.unit / "conversation.jsonl")
        self.assertEqual(after[1:5], users)
        self.assertEqual(after[5]["text"], "[removed]")  # the agent's reply is no answer of the user's
        tail = done.stdout[done.stdout.index("inside other text") :]
        for place in ("2: text", "3: value", "4: text", "5: reason"):
            self.assertIn(f"- conversation.jsonl:{place}", tail)

    def test_D20_up_to_three_words_follow_the_short_rule_and_four_do_not(self):
        for words, text, wanted in (
            ("Not sure", "I am not sure about this.", None),
            ("I don't know.", "They said I don\u2019t know how to pay.", None),
            ("Not sure", "Not sure.", "[removed]."),
            ("Not sure", 'They said "not  sure" twice.', 'They said "[removed]" twice.'),
            ("Not sure", "See E-coord-1: not sure.", "See E-coord-1: [removed]."),
            ("$5.00 a month", "It costs $5.00 a month now.", None),
            ("Not for us today", "It is not for us today, they said.", "It is [removed], they said."),
            ("jane.doe@acme.example", "Write to jane.doe@acme.example.", "Write to [removed]."),
            ("+1 555 0100 234", "Call +1 555 0100 234 first.", "Call +[removed] first."),
            ("no", "They said _no_ to it.", None),
            ("Le re\u0301sume\u0301 e\u0301tait", "Bref, le r\u00e9sum\u00e9 \u00e9tait long.", None),
        ):
            with self.subTest(words=words, text=text):
                self.setUp()
                self.one_word(words, text=text)
                asks = self.assertNotIn if wanted is None else self.assertIn
                asks("also occur in items.jsonl P1", self.verb("check").stderr)
                done = self.redact()
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(lines_of(self.unit / "items.jsonl")[0]["text"], wanted or text)
                self.assertEqual("- items.jsonl:1: text" in done.stdout, wanted is None)
                self.assertNotIn("also occur in", self.verb("check").stderr)

    def test_D20_redact_finds_words_in_emphasis_and_with_split_accents(self):
        for words, text, wanted in (
            ("I lost a week here", "They said _I lost a week here_ and left.", "They said _[removed]_ and left."),
            ("Zo\u00eb lost a caf\u00e9 week", "Zoe\u0308 lost a cafe\u0301 week.", "[removed]."),
        ):
            with self.subTest(text):
                self.setUp()
                self.one_word(words, text=text)
                self.assertEqual(self.redact().returncode, 0)
                self.assertEqual(lines_of(self.unit / "items.jsonl")[0]["text"], wanted)

    def test_D20_the_users_own_idea_and_appetite_are_kept_and_named(self):
        self.one_word("A week")
        path = self.unit / "discover.json"
        head = {**json.loads(path.read_text()), "appetite": "A week"}
        P.write_json(path, head)
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(path.read_text())["appetite"], "A week")
        self.assertIn("- discover.json: appetite", done.stdout)

    def test_D20_a_line_that_does_not_parse_is_always_named(self):
        with (self.unit / "conversation.jsonl").open("a") as log:
            log.write('{"type": "note", "text": "I lost a we\n')
        self.ask_on_the_page()
        self.assertIn("- conversation.jsonl:2: it does not parse", self.redact().stdout)

    def test_D20_the_words_are_found_in_other_files_however_they_are_written(self):
        given = "Zo\u00eb lost a caf\u00e9 week to this."
        files = {
            "escaped.json": json.dumps({"said": given}),
            "newlines.json": json.dumps({"said": given.replace(" ", "\n")}),
            "wrapped.txt": given.replace(" ", "\n  "),
            "accents.txt": unicodedata.normalize("NFD", given),
            "brief/v2.md": given.replace("lost a", "lost\na"),
            "zo\u00eb_lost_a_caf\u00e9-week-to-this.txt": "nothing",
        }
        self.one_word(given)
        (self.unit / "brief").mkdir(exist_ok=True)
        for name, text in files.items():
            (self.unit / name).write_text(text)
        (self.unit / "other.txt").write_text("Zo\u00eb lost a week.")
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        tail = unicodedata.normalize("NFC", done.stdout[done.stdout.index("still hold the words") :])
        for name in files:
            self.assertIn(f"- {name}: ", tail)
        self.assertNotIn("other.txt", tail)

    def test_D20_what_redact_empties_is_not_named_as_holding_the_words(self):
        self.one_word("No")
        (test,) = lines_of(self.unit / "tests.jsonl")
        result = {"outcome": "holds", "text": "They said no to it.", "evidence": [CHAT]}
        self.lines("tests.jsonl", [{**test, "status": "done", "result": result}])
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("origin.given.text", done.stdout)
        self.assertNotIn("result.text", done.stdout)

    def test_D14_a_draft_that_redact_deletes_is_not_named(self):
        self.one_word("No", text="There is no budget.")
        self.brief_final()
        (self.unit / "brief" / "v2.md").write_text((self.unit / "brief" / "v1.md").read_text())
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((self.unit / "brief" / "v2.md").exists())
        self.assertIn("- brief/v1.md: line", done.stdout)
        self.assertNotIn("- brief/v2.md", done.stdout)

    def test_A2_other_evidence_that_holds_the_words_stays_valid(self):
        page = f"On the call: {P.GIVEN} We should fix it."
        found = R.record(
            R.COUNTING, id="E-a1-2", words={"type": "quote", "text": "Dana from payments did too."}, span=page
        )
        whole = R.record(R.COUNTING, id="E-a1-3", words={"type": "quote", "text": page}, span=page)
        P.write_json(self.unit / "evidence" / "E-a1-2.json", found)
        P.write_json(self.unit / "evidence" / "E-a1-3.json", whole)
        self.ask_on_the_page()
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn(P.GIVEN, self.everything())
        self.assertIn("evidence/E-a1-2.json:", done.stdout)
        checked = self.verb("check")
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        kept = json.loads((self.unit / "evidence" / "E-a1-2.json").read_text())
        self.assertEqual(kept["words"]["text"], "Dana from payments did too.")  # only part of the words: not a copy

    def test_A2_a_place_redact_cannot_change_is_named(self):
        origin = {"type": "file", "path": f"/notes/{P.GIVEN}", "read": "raw"}
        P.write_json(self.unit / "sources" / "S-a1-9.json", R.record(R.SOURCE, id="S-a1-9", origin=origin, by=R.COORD))
        (self.unit / "notes.txt").write_text(f"call: {P.GIVEN}\n")
        with (self.unit / "conversation.jsonl").open("a") as log:
            log.write('{"type": "note", "text": "' + P.GIVEN + "\n")  # a line cut off part way
        self.ask_on_the_page()
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        tail = done.stdout[done.stdout.index("still hold the words") :]
        for place in ("sources/S-a1-9.json", "origin.path", "notes.txt", "conversation.jsonl:2"):
            self.assertIn(place, tail)
        self.assertIn(P.GIVEN, (self.unit / "notes.txt").read_text())  # a file redact did not write is not changed

    def test_A2_the_fields_that_may_name_the_person_are_named(self):
        self.ask_on_the_page(evidence=PAGE)
        done = self.redact(evidence=PAGE)
        self.assertEqual(done.returncode, 0, done.stderr)
        tail = done.stdout[done.stdout.index("may still name the person") :]
        self.assertIn("sources/S-coord-2.json: title, said_by_role", tail)
        self.assertNotIn("Dana", done.stdout)

    def test_A2_words_in_a_leftover_draft_outside_the_block_are_removed(self):
        self.brief_final()
        (self.unit / "brief" / "v2.md").write_text(f"# Brief v2\n\nWhy: {P.GIVEN}\n")
        self.ask_on_the_page()
        self.assertEqual(self.redact().returncode, 0)
        self.assertEqual((self.unit / "brief" / "v2.md").read_text(), "# Brief v2\n\nWhy: [removed].\n")

    def test_A2_a_stop_after_each_place_still_removes_every_copy_on_the_rerun(self):
        def start():
            (problem, behaviour) = lines_of(self.unit / "items.jsonl")
            self.lines("items.jsonl", [{**problem, "text": P.EVENT_TEXT}, behaviour])
            self.brief_final()
            with (self.unit / "conversation.jsonl").open("a") as log:
                reply = {"type": "reply", "at": R.AT, "by": R.COORD, "id": "p1", "to": "a1", "text": P.EVENT_TEXT}
                log.write(json.dumps(reply) + "\n")
            self.ask_on_the_page(evidence=PAGE)

        start()
        places = []
        with mock.patch.object(brief, "_after_place", places.append):
            clean = self.redact(evidence=PAGE)
        files = P.files_under(self.unit)
        self.assertNotIn(P.EVENT_TEXT.rstrip("."), self.everything())
        for number, place in enumerate(places):
            with self.subTest(place=place):
                self.setUp()
                start()
                left = [number]

                def killed(_, left=left):
                    if left[0] == 0:
                        raise KeyboardInterrupt
                    left[0] -= 1

                with mock.patch.object(brief, "_after_place", killed):
                    self.assertEqual(self.redact(evidence=PAGE).returncode, 130)
                self.assertNotIn(P.EVENT_TEXT, (self.unit / brief.STATE).read_text())
                rerun = self.redact(evidence=PAGE)
                self.assertEqual((rerun.returncode, rerun.stdout), (0, clean.stdout), rerun.stderr)
                self.assertEqual(P.files_under(self.unit), files)


class AddedAfterAStop(Fixture):
    """D14: a rerun searches again, so a record added after the stop loses the words too."""

    def start(self):
        self.setUp()
        (problem, behaviour) = lines_of(self.unit / "items.jsonl")
        P.write_lines(self.unit / "items.jsonl", [{**problem, "text": P.GIVEN}, behaviour])
        self.brief_final()
        self.ask_on_the_page()

    def places(self):
        self.start()
        found = []
        with mock.patch.object(brief, "_after_place", found.append):
            self.assertEqual(self.redact().returncode, 0)
        return found

    def stopped_at(self, number):
        self.start()
        left = [number]

        def killed(_):
            if left[0] == 0:
                raise KeyboardInterrupt
            left[0] -= 1

        with mock.patch.object(brief, "_after_place", killed):
            self.assertEqual(self.redact().returncode, 130)

    def add(self, text):
        (first, *rest) = lines_of(self.unit / "items.jsonl")
        P.write_lines(self.unit / "items.jsonl", [first, *rest, {**first, "id": "P9", "text": text}])
        with (self.unit / "conversation.jsonl").open("a") as log:
            log.write(json.dumps({"type": "note", "at": R.AT, "by": "user", "id": "n9", "text": text, "to": None}))
            log.write("\n")

    def test_D14_a_record_added_after_any_stop_loses_the_words_or_is_named(self):
        places = self.places()
        self.assertIn("copies:items.jsonl", places)
        last = places.index(f"evidence:{CHAT}")
        for number, place in enumerate(places):
            with self.subTest(place=place):
                self.stopped_at(number)
                self.add(f"They said: {P.GIVEN}")
                done = self.redact()
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertFalse((self.unit / brief.STATE).exists())
                if number < last:
                    self.assertNotIn(P.GIVEN, self.everything())
                    self.assertIn("items.jsonl:3: replaced the words", done.stdout)
                if number >= places.index("source:S-coord-1"):  # some of the words may be gone: say what to look in
                    tail = done.stdout[done.stdout.index("still hold the words") :]
                    self.assertIn("- items.jsonl: ", tail)
                    self.assertIn("- conversation.jsonl: ", tail)
                self.assertEqual(self.verb("check").returncode, 0)

    def test_D14_a_second_stop_keeps_what_the_first_rerun_found(self):
        last = self.places().index(f"evidence:{CHAT}")
        self.stopped_at(last)
        self.add(f"They said: {P.GIVEN}")
        with mock.patch.object(brief, "_after_place", mock.Mock(side_effect=KeyboardInterrupt)):
            self.assertEqual(self.redact().returncode, 130)
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- items.jsonl: ", done.stdout)

    def test_D20_a_rerun_names_the_file_it_stopped_in_when_that_changed(self):
        self.start()
        write = brief._write_state

        def stops(unit, state):
            write(unit, state)
            if any(step["do"] == "source" and "lines" in step for step in state["steps"]):
                raise KeyboardInterrupt  # before the source is written

        with mock.patch.object(brief, "_write_state", stops):
            self.assertEqual(self.redact().returncode, 130)
        path = self.unit / "sources" / "S-coord-1.json"
        path.write_text(path.read_text())
        self.assertIn("- sources/S-coord-1.json: it changed after", self.redact().stdout)

    def test_D20_a_rerun_names_any_file_added_once_the_words_were_erased(self):
        self.start()
        write = brief._write_state

        def stops(unit, state):
            write(unit, state)
            if any(step["do"] == "source" and "lines" in step for step in state["steps"]):
                raise KeyboardInterrupt

        with mock.patch.object(brief, "_write_state", stops):
            self.assertEqual(self.redact().returncode, 130)
        (self.unit / "notes.md").write_text("written in between")
        self.assertIn("- notes.md: it changed after", self.redact().stdout)

    def test_D14_a_correction_added_after_a_stop_is_redacted_too(self):
        self.stopped_at(0)
        path = self.unit / "evidence" / f"{CHAT}.json"
        record = json.loads(path.read_text())
        fixed = {**record, "id": "E-coord-9", "corrects": CHAT, "words": {"type": "quote", "text": "We lost ten days."}}
        P.write_json(self.unit / "evidence" / "E-coord-9.json", fixed)
        done = self.redact()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("We lost ten days.", self.everything())


class AfterAPlainRemoval(Fixture):
    def test_A3_the_command_the_warning_names_clears_it(self):
        self.brief_final()
        with (self.unit / "conversation.jsonl").open("a") as log:
            log.write(json.dumps(R.event("remove", id="m1", record="E-a1-1")) + "\n")
        label = str(self.unit.relative_to(self.root))
        patch = json.dumps({"status": "removed", "reason": "the user asked: remove m1"})
        self.assertEqual(R.run(self.root, "set", label, "E-a1-1", "--by", R.COORD, stdin=patch).returncode, 0)
        warned = self.verb("check").stderr
        command = f"better.pyz redact {label} E-a1-1 --request m1"
        self.assertIn(command, warned)
        done = R.run(self.root, *command.split()[1:])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("still holds the block", self.verb("check").stderr)

    def test_A3_a_remove_event_of_other_evidence_is_no_request(self):
        with (self.unit / "conversation.jsonl").open("a") as log:
            log.write(json.dumps(R.event("remove", id="m1", record=PAGE)) + "\n")
        self.assertEqual(self.redact(request="m1").returncode, 1)


class BriefWhileRedacting(Fixture):
    def test_A4_brief_refuses_while_a_redact_is_unfinished_and_names_the_command(self):
        self.ask_on_the_page()
        with mock.patch.object(brief, "_after_place", mock.Mock(side_effect=KeyboardInterrupt)):
            self.assertEqual(self.redact().returncode, 130)
        before = P.files_under(self.unit)
        refused = self.verb("brief", "v1")
        self.assertEqual(refused.returncode, 1)
        self.assertIn(f"redact {self.unit.relative_to(self.root)} {CHAT} --request d1", refused.stderr)
        self.assertEqual(P.files_under(self.unit), before)
        self.assertEqual(self.redact().returncode, 0)
        self.assertNotIn(
            "partly done", self.verb("brief", "v1").stderr
        )  # now it asks for a change: P1 cites the evidence
        self.assertNotIn(P.GIVEN, self.everything())


if __name__ == "__main__":
    unittest.main()
