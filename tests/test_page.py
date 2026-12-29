"""The page server's life and what it promises the agent: when `serve` ends, one server for each unit, a log that got
shorter, long text, and work that is not done twice. The page under test is the fixture of test_page_shell.py."""

import http.client
import http.server
import io
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import test_board_formats as B  # noqa: E402
import test_page_shell as shell  # noqa: E402

from better_ai import cli, page, resources, schema  # noqa: E402
from better_ai.discover import brief  # noqa: E402
from better_ai.page import conversation as page_conversation  # noqa: E402
from better_ai.page import server as page_server  # noqa: E402
from better_ai.research import board  # noqa: E402

NOTE = {"type": "note", "by": "user", "id": "m1", "text": "a", "to": None}


class Fixture(shell.Fixture):
    def until(self, true, seconds=15):
        """Wait for a condition; whether it came true."""
        deadline = time.monotonic() + seconds
        while not true():
            if time.monotonic() > deadline:
                return False
            time.sleep(0.02)
        return True

    def start(self, *flags):
        """`serve` on a thread, until its address file is new; returns (thread, results, stdout, stderr)."""
        result, out, err = [], io.StringIO(), io.StringIO()
        address = self.unit_dir / ".server"
        before = address.read_text() if address.exists() else ""

        def go():
            args = cli._parser(cli.load(resources.build_info()), resources.build_info()).parse_args(
                ["serve", self.unit_arg, *flags]
            )
            run = cli.Run(cli.load(resources.build_info()), resources.build_info(), stdout=out, stderr=err)
            result.append(page.serve(args, run))

        thread = threading.Thread(target=go, daemon=True)
        thread.start()
        self.assertTrue(
            self.until(lambda: result or (address.exists() and address.read_text() not in ("", before))),
            "serve did not start",
        )
        return thread, result, out, err

    def stoppable(self, **more):
        """A page whose unit stops when the returned flag is set, so a test ends its server."""
        flag = threading.Event()
        shell.pages.PAGES["code-better"] = shell.fixture_spec(stopped=lambda unit: flag.is_set(), **more)
        self.addCleanup(flag.set)
        return flag

    def host(self):
        host = (self.unit_dir / ".server").read_text().removeprefix("http://").rstrip("/")
        self.tokens[host] = (self.unit_dir / ".server-token").read_text()
        return host


class LifeTest(Fixture):
    def test_serve_ends_when_its_folder_is_gone_in_a_skill_whose_units_never_stop_S5_S66(self):
        thread, result, out, _ = self.start()
        shutil.rmtree(self.unit_dir)
        thread.join(10)
        self.assertEqual(result, [0])
        self.assertIn("folder is gone", out.getvalue())

    def test_a_wait_on_a_folder_that_goes_away_is_refused_and_is_no_bug_S5(self):
        self.start()
        removing = threading.Timer(0.5, shutil.rmtree, [self.unit_dir])
        removing.start()
        self.addCleanup(removing.join)
        code, _, err = self.cli("wait", self.unit_arg, "--timeout", "20")
        self.assertEqual(code, 1, err)
        self.assertIn("folder is gone", err)
        self.assertNotIn("bug in better.pyz", err)

    def test_serve_ends_after_a_bounded_time_with_no_page_and_no_wait_S5(self):
        with mock.patch.object(page_server, "IDLE", 0.3):
            thread, result, out, _ = self.start()
            thread.join(10)
        self.assertEqual(result, [0])
        self.assertIn("connected for an hour", out.getvalue())
        self.assertIn("run serve", out.getvalue())
        self.assertFalse((self.unit_dir / ".server").exists())

    def test_the_bound_is_one_hour_S5(self):
        self.assertEqual(page.IDLE, 60 * 60)

    def test_a_page_or_a_wait_keeps_the_server_for_as_long_as_it_is_there_S5(self):
        """One request that lasts longer than the limit, as the page's stream and `wait` make them."""
        for path in ("/events?after=0", "/wait?after=0&seconds=2"):
            with self.subTest(path), mock.patch.object(page_server, "IDLE", 1):
                thread, result, *_ = self.start()
                host = self.host()
                reader = threading.Thread(target=self.get, args=(host, path), daemon=True)
                reader.start()
                thread.join(1.6)
                self.assertTrue(thread.is_alive())
                self.seed(NOTE)  # the request ends, and nobody asks again
                thread.join(10)
                self.assertEqual(result, [0])
                (self.unit_dir / "conversation.jsonl").unlink()

    def test_the_limit_ends_a_server_whose_ticks_fail_too_S5(self):
        shell.pages.PAGES["code-better"] = shell.fixture_spec(tick=mock.Mock(side_effect=ValueError("broken")))
        with mock.patch.object(page_server, "IDLE", 0.3):
            thread, result, *_ = self.start()
            thread.join(10)
        self.assertEqual(result, [0])

    def test_a_failure_of_every_tick_is_printed_once_and_another_one_too_S66(self):
        ticks, message = [], ["broken"]

        def tick(unit, conv):
            ticks.append(1)
            raise ValueError(message[0])

        shell.pages.PAGES["code-better"] = shell.fixture_spec(tick=tick)
        *_, err = self.start()
        self.addCleanup(shutil.rmtree, self.unit_dir)
        self.assertTrue(self.until(lambda: len(ticks) >= 4))
        message[0] = "worse"
        seen = len(ticks)
        self.assertTrue(self.until(lambda: len(ticks) >= seen + 4))
        failures = [line for line in err.getvalue().splitlines() if "tick failed" in line]
        self.assertEqual(
            failures,
            ["page server: tick failed: ValueError: broken", "page server: tick failed: ValueError: worse"],
        )


class OneServerTest(Fixture):
    def test_a_second_serve_gives_the_running_address_and_leaves_it_alone_S13(self):
        stop = self.stoppable()
        first, *_ = self.start("--linger", "0")
        address, token = ((self.unit_dir / n).read_text() for n in (".server", ".server-token"))
        with mock.patch.object(page_server.webbrowser, "open", return_value=True) as opened:
            second, result, out, _ = self.start("--open")
            second.join(5)
        self.assertEqual(result, [0])
        self.assertIn("already served", out.getvalue())
        self.assertTrue(out.getvalue().strip().endswith(f"{address}#t={token}"), out.getvalue())
        opened.assert_called_once_with(f"{address}#t={token}")
        self.assertEqual((self.unit_dir / ".server").read_text(), address)
        self.assertTrue(first.is_alive())
        stop.set()
        first.join(10)
        self.assertFalse((self.unit_dir / ".server").exists())

    def test_a_server_that_ends_leaves_the_address_and_token_another_one_wrote_S13(self):
        stop = self.stoppable()
        first, *_ = self.start("--linger", "0")
        _, host = self.serve()  # another server, published over the first
        stop.set()
        first.join(10)
        self.assertFalse(first.is_alive())
        self.assertEqual((self.unit_dir / ".server").read_text(), f"http://{host}/")
        self.assertEqual((self.unit_dir / ".server-token").read_text(), self.tokens[host])
        stop.clear()
        self.assertEqual(self.cli("wait", self.unit_arg, "--timeout", "1")[0], 3)  # served: only no action yet

    def other_unit_on_the_address(self):
        """This unit's files as a killed server left them, on a port that another unit's server took since."""
        self.serve()
        token = (self.unit_dir / ".server-token").read_text()
        ours, ours_arg = self.unit_dir, self.unit_arg
        self.unit_dir = self.root / ".code" / "other"
        self.unit_dir.mkdir()
        (self.unit_dir / "code.json").write_text("{}\n")
        self.unit_arg = str(self.unit_dir)
        self.serve()
        address = (self.unit_dir / ".server").read_text()
        self.unit_dir, self.unit_arg = ours, ours_arg
        (ours / ".server").write_text(address)
        (ours / ".server-token").write_text(token)

    def test_a_server_of_another_unit_on_the_address_does_not_serve_this_one_S26(self):
        self.other_unit_on_the_address()
        code, out, err = self.cli("reply", self.unit_arg, stdin="Built it.")
        self.assertEqual(code, 0, err)
        self.assertIn("Reply saved; the page shows it when served.", out)
        self.assertIsNone(brief._server_answering(self.unit()))

    def stale_address(self, handler):
        """This unit's files as a killed server left them, on a port that another program took since."""
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": page.POLL}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        (self.unit_dir / ".server").write_text(f"http://127.0.0.1:{server.server_address[1]}/")
        (self.unit_dir / ".server-token").write_text("stale")

    def test_a_program_that_answers_200_to_everything_does_not_serve_the_unit_S26(self):
        for body in (b"<html>app</html>", b"true", b"{}"):

            class Anything(http.server.BaseHTTPRequestHandler):
                def do_GET(self, body=body):
                    self.rfile.read(int(self.headers.get("Content-Length") or 0))
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

                do_POST = do_GET

                def log_message(self, *args):
                    pass

            with self.subTest(body):
                self.stale_address(Anything)
                self.assertIsNone(page.served(self.unit()))

        class Html(Anything):
            def do_GET(self):
                Anything.do_GET(self, b"<html>app</html>")

        self.stale_address(Html)
        (self.unit_dir / ".server-token").unlink()  # as a server from before the token left them
        self.assertIsNone(page.served(self.unit()))
        stop = self.stoppable()
        thread, *_ = self.start("--linger", "0")  # so the unit can be served
        stop.set()
        thread.join(10)

    def test_a_server_that_ignores_the_token_does_not_serve_the_unit_S26(self):
        """Another unit's server: of the released version, which checks no token at /listening, and of one from before
        the token, which checks none at all."""
        real = page.Handler.do_GET

        def released(handler):
            return handler.send_json(True) if handler.path == "/listening" else real(handler)

        with mock.patch.object(page.Handler, "do_GET", released):
            self.other_unit_on_the_address()
            self.assertIsNone(page.served(self.unit()))
            (self.unit_dir / ".server").unlink()
            _, host = self.serve()  # and a released server of this unit's own is found
            self.assertEqual(page.served(self.unit()), f"http://{host}/")
            with mock.patch.object(page.Handler, "has_token", lambda handler: True):
                self.assertIsNone(page.served(self.unit()))

    def test_of_two_serves_started_at_once_one_runs_and_the_other_gives_its_address_S13(self):
        self.stoppable()
        both, real = threading.Barrier(2), page_server._check_unit

        def together(*args):
            old = real(*args)
            both.wait(10)  # both have checked their records, and look for a server at the same moment
            return old

        runs = []
        with mock.patch.object(page_server, "_check_unit", together):
            starting = [threading.Thread(target=lambda: runs.append(self.start())) for _ in range(2)]
            for thread in starting:
                thread.start()
            for thread in starting:
                thread.join(20)
        self.assertEqual(len(runs), 2)
        self.assertTrue(self.until(lambda: any(result for _, result, *_ in runs), 5), "both run")
        self.assertEqual(sorted(thread.is_alive() for thread, *_ in runs), [False, True])
        (said,) = [out.getvalue() for thread, _, out, _ in runs if not thread.is_alive()]
        self.assertIn((self.unit_dir / ".server").read_text(), said)

    def test_a_serve_stopped_while_it_writes_its_address_leaves_no_file_S13(self):
        real = page_server.paths.write_state

        def stopped(unit, name, *args):
            real(unit, name, *args)
            if name == page.ADDRESS:
                raise KeyboardInterrupt

        with mock.patch.object(page_server.paths, "write_state", stopped):
            self.assertEqual(self.cli("serve", self.unit_arg)[0], 0)
        self.assertFalse((self.unit_dir / ".server").exists())
        self.assertFalse((self.unit_dir / ".server-token").exists())

    def test_a_second_serve_says_how_to_stop_the_one_that_runs_S13(self):
        self.stoppable()
        self.start()
        said = self.cli("serve", self.unit_arg)[1]
        self.assertIn("run serve again", said)
        self.assertIn(f"stop process {os.getpid()}" if shutil.which("lsof") else "stop that serve", said)
        with mock.patch.object(page_server, "server_pid", return_value=None):
            self.assertIn("stop that serve", self.cli("serve", self.unit_arg)[1])

    @unittest.skipUnless(shutil.which("lsof"), "lsof is not installed")
    def test_a_program_that_listens_on_every_address_is_not_named_as_the_page_S13(self):
        with socket.socket() as other:
            other.bind(("0.0.0.0", 0))
            other.listen()
            self.assertIsNone(page.server_pid(f"http://127.0.0.1:{other.getsockname()[1]}/"))

    def test_whether_a_unit_is_served_is_a_function_of_the_unit_alone_S109(self):
        self.assertIsNone(page.served(self.unit()))
        _, host = self.serve()
        self.assertEqual(page.served(self.unit()), f"http://{host}/")
        self.assertIn("Reply shown in the page.", self.cli("reply", self.unit_arg, stdin="Built it.")[1])
        self.assertIn("the page server answers", brief._server_answering(self.unit()))
        for text in ("not an address", "http://127.0.0.1:1/"):
            (self.unit_dir / ".server").write_text(text)
            self.assertIsNone(page.served(self.unit()))


class ShorterLogTest(Fixture):
    def shorter(self):
        self.seed(NOTE)
        (self.unit_dir / ".conversation-seen").write_text("5")

    def test_wait_shows_what_a_log_shorter_than_its_place_holds_S25(self):
        self.serve()
        self.shorter()
        code, out, err = self.cli("wait", self.unit_arg, "--timeout", "3")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["id"], "m1")
        self.assertEqual((self.unit_dir / ".conversation-seen").read_text(), "1")

    def test_a_wait_on_an_emptied_log_saves_the_new_place_S25(self):
        self.serve()
        (self.unit_dir / ".conversation-seen").write_text("5")
        self.assertEqual(self.cli("wait", self.unit_arg, "--timeout", "1")[0], 3)
        self.assertEqual((self.unit_dir / ".conversation-seen").read_text(), "0")

    def test_serve_resets_the_place_so_the_log_cannot_grow_past_it_unseen_S25(self):
        self.shorter()
        self.start()
        self.addCleanup(shutil.rmtree, self.unit_dir)
        self.assertTrue(self.until(lambda: (self.unit_dir / ".conversation-seen").read_text() == "0"))

    def test_the_stream_answers_at_once_that_the_log_is_shorter_S25(self):
        """The page tells by a `total` under its `after` that its events are no longer the log's."""
        _, host = self.serve()
        self.seed(NOTE)
        started = time.monotonic()
        status, body = self.get(host, "/events?after=5")
        self.assertEqual((status, json.loads(body)["total"]), (200, 1))
        self.assertLess(time.monotonic() - started, 5)


class LongTextTest(Fixture):
    def test_a_long_note_and_a_long_reply_are_saved_whole_S6(self):
        _, host = self.serve()
        words = "x" * 150_000 + "end"
        self.assertEqual(self.rpc(host, "note", {"id": "m1", "text": words, "to": None})["result"], "saved")
        self.assertEqual(self.log()[-1]["text"], words)
        self.assertEqual(json.loads(self.cli("pending", self.unit_arg)[1].splitlines()[0])["text"], words)
        (self.unit_dir / ".conversation-seen").write_text("0")
        out = self.cli("wait", self.unit_arg, "--timeout", "10")[1]
        self.assertEqual(json.loads(out.splitlines()[-1])["text"], words)
        self.assertEqual(self.cli("reply", self.unit_arg, stdin=words)[0], 0)
        self.assertEqual(self.log()[-2]["text"], words)

    def test_long_lists_long_keys_and_deep_values_are_saved_whole_S6(self):
        _, host = self.serve()
        on = {"ids": list(range(60)), "k" * 200: 1, "a": {"b": {"c": {"d": {"e": ["f"]}}}}}
        on |= {f"key{n}": n for n in range(60)}
        answer = self.rpc(host, "comment", {"id": "c1", "n": 1, "text": "a", "on": on})
        self.assertEqual(answer.get("result"), "saved", answer)
        self.assertEqual(self.log()[-1]["on"], on)

    def test_what_is_over_the_limit_is_refused_with_the_limit_and_not_saved_S6(self):
        _, host = self.serve()
        words = "x" * (page.MAX_BODY + 1)
        # Larger than the socket's buffers too: the answer must reach a page that is still sending.
        for text in (words, words * 20):
            message = self.rpc(host, "note", {"id": "m1", "text": text, "to": None})["error"]["message"]
            self.assertIn("200,000", message)
        for argv in (("reply", self.unit_arg), ("status", self.unit_arg, "accepted", "m1", "--text")):
            code, _, err = self.cli(*argv, stdin=words)
            self.assertEqual(code, 1)
            self.assertIn("200,000", err)
        self.assertEqual(self.log(), [])

    def test_a_value_the_log_could_not_be_read_back_from_is_refused_S6(self):
        _, host = self.serve()
        deep = "end"
        for _ in range(schema.MAX_DEPTH + 1):
            deep = [deep]
        for on in ({"x": deep}, {"x": float("nan")}):
            answer = self.rpc(host, "comment", {"id": "c1", "n": 1, "text": "a", "on": on})
            self.assertIn("error", answer)
        self.assertEqual(self.log(), [])


class ListeningTest(Fixture):
    def test_the_page_says_nobody_is_watching_within_the_gap_after_a_wait_is_gone_S65(self):
        with mock.patch.object(page_conversation, "LISTEN_GAP", 0.5):
            _, host = self.serve()
            asking = http.client.HTTPConnection(host, timeout=30)
            asking.request("GET", "/wait?after=0&seconds=25", headers=self.with_token(host, {"Host": host}))
            self.assertTrue(self.until(lambda: self.conv.listening()))
            time.sleep(0.8)  # longer than the gap: a `wait` that is still there counts
            self.assertTrue(self.conv.listening())
            asking.close()  # the agent's harness ended its `wait`
            self.assertTrue(self.until(lambda: not self.conv.listening(), 3))


class OnceTest(Fixture):
    def test_the_old_format_count_is_kept_until_a_file_changes_S82(self):
        _, host = self.serve()
        with mock.patch.object(page_server, "old_format_count", return_value=4) as counted:
            self.get(host, "/old")
            with mock.patch.object(time, "monotonic", return_value=time.monotonic() + 100 * page.KEEP):
                self.assertEqual(json.loads(self.get(host, "/old")[1]), 4)
            self.assertEqual(counted.call_count, 1)
            self.seed(NOTE)
            self.get(host, "/old")
            self.assertEqual(counted.call_count, 2)

    def test_serve_checks_the_unit_once_for_its_warnings_and_the_count_S79(self):
        real, checked = schema.check_paths, []
        with mock.patch.object(schema, "check_paths", lambda *a, **k: checked.append(1) or real(*a, **k)):
            self.start()
            self.addCleanup(shutil.rmtree, self.unit_dir)
            self.get(self.host(), "/old")
        self.assertEqual(len(checked), 1)

    def test_each_agents_last_word_is_found_and_no_record_is_read_once_per_agent_S78(self):
        reads = []

        class Counted(dict):
            def get(self, key, default=None):
                reads.append(key)
                return super().get(key, default)

        said = [
            ("w1", "2026-11-21T10:00:00Z"),
            ("w2", "2026-11-21T09:00:00Z"),
            ("w1", "2026-11-21T11:00:00Z"),
            ("w1", "2026-11-21T10:30:00Z"),
            ("w1", "soon"),
            ("w9", "2026-11-21T12:00:00Z"),
            (["w1"], "2026-11-21T12:00:00Z"),
            ("w3", None),
        ]
        records = [*(Counted(by=by, at=at) for by, at in said), "not a record"]
        found = page.last_words(records, ["w1", "w2", "w3"])
        self.assertEqual(found, {"w1": "2026-11-21T11:00:00Z", "w2": "2026-11-21T09:00:00Z", "w3": None})
        few = len(reads)
        page.last_words(records, ["w1", "w2", "w3", *(f"x{n}" for n in range(50))])
        self.assertEqual(len(reads), 2 * few)


class BoardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = B.unit_folder(tmp.name)
        for target in (mock.patch.object(page_server, "TICK", 0.05), mock.patch.object(schema, "PAUSE", 0)):
            target.start()
            self.addCleanup(target.stop)
        self.addCleanup(board.SCANS.clear)
        B.support(self.folder)
        B.write_entry(self.folder, B.seeded("Q-w1-90", status="nonsense"))
        (self.folder / "claims").mkdir(exist_ok=True)
        (self.folder / "claims" / "C-w1-91.json").write_text("{not json")
        (self.folder / "claims" / "old.md").write_text("old")
        B.write_lines(self.folder, "conversation.jsonl", [{"type": "note", "by": "user", "id": "m1"}])

    def test_the_boards_warnings_are_those_of_a_check_and_each_file_is_checked_once_S79(self):
        unit = B.unit(self.folder)
        expected = {}  # the first message for each field of a line, as the board keeps them
        for e in schema.check_paths([self.folder], docs=B.DOCS):
            expected.setdefault((Path(e.file).name, e.line, e.field), e.message)
        self.assertGreater(len(expected), 2)
        read, real = [], schema.check_text
        with mock.patch.object(
            schema, "check_text", lambda path, *a, **k: read.append(Path(path).name) or real(path, *a, **k)
        ):
            err = io.StringIO()
            runner = B.serve_until_stopped(self.folder, err)
            deadline = time.monotonic() + 15
            while unit.path not in board.STARTED and time.monotonic() < deadline:
                time.sleep(0.02)
            shutil.rmtree(self.folder)
            runner.join(10)
        self.assertFalse(runner.is_alive())
        read = [n for n in read if n != "brief.json"]  # `stopped` reads the brief alone, every second
        self.assertEqual(sorted(read), sorted(set(read)))
        warnings = err.getvalue()
        for (file, line, field), message in expected.items():
            self.assertIn(f"{file}:{line}: {field}: {message}", warnings)


class ThreadRulesTest(unittest.TestCase):
    def test_the_rules_the_code_cites_are_in_a_tracked_file_S84(self):
        root = HERE.parent
        self.assertIn("docs/threads.md", page.threads.__doc__)
        self.assertIn("docs/threads.md", (root / "src" / "better_ai" / "page" / "page.js").read_text())
        text = (root / "docs" / "threads.md").read_text()
        for state in ("Your turn", "Agent's turn", "Done"):
            self.assertIn(state, text)


if __name__ == "__main__":
    unittest.main()
