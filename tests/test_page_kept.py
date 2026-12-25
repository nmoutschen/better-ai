"""What a polled page asks for again and again is worked out once, until a file of the unit changes."""

import dataclasses
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import code_records as C  # noqa: E402

from better_ai import page, paths, resources, schema  # noqa: E402
from better_ai.code import SKILL, activity, dashboard  # noqa: E402
from better_ai.discover import pagespec  # noqa: E402
from better_ai.research import board  # noqa: E402

NAME = "logs/builder-t1.jsonl"


class KeptTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(dashboard.ASKED.clear)
        self.folder = C.change(Path(tmp.name))
        C.write(self.folder, NAME, [{"n": 1}])
        self.unit = paths.resolve_unit(str(self.folder), SKILL)
        self.made = 0

    def work(self):
        self.made += 1
        return self.made

    def test_the_work_is_done_again_only_when_a_file_changes(self):
        kept = page.Kept(self.unit, self.work)
        self.assertEqual([kept.get(), kept.get()], [1, 1])
        file = self.folder / NAME

        def same_size_same_time():  # a file replaced, as the commands do: only its inode tells
            new, stat = self.folder.parent / "new", file.stat()
            new.write_bytes(file.read_bytes())
            os.utime(new, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            os.replace(new, file)

        changes = [
            lambda: C.write(self.folder, NAME, [{"n": 1}, {"n": 2}]),
            lambda: C.write(self.folder, "evidence/new.json", [{}], as_json=True),
            lambda: (self.folder / "evidence/new.json").unlink(),
            same_size_same_time,
        ]
        for n, change in enumerate(changes, 2):
            change()
            self.assertEqual([kept.get(), kept.get()], [n, n])

    def test_the_files_the_server_and_wait_write_for_themselves_change_nothing(self):
        kept = page.Kept(self.unit, self.work)
        kept.get()
        for name in (page.SEEN, page.ADDRESS, page.TOKEN):
            (self.folder / name).write_text("x")
        self.assertEqual(kept.get(), 1)

    def test_it_is_done_again_after_a_while_and_after_a_failure(self):
        kept = page.Kept(self.unit, self.work)
        kept.get()
        with mock.patch.object(time, "monotonic", return_value=time.monotonic() + page.KEEP + 1):
            self.assertEqual(kept.get(), 2)
        broken = page.Kept(self.unit, mock.Mock(side_effect=[ValueError("bug"), "data"]))
        with self.assertRaises(ValueError):
            broken.get()
        self.assertEqual(broken.get(), "data")

    def test_a_file_written_during_the_work_is_seen_next_time(self):
        def work():
            if self.work() == 1:
                C.write(self.folder, NAME, [{"n": 1}, {"n": 2}])
            return self.made

        kept = page.Kept(self.unit, work)
        self.assertEqual([kept.get(), kept.get(), kept.get()], [1, 2, 2])

    def test_a_folder_that_cannot_be_listed_and_a_link_to_itself_do_not_fail(self):
        (self.folder / "loop").symlink_to("loop")
        real = os.scandir

        def scandir(path):
            if str(path).endswith("closed"):
                raise PermissionError(path)
            return real(path)

        (self.folder / "closed").mkdir()
        with mock.patch.object(os, "scandir", scandir):
            self.assertIn(str(self.unit.path / NAME), page.unit_files(self.unit.path))

    def test_requests_at_the_same_time_share_one_result(self):
        kept = page.Kept(self.unit, lambda: (time.sleep(0.05), self.work())[1])
        threads = [threading.Thread(target=kept.get) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(self.made, 1)

    def test_only_the_pages_that_poll_and_read_their_unit_alone_keep_their_data(self):
        self.assertTrue(dashboard.SPEC.keep_data and pagespec.SPEC.keep_data)
        self.assertFalse(board.SPEC.keep_data)  # its scan already reads only what changed

    def test_a_server_keeps_the_data_only_for_a_spec_that_says_so_and_always_the_count(self):
        for keeps, loads in ((True, 1), (False, 3)):
            with self.subTest(keep_data=keeps):
                self.made = 0
                spec = dataclasses.replace(dashboard.SPEC, keep_data=keeps, load=lambda unit: {"made": self.work()})
                info = resources.BuildInfo(SKILL, "code", "source", resources.cutoff())
                conv = page.Conversation(self.unit, spec, page.load_docs(SKILL))
                server = page.make_server(self.unit, spec, conv, info)
                self.addCleanup(server.server_close)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                self.addCleanup(server.shutdown)
                address = f"http://127.0.0.1:{server.server_address[1]}"

                def get(path, address=address, token=server.token):
                    asked = urllib.request.Request(address + path, headers={page.TOKEN_HEADER: token})  # noqa: S310
                    with urllib.request.urlopen(asked, timeout=30) as answer:  # noqa: S310
                        return json.loads(answer.read())

                with mock.patch.object(page, "old_format_count", return_value=4) as counted:
                    self.assertEqual([get("/old") for _ in range(3)], [4, 4, 4])
                self.assertEqual(counted.call_count, 1)
                self.assertEqual([get("/data")["made"] for _ in range(3)][-1], loads)
                C.write(self.folder, NAME, [{"keeps": keeps}])
                self.assertEqual(get("/data")["made"], loads + 1)


class Git(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(dashboard.ASKED.clear)
        self.unit, self.other = (
            paths.resolve_unit(str(C.change(Path(tmp.name) / name)), SKILL) for name in ("one", "two")
        )

    def test_git_is_asked_again_for_a_new_branch_or_after_a_while(self):
        agents = [{"branch": "t1", "at": C.AT}]
        with (
            mock.patch.object(activity, "worktrees", return_value={}),
            mock.patch.object(activity, "branch_activity", return_value={"commits": 1}) as asked,
        ):
            for _ in range(3):
                self.assertEqual(dashboard.git_activity(self.unit, agents), {"t1": {"commits": 1}})
            self.assertEqual(asked.call_count, 1)
            both = [*agents, {"branch": "t2", "at": C.AT}]
            self.assertEqual(set(dashboard.git_activity(self.unit, both)), {"t1", "t2"})
            self.assertEqual(asked.call_count, 3)
            with mock.patch.object(time, "monotonic", return_value=time.monotonic() + page.KEEP + 1):
                dashboard.git_activity(self.unit, both)
            self.assertEqual(asked.call_count, 5)
            dashboard.git_activity(self.unit, agents)
            dashboard.git_activity(self.other, agents)  # another unit, the same branch and time
            self.assertEqual(asked.call_count, 7)
            dashboard.git_activity(self.other, [{"branch": "t1", "at": "2026-11-20T10:00:00Z"}])  # an earlier card
            self.assertEqual(asked.call_count, 8)


class Render(unittest.TestCase):
    def test_a_rendered_board_is_checked_once(self):
        import test_board_formats as B

        with tempfile.TemporaryDirectory() as d:
            unit = B.unit(B.unit_folder(d))
            board.load(unit)
            with mock.patch.object(schema, "check_paths", side_effect=AssertionError("checked the board again")):
                page.with_old_note(unit, page.OLD_NOTE)


if __name__ == "__main__":
    unittest.main()
