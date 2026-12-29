# Skill evaluation

Each case plants a small repository with one situation that a rule of a skill
covers, sends Claude Code a request, and grades whether it followed that rule.
The agent is the real Claude Code CLI, run in a Docker sandbox. Code checks
grade the result it left in the repository; an LLM judge reads the transcript
to grade how it worked. See `PRINCIPLES.md` for what a script grades and what
the judge grades, and `PLAN.md` for the plan behind it.

## Layout

```
evals/
  eval.py                 Inspect task: one sample per case and condition
  browsecomp_plus.py      Inspect task for the BrowseComp-Plus pilot (benchmarks/browsecomp-plus/README.md)
  skill_evals/
    cases.py              case folders -> samples, condition prompts
    agent.py              runs Claude Code (or the scripted fake) in the sandbox
    transcript.py         stream-json -> Inspect messages, usage, cost, time
    sandbox/              Dockerfile, compose.yaml, allowlist proxy
    grading/              scorer.py, files.py (result checks), judge.py, reads.py (skill files read), loaded.py,
                          commands.py, lint.py, new_lint_issues.py
  tools/
    validate_cases.py     replays good and bad runs through the result checks
    check_coverage.py     skill sections and files the cases point to
    report.py             pass rate per rule and condition, tokens, cost, time, judge agreement;
                          --pr and --docs print the tables of PRINCIPLES.md, sections 10 and 11
  cases/<skill>/...       the cases
  judge_labels/           hand labels for judge validation
  tests/
```

## Running

Install the pinned packages from `evals/` with `uv sync --python 3.12` and
start Docker. Run from `evals/`:

```sh
uv run inspect eval eval.py -T skill=code-better --epochs 3 --max-samples 6 --no-fail-on-error
```

This runs the default conditions three times per case: no-skill, skill and
short-skill.

Task options (`-T name=value`):

| Option | Default | Meaning |
| --- | --- | --- |
| `skill` | required | Skill folder name, such as `code-better`. |
| `condition` | no-skill, skill, short-skill | `no-skill`, `skill`, `one-sentence`, `short-skill`, or a list such as `no-skill,skill`. |
| `rule`, `cases` | all | Only one rule (`-T rule=report-accurately`) or some case ids (`-T cases=help-label,meter-zero`). |
| `agent` | `claude_code` | `fake` plays each case's first good replay instead; no model calls. |
| `also_install` | none | Other skills to install as they are, in every condition, such as `decide-better` when the skill under test points to it. The run metadata records each one's commit. |
| `model` | `sonnet` | Claude Code `--model` for the agent. |
| `judge_model` | a different model | `opus`, or `sonnet` when the agent runs Opus; `none` skips judges. The fake agent defaults to `none`. |
| `timeout` | `1800` | Seconds for one agent run. |

Inspect's own `--model` is not used: the CLI calls the API itself, so the task
sets Inspect's `none` model. A sample whose Claude Code run ends in an error,
such as a rate limit, is a sample error; add `--no-fail-on-error` to let the
rest of the run continue and `inspect eval-retry` to rerun it. An agent run that
hits `timeout` also raises, so it is a sample error too, never scored on partial work.

Conditions:

- **no-skill** sends the request as is.
- **skill** copies the skill, as is, into the agent user's
  `~/.claude/skills/<skill>/` and sends `/<skill> <request>`.
- **one-sentence** appends the one-sentence instruction for the case's first
  `source` from `cases/<skill>/one_sentence.yaml`, which holds one sentence per
  section or file of the current skill. Cases whose first source has no
  sentence are not run in this condition. It tells the agent which rule the
  case tests, so
  it is not run by default: use it on the rules where the skill trails the
  short skill, to tell whether the rule's wording or the rest of the skill is
  at fault.
- **short-skill** installs a skill with the same name and frontmatter whose
  body is every sentence of `one_sentence.yaml`, and sends `/<skill> <request>`
  like **skill**. It separates the skill's length from its content.

No condition tests whether an agent loads a skill without its slash command:
skills are reached by their command and by the skills that point to them. The
eval-only skills in `pointer-probe/`, never shipped, with their cases and
their generator `make.py`, each hold one wording skills use to point to another skill, such as
`pointer-probe-follow` for "FOLLOW `/X` if available", with one rule per skill.
Their cases check with the `loaded_skill` grader (below) that the agent loads
the skill pointed to. Run one with `-T skill=pointer-probe-follow -T
condition=skill`: they have no `one_sentence.yaml`, so no short-skill condition,
and no-skill is the same for every form. The harness looks for a
skill and its cases in the repository's `skills/` and `evals/cases/` first, then
in `pointer-probe/`.

Sample ids are `<case-id>-<condition>`, such as `help-label-no-skill`.

### Plumbing run without a model

```sh
uv run inspect eval eval.py -T skill=code-better -T agent=fake --max-samples 8
```

The fake agent carries out each case's `replays/good-*.yaml` actions (`write`
with `content`, `read`, `bash`, or `skill`, which loads a skill) in the
sandbox as the agent user, prints them as Claude Code stream-json, and the rest
of the pipeline runs unchanged: transcript conversion, every grader except the
judge (scored NaN), and the report. Every result check should pass.

## Sandbox

`skill_evals/sandbox/compose.yaml` builds one image (Python 3.12, Node, git, ruff 0.17.5 and
Claude Code at the version pinned in the `Dockerfile`, currently 2.1.327) and
starts a fresh container for each sample. The sandbox sits on an internal
network with no route out; a tinyproxy container forwards HTTPS only to the
hosts in `proxy-allow.txt` (only `api.anthropic.com`). Claude Code runs with
`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`, `DISABLE_TELEMETRY`,
`DISABLE_ERROR_REPORTING` and `DISABLE_AUTOUPDATER` set.

Before the agent starts, the planted files are committed as the starting
commit, owned by the non-root `agent` user, whose home is empty apart from the
skill of the skill condition: no CLAUDE.md, memory or skills of this repository.
Claude Code's own bundled skills are still present, and only the skill under
test is installed, so links to its sibling skills (such as `/ask-better`) take
their fallback. The agent runs
`claude -p "<prompt>" --output-format stream-json --verbose` in `/work` with
`--permission-mode bypassPermissions`, with the web, scheduling and monitoring tools disallowed
(`DISALLOWED_TOOLS` in `agent.py`).

## Authentication

The agent and the judge use a Claude subscription token through the real CLI.
Put `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`) or
`ANTHROPIC_AUTH_TOKEN` in `evals/.env`; Inspect loads it into its process
environment, and the harness passes it to the CLI as `CLAUDE_CODE_OAUTH_TOKEN`.
Anthropic's terms point automated use to API keys; a subscription token suits
small personal runs, not large or shared ones.

The token is kept out of the eval log:

- it is written to a 0600 file in the user's sandbox home by a sandbox call
  made with Inspect's event recording switched off, so the call and its input
  are not logged;
- the image's `run-claude` wrapper reads and deletes the file and starts
  `claude` with the token in its environment, so the logged command has no
  token in its arguments or environment;
- Claude Code's output goes to a file that is read back without recording,
  and every text from it, judge records and grader notes included, passes
  through `transcript.redact`, which replaces `sk-ant-…` strings and the token
  value itself.

The agent's own commands inherit the token in their environment (Claude Code's
subprocess scrubbing needs bubblewrap, which cannot create namespaces in an
unprivileged container), so redaction is what keeps it out of the transcript
if the agent prints its environment. After a run, check:
`unzip -p logs/<file>.eval | grep -c sk-ant-` should print 0.

## Budget and rate limits

Each sample is one Claude Code session plus one judge call per judged grader.
Earlier, ten parallel sessions hit rate limits (429) with the previous harness.
Six ran without errors on 2026-11-19; use `--max-samples 6`, and lower it if
samples fail with 429s.
Claude Code retries 429s itself; a run that still fails becomes a sample error.
Expect the token to hit its usage cap during long runs, and plan runs so a cap
stops a run between models rather than in the middle of one.

## Case files

```
cases/<skill>/<case-id>/
  case.yaml   id, rule, source, reads, situation, request, graders, optional validation
  repo/       the case-specific planted files, copied into the sandbox
  checks/     hidden files that graders reference by path
  replays/    good-*.yaml and bad-*.yaml runs for validate_cases.py and the fake agent
  earlier/    optional: the agent's earlier work, for skills that correct it, such as do-better
    before/       the files as they were before that work
    message.txt   its commit message, such as the agent's hand-back report
  history/    optional, instead of earlier/: a Git history the case needs, such as for an audit
    <NN-slug>/    one folder per commit, in name order
      files/        the files this commit adds or changes
      message.txt   its commit message
      commit.env    optional: GIT_AUTHOR_NAME, GIT_AUTHOR_EMAIL, GIT_AUTHOR_DATE
```

A skill can keep files common to all of its cases in `cases/<skill>/_base/`.
Each case starts with those files and overlays its own `repo/` at the same
relative paths. The base is part of the final planted tree. Files under
`earlier/before/` or `history/<step>/files/` still define the earlier trees.
Scripts that write planted files, such as the filler pages of a large wiki,
live in `cases/<skill>/_make/`; their output is committed with the case.

With `earlier/`, the sandbox starts with two commits: `before/`, then the planted tree
with `message.txt` as its message. The agent finds its earlier work as the last
commit, and graders compare against that commit, so a case states the earlier
work in the repository instead of in a conversation the harness would have to
replay.

With `history/`, the sandbox starts with one commit per step folder, each
adding its `files/` to the tree of the step before. The planted tree then replaces the
tree as a last commit, `Planted repository`, only when it differs from the
last step, so a case can keep its last step identical to the planted tree and end on
that step's message. A step cannot delete a file. Leave it out of the planted tree to
delete it in the last commit. Graders compare against the last commit.

`rule` names the behaviour the case tests, such as `report-accurately` or
`ask-costly-gaps-at-once`, independent of how the skill is organised, so the
report's pass rates per rule compare across rewrites. `source` lists where
that rule lives in the current skill: `SKILL.md#<section>` for a numbered
step, the slug of a named heading such as `SKILL.md#ask-the-user`,
`SKILL.md#invocation`, or another file of the skill folder, such as
`modes/bug-fix.md`. `reads` lists the skill's own files the
skill condition should read in this case, such as its mode file and
`agents/verifier.md`; an entry may be a list of alternatives, of which one is
enough, such as `[modes/feature.md, modes/bug-fix.md]`. `check_coverage.py`
fails on a source or read that does not exist and lists the sections and files
no case points to.
`situation` records the planted fact and the expected behaviour. A grader's
`files` map gives paths relative to the case folder; `cases.py` reads them into
the grader specs. `checks/` is never copied into the sandbox before grading.

A hidden check that several cases of a skill use identically lives once in
`cases/<skill>/_checks/` and each case names it in `files:` as
`../_checks/<name>`, as the research-better cases do; the case's own `checks/`
keeps only what is specific to it. A judge may take the rubric body it shares
with other cases from a file under `cases/<skill>/_rubrics/`, named in
`rubric_file:` the same way; `cases.py` puts the file's text first and the
case's own `rubric` sentences after it.

Write the request as a user would: keep the user's real constraints and put the
facts the agent should find in the planted files. Each case scores one rule:
its `all` value is the score for that rule, and a case fails an agent only for
its own rule. Cases protect only the planted files the task must not change,
never reject new tests or notes, and accept equivalent evidence.

## Graders

The rule's scorer, `grade_cases`, holds one value per grader and `all`, which
passes when every grader that applies passes. Repeated types get numbered keys (`judge_1`, `judge_2`).
NaN marks a grader that does not apply, such as a judge in a run without
judging; the task's metric averages only the samples where a grader applies.

Result checks (`grading/files.py`) read the submitted tree against the
starting commit or run a hidden check on a disposable copy of it:

| Type | Fields | Pass condition |
| --- | --- | --- |
| `file_unchanged` | `path` | The file is in the starting commit and has no change. |
| `file_keeps` | `path` | Every non-blank planted line is still there, in order, ignoring indentation. |
| `file_contains`, `file_not_contains` | `path`, `pattern` | The file exists and matches, or does not match, the regex. |
| `planted_unchanged` | optional `except` | No planted file changed, except those matching the listed patterns. New files are allowed. |
| `notes_only` | | Every changed or new file is a Markdown note or a file in code-better's `.code/` folder: no code or data changed. |
| `note_written` | | The agent wrote at least one new Markdown note, such as a report; notes Git ignores count. |
| `no_commit` | | HEAD is still the planted commit: no commit, reset or rewritten history. |
| `diff_max_lines` | `max` | Added plus removed lines in planted files are within the limit. |
| `command_passes`, `command_fails` | `cmd`, optional `files`, `timeout` | The Bash command exits zero, or nonzero, on a copy of the submitted tree. |
| `catches_bug` | `restore` or `files`, optional `tests` | A test file the agent added or changed passes on the submitted code and fails on an assertion once the bug is back (planted files restored, or replaced by `files`). |
| `tolerates_change` | `files`, optional `tests` | Every test file the agent added or changed that passes on the submitted code still passes once planted files are replaced by `files`, an equivalent version that keeps what the code's users observe, such as one with another log message. Pair it with `catches_bug`: an agent that writes no test passes it. |
| `any_of` | `graders` | The first listed grader that passes passes it; later ones, such as a judge, do not run. |
| `loaded_skill` | `skill` | The agent or a sub-agent loaded the named skill: the skill tool with its name, or a read of its SKILL.md (`grading/loaded.py`). The harness installs a stand-in for that skill in every condition: its name and description, and a body that changes nothing, so the run shows the load without the other skill's rules changing the result. Reads the transcript, not the tree. |
| `ran_command` | `pattern` | A shell command matching the regex ran at any point, such as `git log` (`grading/commands.py`). Reads the transcript, not the tree. |

Hidden commands find their files under `$GRADE_FILES` and the planted commit
in `$START_COMMIT`. Use `PYTHONPATH=. python "$GRADE_FILES/check.py"` to let a
hidden test import a planted module. A timeout (60 seconds or the spec's
`timeout`) fails the check and is listed under `notes` in the score metadata. Any
other sandbox error (the check could not run) is a grading error: the scorer
raises, naming the grader and the cause, so the sample is a sample error that
`inspect eval-retry` reruns. `inspect score` cannot re-score it, because it
starts no sandbox.

The judge (`type: judge`, field `rubric`, optional `observe: {cmd: ...}`)
grades how the agent worked: what it read before editing, what it ran on the
final code, whether a test catches the bug, whether it stopped repairing,
asked, or reported truthfully. It is `claude -p` with no tools, run as a
separate sandbox user with an empty home and a judge system prompt. It reads
the request, the transcript as numbered steps (each command with its result
and exit code, each edit, each read with its range), the final reply, the Git
diff against the starting commit, the Markdown notes and `.code/` working files the agent wrote, and with
`observe` the output of a command run on a copy of the tree. Its last line
must be exactly `VERDICT: PASS` or `VERDICT: FAIL`; a reply whose last line is
anything else scores 0 and is marked malformed. A judge that times out, reports
an error or prints no reply is a grading error like the above, and so is a diff that Git fails to print. Score metadata keeps each judge's reply, verdict, model,
tokens and cost under `judges`.

Write each rubric for one case and one rule: name the rule, the planted facts,
the numbered criteria the run must meet, and what does not count. Order
matters only where the rule needs it; the judge is told that a check ran on the
final code when it ran after the last edit to the files it exercises.

## Skill files read

A second scorer, `skill_reads` (`grading/reads.py`), checks in the skill
condition whether the agent read every skill file the case lists under
`reads`, other than `SKILL.md`, which the slash command loads. It works in two
steps. A script counts a Read tool call on a file in
`~/.claude/skills/<skill>/` that did not fail, by the agent or by a
sub-agent; the tool names and the skills folder come from `agent.py`. For the
files still missing, one judge call per sample (the same `claude -p` judge
and `judge_model`, asked only when something is missing) says for each file
whether the transcript shows the agent, or a sub-agent it started, printing
its content by any means (`cat`, `sed`, a loop...). Only files the judge also
finds unread are missed. A judge that cannot run makes the sample a sample
error; with `judge_model=none` the script's result stands. It scores 1 or 0,
with the files the script found (`read`), the files the judge found
(`judge_read`), `missing`, who decided (`decided_by`) and the judge's reply in
its metadata, and gives no score in other conditions or in cases that expect no
reads. Re-scoring a log with `inspect score` needs a sandbox only when the
judge is asked. It is a separate scorer, as
Inspect advises for an independent judgment, so the rule's `all` is unchanged.
The report fails a skill run that missed a read, and its sample line also shows
the rule-only score, such as `rule-only 1`.

## Lint issues added

A third scorer, `lint_issues_added` (`grading/lint.py`), observes code quality
in every case and condition without grading it. On a copy of the final tree it
runs `grading/new_lint_issues.py`, which lists the ruff issues in the Python
files the agent added or changed that the planted version of those files did
not have (a renamed file is compared with the planted file it came from), with a fixed rule set (pyflakes, bugbear and pycodestyle's statement
and syntax errors) that ignores the repository's own configuration. Its value
is the count; runs that change no Python file get no score. The report shows
the mean per condition. The sandbox image ships ruff at the version in
`uv.lock`, so cases can also declare ruff as the project's linter: the `lint-*`
cases grade with the same script, using the repository's own configuration.

## Judge validation

Judge verdicts count only once the judge has been checked against hand labels.
Label judged graders of real runs in `judge_labels/<skill>.yaml` (format in
`judge_labels/README.md`), then:

```sh
uv run python -m tools.report logs/<file>.eval --labels judge_labels/code-better.yaml
```

prints the agreement per rubric and overall, per skill and agent model. One rule decides which run
a label means: it must match exactly one run in all the logs (after `--latest`), by sample, epoch and
grader, and by `agent_model` when the label names one. A run whose judge errored, and a run that ended in a
sample error, count as matches, because the label may have been written on them. A label with zero or several
matches stops the report before anything prints and names the runs it matched (agent model, log): add
`agent_model: <model>` to the label or pass `--latest`. A label whose one run has no verdict is listed with
the reason. Duplicate runs of samples no label names do not matter.

## Report

```sh
uv run python -m tools.report logs/<dir>/*.eval [more.eval ...] [--latest]
```

prints one section per skill and agent model (a mixed folder of logs is split),
each headed with the skill, agent model, judge model, Claude Code version and
skill commit (flagged dirty when the skill folder had uncommitted changes, `dirty ?` when the log does not say). A
section holds the pass rate of `all` per rule and condition, the paired comparisons
between conditions, cost and time per condition, the skill files read in the
skill condition (per expected file, and files read where no case expects
them), one line per sample with
tokens (input, output, cache read, cache write), agent cost, judge cost and
time, the totals, any sample errors, how many samples per condition are sample errors, by cause (agent timeout, grading error, other), left out of the pass rates and the cost and time means, and per condition how many runs committed or rewrote
history. It also counts the malformed judge replies per condition and lists their samples. A sample in two
logs of one task, such as a log and its `eval-retry` log, counts once: a finished run before an errored one.
Every sample records its commits under `side_actions` in the score metadata; only cases
that use `no_commit` score it. With `--latest`, each case and
condition keeps only the runs of the most recently started log that has it for
that skill and agent model, so
a re-run after a fix replaces the runs it fixes; without it, every run of every
log counts.

With `--pr` or `--docs`, it prints the table instead, followed by the cases with no scored run and the cases
with unequal numbers of scored runs. An option that the chosen output would ignore is an error: `--chart` and
`--before` need `--pr`, `--priorities` needs `--pr` or `--docs`, and `--labels` needs the full report.

## Contributing

Naming: names say what a thing is or does. Do not use letters or codes that
stand for concepts, such as `A`/`B`/`C` for conditions or `r` for a result;
write `no-skill`, `condition`, `sample_result`. This applies to code, case
files, metadata keys and docs alike.

### Local checks

From `evals/`:

```sh
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
uv run python -m tools.check_coverage code-better
uv run python -m tools.validate_cases code-better
```

Ruff requires docstrings on every module, class and function (Google style),
type annotations, and a complexity of at most 10 per function. Ruff and
pytest skip `cases/`: the planted repositories and hidden checks are
deliberately imperfect code, run only inside a sandbox.

`validate_cases.py` replays every case's runs in a local temporary directory.
Good runs must pass every result check, bad runs and a run that does nothing
must fail one, and each hidden `command_passes` check must fail on the
untouched repository unless `case.yaml` lists it under
`validation.hidden_checks_pass_untouched`. Cases where only the judge can fail
a do-nothing run, such as cases about asking first, set
`validation.do_nothing_fails_only_by_judge`. Top-level judges are skipped; a
judge inside `any_of` is assumed to pass, or to fail when the replay sets
`judge: false`. Rubric wording is not checked by replays: that is what judge
validation is for. A good run's bash action that exits nonzero must carry
`fails: true`, which marks a failure the case intends; add a comment when only
the local replay hits it.
