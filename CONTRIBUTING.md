# Contributing

How the repository is tested, including the formal models and their link to the code: [docs/testing.md](docs/testing.md).

## The shipped `better.pyz`

Each skill that has scripts ships one file, `skills/<skill>/scripts/better.pyz`, built from the source in
`src/better_ai/`. The `.pyz` files are committed, so users get them with the skill. Nobody edits one by hand.

### Rebuild after you change `src/`

```
python3 tools/build.py
```

The build reads the files git tracks under `src/better_ai/` (`git add` a new file first), so a stray `.DS_Store` or
swap file never enters a `.pyz`. It needs Python 3.12 or later; the `.pyz` it writes runs on Python 3.10. The result is byte-identical on every machine:
the same source gives the same bytes. Commit the changed `.pyz` files with your source change.

`python3 tools/build.py --check` rebuilds and compares with what is committed, and reports every difference as
`<kind>: <file>: <fix>`. CI runs it. `python3 tools/build.py --which <hash>` prints the commit whose sources have
the source hash a `.pyz` reports (`better.pyz --help` prints it).

### Files to read closely

Three files carry the trust in the shipped bytes. A pull request that touches one of them needs a close read, and
CODEOWNERS asks the maintainer for a review, which the repository does not require before a merge:

- `tools/build.py`: it decides what goes into each `.pyz`;
- `src/better_ai/skills.json`: it lists what goes into which `.pyz`;
- `.github/workflows/`: it holds the checks that the committed `.pyz` files come from the source.

The one required check is `ci`. Its build check compares the committed `.pyz` files with a build of the source, using
the pull request's own `tools/build.py` and workflow. The `Base build` workflow is meant to make the same comparison
with the base branch's `tools/build.py`, without running the pull request's code; it is not a required check, and
GitHub does not currently start it. So nothing but review proves a change to the build or the workflows.

Change `tools/build.py` in its own pull request, apart from `src/`: the build on the base branch is the reference for the
source change, and `--check --base <commit>` fails when one change touches both.
