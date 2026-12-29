"""What the shared commands do when something outside them is wrong: an old Python, a folder that cannot be written, a
disk without locks, a reader that leaves early, another writer."""

import errno
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import better  # noqa: E402
import pyz  # noqa: E402
from better import SRC, run  # noqa: E402
from test_records import DECISION, TASK, Repo, call, lines_of  # noqa: E402

from better_ai import code, paths, records, schema  # noqa: E402

FAKED = "import runpy, sys; sys.version_info = (3, 9, 6, 'final', 0); runpy.run_path(sys.argv[1], run_name='__main__')"
VERSION_LINE = "better.pyz needs Python 3.10 or later, and this is Python 3.9.6. Run it with a newer python3."
APPLE = "/usr/bin/python3"


def old_python() -> str | None:
    """/usr/bin/python3 when it is older than 3.10, such as macOS's."""
    if not os.path.exists(APPLE):
        return None
    probe = [APPLE, "-c", "import sys; sys.exit(sys.version_info >= (3, 10))"]
    return APPLE if subprocess.run(probe, check=False, capture_output=True).returncode == 0 else None


class OldPython(unittest.TestCase):
    def test_s1_an_older_python_gets_one_line_naming_both_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            built = pyz.build_into(tmp)["code-better"]
            for target in (SRC / "better_ai" / "_entry.py", built):
                with self.subTest(target=target.name):
                    done = subprocess.run(
                        [sys.executable, "-I", "-c", FAKED, str(target)], capture_output=True, text=True, check=False
                    )
                    self.assertEqual((done.returncode, done.stdout, done.stderr), (2, "", VERSION_LINE + "\n"))

    @unittest.skipUnless(old_python(), "no Python older than 3.10 at /usr/bin/python3")
    def test_s1_every_command_of_a_built_pyz_says_so_on_a_real_old_python(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, built in pyz.build_into(tmp).items():
                for args in (("--help",), ("create", "x", "--by", "a")):
                    with self.subTest(skill=name, args=args):
                        done = subprocess.run(
                            [APPLE, str(built), *args], capture_output=True, text=True, cwd=tmp, check=False
                        )
                        self.assertEqual((done.returncode, len(done.stderr.splitlines())), (2, 1), done.stderr)
                        self.assertIn("needs Python 3.10 or later, and this is Python 3.9", done.stderr)


@unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "needs file permissions that bind")
class NoPermission(Repo):
    def shut(self, path, mode):
        old = stat.S_IMODE(path.stat().st_mode)
        path.chmod(mode)
        self.addCleanup(path.chmod, old)

    def refused(self, done, path):
        code, out, err = done
        self.assertEqual(code, 1, done)
        self.assertNotIn("bug in better.pyz", err)
        self.assertIn(str(path), out + err)
        self.assertIn("permission denied", (out + err).lower())

    def test_s21_create_in_a_folder_without_write_permission(self):
        folder = self.unit(".code")
        folder.mkdir()
        self.shut(folder, 0o555)
        done = call("code-better", "create", folder / "x", "--by", "c", stdin='{"goal": "g", "mode": "feature", '
                    '"design": {"type": "request", "text": "t"}}')  # fmt: skip
        self.refused(done, folder)
        self.assertIn("run the command again", done[2])

    def test_s21_add_to_a_unit_that_cannot_be_written_or_read(self):
        unit = self.code_change()
        self.shut(unit, 0o555)
        self.refused(call("code-better", "add", unit, "decision", "--by", "c", stdin=DECISION), unit)
        unit.chmod(0o755)
        call("code-better", "add", unit, "decision", "--by", "c", stdin=DECISION)
        self.shut(unit / "decisions.jsonl", 0o000)
        self.refused(
            call("code-better", "add", unit, "decision", "--by", "c", stdin=DECISION), unit / "decisions.jsonl"
        )

    def test_s21_a_unit_folder_that_cannot_be_entered(self):
        unit = self.code_change()
        self.shut(unit, 0o000)
        self.refused(call("code-better", "check", unit), unit)

    def test_s21_check_does_not_pass_over_a_folder_it_cannot_list(self):
        unit = self.code_change()
        self.shut(unit / "logs", 0o000)
        self.refused(call("code-better", "check", unit), unit / "logs")

    def test_s21_a_path_that_is_not_what_the_command_needs_is_refused(self):
        unit = self.code_change()
        (unit / "decisions.jsonl").mkdir()
        done = call("code-better", "add", unit, "decision", "--by", "c", stdin=DECISION)
        self.assertEqual(done[0], 1, done)
        self.assertNotIn("bug in better.pyz", done[2])
        self.assertIn("decisions.jsonl", done[2])
        self.assertNotIn("permissions", done[2])


class Disk(Repo):
    def test_s119_a_disk_without_lock_support_is_a_refusal_that_says_so(self):
        unit = self.code_change()
        for number in (errno.ENOTSUP, errno.ENOLCK, errno.EBADF):
            with self.subTest(errno.errorcode[number]):
                failure = OSError(number, os.strerror(number))
                with mock.patch.object(paths.fcntl, "flock", side_effect=failure):
                    done = call("code-better", "add", unit, "decision", "--by", "c", stdin=DECISION)
                self.assertEqual(done[0], 1, done)
                self.assertIn("does not support file locks", done[2])
                self.assertNotIn("bug in better.pyz", done[2])
                self.assertFalse((unit / "decisions.jsonl").exists())

    def test_s69_set_keeps_the_files_mode(self):
        unit = self.code_change()
        call("code-better", "add", unit, "decision", "--by", "c", stdin=DECISION)
        for name, ref in (("decisions.jsonl", "D1"), ("code.json", "code")):
            with self.subTest(name):
                (unit / name).chmod(0o600)
                field = {"asked": "other?"} if ref == "D1" else {"goal": "other"}
                done = call("code-better", "set", unit, ref, "--by", "coordinator", stdin=field)
                self.assertEqual(done[0], 0, done)
                self.assertIn("other", (unit / name).read_text())
                self.assertEqual(stat.S_IMODE((unit / name).stat().st_mode), 0o600)


class Roots(Repo):
    def test_s22_an_inherited_git_dir_does_not_move_the_repository_root(self):
        unit = self.code_change()
        env = {"GIT_DIR": str(self.repo / ".git"), "GIT_WORK_TREE": str(self.repo)}
        other = Path(self.repo).parent / "other"
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        for name, inherited in (("its own", env), ("another", {"GIT_DIR": str(other / ".git")})):
            with self.subTest(name):
                done = run("code-better", "check", str(unit), cwd=self.repo, env=inherited)
                self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout)

    def test_s68_a_root_typed_in_another_letter_case_is_the_same_folder(self):
        unit = self.code_change()
        typed = self.repo.parent / self.repo.name.upper()
        if not typed.is_dir() or typed.name == self.repo.name:
            self.skipTest("the file system tells letter cases apart")
        done = call("code-better", "check", typed / ".code" / "x")
        self.assertEqual(done[0], 0, done)
        self.assertEqual(paths.resolve_unit(str(typed / ".code" / "x"), code.SKILL).path, unit)


class ClosedReader(Repo):
    def test_s60_a_reader_that_closes_early_stops_the_command_quietly(self):
        unit = self.code_change()
        (unit / "decisions.jsonl").write_text("nope\n" * 2000)
        env = {**os.environ, "BETTER_AI_SKILL": "code-better"}
        for name, both in (("stdout", False), ("stdout and stderr", True)):
            with self.subTest(name):
                read, write = os.pipe()
                os.close(read)  # every print fails, as after `| head`
                try:
                    done = subprocess.run(
                        better.command("check", str(unit)),
                        stdout=write,
                        stderr=write if both else subprocess.PIPE,
                        text=True,
                        env=env,
                        check=False,
                        timeout=60,
                    )
                finally:
                    os.close(write)
                self.assertEqual(done.returncode, 141)
                self.assertFalse(done.stderr)

    def test_s60_help_for_a_reader_that_has_gone_is_quiet_too(self):
        read, write = os.pipe()
        os.close(read)
        env = {**os.environ, "BETTER_AI_SKILL": "code-better"}
        try:
            done = subprocess.run(better.command("--help"), stdout=write, stderr=subprocess.PIPE, text=True, env=env,
                                  check=False, timeout=60)  # fmt: skip
        finally:
            os.close(write)
        self.assertEqual((done.returncode, done.stderr), (141, ""))


class UnknownFiles(Repo):
    def test_s59_check_names_each_record_file_no_schema_describes(self):
        unit = self.code_change()
        (unit / "decision.jsonl").write_text("garbage\n")
        (unit / "notes.json").write_text("{}")
        (unit / "notes.md").write_text("fine")
        (unit / ".hidden.json").write_text("{}")
        (unit / "checks" / "fixtures").mkdir(parents=True)  # copies of the checks, which a skill keeps there
        (unit / "checks" / "fixtures" / "input.json").write_text("{}")
        (unit / "data").mkdir()  # a folder of the user's or the agent's own, such as a mock's data
        (unit / "data" / "orders.json").write_text("{}")
        (unit / "logs" / "old").mkdir(parents=True)
        (unit / "logs" / "old" / "run.json").write_text("{}")
        (unit / "logs" / "builder.json").write_text("{}")
        done = run("code-better", "check", ".code/x", cwd=self.repo)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(
            sorted(done.stdout.splitlines()),
            [
                f".code/x/{name}:1: (file): no schema describes this file: correct its name if it holds records, or "
                "move it to a folder of its own"
                for name in ("decision.jsonl", "logs/builder.json", "notes.json")
            ],
        )


class Retries(Repo):
    def once(self):
        """Another writer changes the file just before the first write only."""
        seen = []

        def other_writer(unit, relative):
            seen.append(relative)
            if len(seen) == 1:
                os.utime(unit.path / relative, ns=(1, 1))

        return mock.patch.object(records, "_before_write", other_writer)

    def test_s80_a_single_add_and_a_single_set_try_a_busy_file_again(self):
        unit = self.code_change()
        call("code-better", "add", unit, "decision", "--by", "c", stdin=DECISION)
        with self.once():
            done = call("code-better", "add", unit, "decision", "--by", "c", stdin=DECISION)
        self.assertEqual(done[:2], (0, "D2\n"), done)
        with self.once():
            done = call("code-better", "set", unit, "D1", "--by", "c", stdin={"asked": "other?"})
        self.assertEqual(done[:2], (0, "D1\n"), done)
        self.assertEqual([r["asked"] for r in lines_of(unit / "decisions.jsonl")], ["other?", DECISION["asked"]])

    def test_s80_a_batch_that_changes_the_mode_validates_the_other_files_again(self):
        unit = self.code_change()
        self.assertEqual(call("code-better", "set", unit, "code", "--by", "c", stdin={"mode": "coordinate"})[0], 0)
        spec = {"statement": "s", "source": {"type": "request", "sentence": "x"}, "checked_by": "c"}
        self.assertEqual(call("code-better", "add", unit, "spec", "--by", "c", stdin=spec)[0], 0)
        task = {**TASK, "requirements": ["S1"], "status": "verifying"}
        for _ in range(3):
            done = call("code-better", "add", unit, "task", "--by", "coordinator", stdin=task)
            self.assertEqual(done[0], 0, done)
        batch = [{"id": "T1", "task": "one"}, {"id": "code", "mode": "feature"}, {"id": "T2", "status": "todo"}]
        done = call("code-better", "set", unit, "--by", "coordinator", stdin=batch)
        warned = [line for line in (done[1] + done[2]).splitlines() if "tasks.jsonl:" in line and "status" in line]
        self.assertTrue(any("tasks.jsonl:1:" in w for w in warned) and any("tasks.jsonl:3:" in w for w in warned), done)

    def test_s80_a_batch_validates_the_lines_already_in_a_file_at_most_once(self):
        unit = self.code_change()
        spec = {"statement": "s", "source": {"type": "request", "sentence": "x"}, "checked_by": "c"}
        for _ in range(3):
            self.assertEqual(call("code-better", "add", unit, "spec", "--by", "c", stdin=spec)[0], 0)
        task = {**TASK, "requirements": ["S1"]}
        for _ in range(3):
            self.assertEqual(call("code-better", "add", unit, "task", "--by", "coordinator", stdin=task)[0], 0)
        there = [*lines_of(unit / "spec.jsonl"), *lines_of(unit / "tasks.jsonl")]
        seen = Counter()
        real = schema.validate_record

        def counting(value, *args):
            if value in there:
                seen[(value["type"], value["id"])] += 1
            return real(value, *args)

        with mock.patch.object(schema, "validate_record", counting):
            done = call("code-better", "add", unit, "task", "--by", "coordinator", stdin=[task] * 4)
        self.assertEqual(done[:2], (0, "1: T4\n2: T5\n3: T6\n4: T7\n"), done)
        self.assertEqual(set(seen.values()), {1}, seen)
        self.assertEqual(len(seen), 6, seen)  # the three specs, one of them pointed to, and the three tasks


if __name__ == "__main__":
    unittest.main()
