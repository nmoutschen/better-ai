"""How much each task's branch changed, and when: the dashboard's measure of progress, read from git rather than from
what the agents log (design: .design/code-better-board/design.md, D3).

For a branch, `branch_activity` counts the lines added and removed per 5-minute bucket since a time (when the task's
first card was added): the commits of the branch authored since then, at their commit time, and the changes not yet
committed in the branch's worktree, at their file's modification time. A commit authored before then, as one a rebase
brought in, is not the task's work. The change folders (`.code/`) are never counted: they are the agents' records, not
their work. A branch git cannot read gives None, never an error.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

BUCKET = 300  # seconds
TIMEOUT = 5  # seconds per git call: the page asks every 2 seconds
LARGEST = 2_000_000  # bytes of an untracked file counted; a larger one counts as one line
NOT_WORK = ("--", ".", ":(exclude).code")  # pathspec: everything but the change folders


def _git(cwd: Path, *args: str) -> str | None:
    """The output of one git command, or None if it fails or git cannot be run. A GIT_DIR or GIT_WORK_TREE from the
    caller, such as a git hook's, would answer for the caller's repository, so git is run without them."""
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE")}
    try:
        done = subprocess.run(
            ["git", "-C", str(cwd), *args],
            capture_output=True,
            encoding="utf-8",
            errors="surrogateescape",  # a file name is any bytes: it reads back as the same name
            timeout=TIMEOUT,
            check=False,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def worktrees(root: Path) -> dict[str, Path]:
    """The worktree of each checked-out branch, by branch name."""
    found: dict[str, Path] = {}
    text = _git(root, "worktree", "list", "--porcelain") or ""
    path = None
    for line in text.splitlines():
        if line.startswith("worktree "):
            path = Path(line[len("worktree ") :])
        elif line.startswith("branch refs/heads/") and path is not None:
            found[line[len("branch refs/heads/") :]] = path
    return found


def _numstat(text: str):
    """What `git ... --numstat -z` prints, in order: (added, removed, name) for each file, and each other line, such as a
    commit's, as a str. `-z` gives every name as it is; a rename is its counts with no name, then the old and new names."""
    fields = iter(text.split("\0"))
    for field in fields:
        parts = field.lstrip("\n").split("\t", 2)
        if len(parts) < 3:
            yield parts[0]
            continue
        added, removed = (int(n) if n.isdigit() else 0 for n in parts[:2])
        name = parts[2]
        if not name:
            next(fields, "")
            name = next(fields, "")
        yield added, removed, name


def _lines_of(path: Path) -> int:
    try:
        if path.stat().st_size > LARGEST:
            return 1
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        return 0
    return data.count(b"\n") + (0 if data.endswith(b"\n") or not data else 1)


def branch_activity(root: Path, branch: str, since: float, trees: dict[str, Path] | None = None) -> dict | None:
    """The activity of `branch` since `since` (epoch seconds): `buckets` as [start, lines] pairs in time order, the
    `commits`, `files`, lines `added` and `removed`, and `last`, the time of the last change (or None). None when git
    cannot read the branch."""
    if (
        not branch
        or branch.startswith("-")
        or _git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}") is None
    ):
        return None
    buckets: dict[int, int] = {}
    files: set[str] = set()
    added = removed = commits = 0
    last: float | None = None

    def count(when: float, plus: int, minus: int, name: str) -> None:
        nonlocal added, removed, last
        start = int(when) // BUCKET * BUCKET
        buckets[start] = buckets.get(start, 0) + plus + minus
        added, removed = added + plus, removed + minus
        files.add(name)
        last = when if last is None else max(last, when)

    log = _git(
        root,
        "log",
        f"refs/heads/{branch}",
        f"--since=@{int(since)}",
        "--first-parent",
        "--no-merges",
        "--numstat",
        "-z",
        "--format=@%ct %at",
        *NOT_WORK,
    )
    if log is None:
        return None
    when = None
    for entry in _numstat(log):
        if not isinstance(entry, str):
            if when is not None:
                count(when, *entry)
        elif entry.startswith("@"):
            stamps = entry[1:].split()
            if len(stamps) != 2 or not all(n.isdigit() for n in stamps):
                when = None
                continue
            committed, authored = (int(n) for n in stamps)
            when = committed if authored >= since else None
            if when is not None:
                commits += 1
                last = when if last is None else max(last, when)
    tree = (trees if trees is not None else worktrees(root)).get(branch)
    if tree is not None:
        for entry in _numstat(_git(tree, "diff", "--numstat", "-z", "HEAD", *NOT_WORK) or ""):
            if not isinstance(entry, str):
                _uncommitted(tree, entry, since, count)
        for name in (_git(tree, "ls-files", "--others", "--exclude-standard", "-z", *NOT_WORK) or "").split("\0"):
            if name:
                _uncommitted(tree, (_lines_of(tree / name), 0, name), since, count)
    return {
        "buckets": sorted([start, n] for start, n in buckets.items()),
        "commits": commits,
        "files": len(files),
        "added": added,
        "removed": removed,
        "last": last,
    }


def _uncommitted(tree: Path, stat: tuple[int, int, str], since: float, count) -> None:
    plus, minus, name = stat
    try:
        when = os.stat(tree / name).st_mtime
    except OSError:  # a deleted file has no time of its own: not counted until it is committed
        return
    if when >= since and plus + minus:
        count(when, plus, minus, name)
