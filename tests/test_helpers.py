"""The helpers of tests/better.py: `toplevel` answers what git does, and `Server` reports a server that does not start
and leaves none running, also when the test process is killed."""

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import better  # noqa: E402

from better_ai import paths  # noqa: E402

HEAD = '{"title": "t", "subtitle": "s"}'


def temporary(case: unittest.TestCase) -> Path:
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    return Path(os.path.realpath(tmp.name))


class Toplevel(unittest.TestCase):
    def test_it_answers_what_git_answers(self):
        root = temporary(self)
        repo, linked = root / "repo", root / "linked"

        def git(*args):
            identity = ("-c", "user.name=t", "-c", "user.email=t@t")
            subprocess.run(["git", "-C", str(repo), *identity, *args], check=True, env=paths.git_env())

        repo.mkdir()
        git("init", "-q")
        git("commit", "-q", "--allow-empty", "-m", "x")
        git("worktree", "add", "-q", str(linked))
        (repo / "a" / "empty" / ".git").mkdir(parents=True)  # not a repository: git looks further up
        (linked / "sub").mkdir()
        (root / "outside" / ".git").mkdir(parents=True)
        (root / "via").symlink_to(repo / "a")
        folders = [repo, repo / "a", repo / "a" / "empty", linked, linked / "sub", root, root / "outside", root / "via"]
        expected = [repo, repo, repo, linked, linked, None, None, repo]
        self.assertEqual([paths.git_toplevel(f) for f in folders], expected)
        self.assertEqual([better.toplevel(f) for f in folders], expected)


def answers(url: str) -> bool:
    try:
        urllib.request.urlopen(url, timeout=better.WAIT).close()
    except urllib.error.HTTPError:
        return True
    except OSError:
        return False
    return True


class Server(unittest.TestCase):
    def setUp(self):
        self.root = temporary(self)
        (self.root / ".git").mkdir()
        done = better.call("show-better", "create", ".show/deck", "--by", "t", stdin=HEAD, cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_server_that_does_not_start_fails_with_what_it_printed(self):
        with self.assertRaisesRegex(AssertionError, r"(?s)exit 1\).*no such unit"):
            better.Server("show-better", ".show/none", self.root)

    def test_stop_ends_it_and_keeps_what_it_printed(self):
        with better.Server("show-better", ".show/deck", self.root) as server:
            self.assertTrue(answers(server.url))
        self.assertIsNotNone(server.process.returncode)
        self.assertIn(f"{server.url}#t={server.token}", server.stdout())
        self.assertFalse((self.root / ".show" / "deck" / ".server").exists())

    def test_it_stops_when_the_test_process_is_killed(self):
        script = (
            "import sys, time; sys.path.insert(0, sys.argv[1]); import better; "
            "server = better.Server('show-better', '.show/deck', sys.argv[2]); "
            "print(server.url, flush=True); time.sleep(600)"
        )
        test = subprocess.Popen(
            [sys.executable, "-I", "-c", script, str(HERE), str(self.root)], stdout=subprocess.PIPE, text=True
        )
        self.addCleanup(test.stdout.close)
        url = test.stdout.readline().strip()
        self.assertTrue(answers(url))
        test.send_signal(signal.SIGKILL)
        test.wait()
        deadline = time.monotonic() + better.WAIT
        while (self.root / ".show" / "deck" / ".server").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertFalse((self.root / ".show" / "deck" / ".server").exists())
        self.assertFalse(answers(url))


if __name__ == "__main__":
    unittest.main()
