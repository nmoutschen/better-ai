# How this repository is tested

Every check below runs from the repository root. CI runs the same commands, in `.github/workflows/`.

| Layer | What it checks | Run it | CI job |
| --- | --- | --- | --- |
| Lint | Python style and errors | `uvx ruff check .` and `uvx ruff format --check .` | `lint` |
| Build | each committed `better.pyz` is what `src/` builds, byte for byte | `python3 tools/build.py --check` | `scripts` |
| Smoke | each committed `better.pyz` runs its main verbs on a fixture unit | `python3 -I tools/smoke.py` | `scripts` |
| Tests | the source in `src/better_ai/`, the build, the page code | `python3 tests/run.py` | `scripts` |
| Page code | `page.js` and each page's own code, in Node | `node --test tests/*.test.js` | `pages` |
| Formal models | the designs of the concurrent flows and the thread state machine, with TLC | see [Formal verification](#formal-verification) | `formal` |
| Skill text | wording rules for `skills/` | `vale skills` | `vale` |
| Evals | whether an agent follows a skill's rules, with the real Claude Code CLI | see `evals/README.md` | `evals` |

## Tests

`python3 tests/run.py` runs each `tests/test_*.py` module as its own process, in parallel, with the standard library
only. Name modules to run only those: `python3 tests/run.py test_core`. `tests/README.md` covers the helpers.

The exhaustive tests (every wrong value in every field, every ordering of a model) run a fixed sample of their cases
by default: about one in ten, plus at least one case of every class the test tells apart. `BETTER_AI_SWEEP=full`
runs every case, as the scheduled CI run does on Mondays and Thursdays.

The commands run from source in a subprocess (`tests/better.py`), so a test sees what a user of the shipped
`better.pyz` sees: exit codes, stdout, the files written.

## Formal verification

A few parts of the code have to stay correct under every ordering of events: two agents writing one record file at
the same time, two `create` runs on one folder, the user and the agent acting on one conversation thread at once.
Ordinary tests try a few orderings. For these parts we write a TLA+ model, and TLC, the TLA+ model checker, checks
every ordering the model allows within a bound.

A model on its own proves something about the design, not about the code. So each model here is linked to the code
by a test that runs the real code on what the model produces. That test runs in every CI job that runs `tests/`,
without Java and without TLC.

### What is modelled

| Model | What it covers | Properties | Linked to the code by |
| --- | --- | --- | --- |
| `conversation/thread.tla` | the one state machine every thread of a live page follows (Your turn, Agent's turn, Done), with the user and the agent acting at once | no lost write, a close sticks, Your turn only after reading, Not seen only while unread | every reachable log (26,642) run through Python `page.threads` and page.js `pageThreads` |
| `conversation/conversation.tla` | the per-item rules as first built, before the thread machine | the same | not linked: it models code that was replaced, and keeps the counterexamples that led to the change |
| `record/record.tla` | `add` and `set` on one JSONL record file, from several agents | unique ids, no lost record, no lost edit | every ordering (30) replayed with the real `add` and `set` |
| `start/start.tla` | `create` on one unit folder, from several agents | one create wins, no internal error | every ordering (688) replayed with the real `create` |
| `talk/talk.tla` | the page server and `reply` appending to `conversation.jsonl` at once | whole lines, no lost line | every ordering (6) replayed with the real `serve` and `reply` |
| `ask/ask.tla` | an agent asks the user a decision and sets the answer | decision shape, an answer points to the user's answer | not linked: the agent runs three commands and the user answers over HTTP, which the replay cannot drive yet |

### How a model is linked to the code

There are two kinds of link: one for a pure function (the thread fold) and one for concurrent commands (the flows).
Both follow the same chain:

```
model (.tla)  --TLC-->  fixture (committed)  --test-->  real code
                 ^                                ^
       formal job: the fixture        every test run: the code gives
       is what TLC gives now          what the fixture says
```

The fixture sits between the two, so the link holds on machines without Java. The `formal` CI job regenerates each
fixture with TLC and fails if it differs from the committed one. A change to the model that the fixture does not
follow therefore fails CI, and so does a change to the code that the fixture does not allow.

#### The thread fold: every reachable log

The page and `pending` read a thread's state from its log by a fold: one pass over the events. The model's fold is
`Fold` in `thread.tla`, built from `Step`, one event at a time.

1. `conversation/thread_states.tla` extends the model with a variable `view`, the model's own state of the thread,
   kept with `Step` after each event. TLC checks the invariant `ViewIsFold` (`view = Fold(log)`) in every state, so
   `view` is the model's fold, not a copy of it.
2. TLC explores every state for each root (a thread the user started, a question of the agent's, a report of the
   agent's), up to 4 actions after the root, and dumps them: `-dump`.
3. `tests/formal/thread_states.py` reads the dump (`tla_values.py` parses TLC's value syntax) and writes each distinct
   log with its view (state, step, closed by the user) to `conversation/thread-states.json.gz`.
4. `tests/test_formal_code_threads.py` turns each model log into a real `conversation.jsonl`, one model event to one
   log event (`event()` in the test: a note is `{"type": "note", "by": "user", "to": ...}`, a status carries `read`
   as a line index, and so on). It runs Python `page.threads` and page.js `pageThreads` on each log and fails on any
   log where either one gives another state, step or "closed by the user" than the model.

What this proves: on every log the model reaches within the bound, the code's fold and the model's fold agree. With
the stale guard removed from the Python fold, 1,486 to 2,100 logs per root fail.

#### The flows: every ordering of the real commands

A flow model is PlusCal: one process per agent or server, one label per access to shared state (a read, a check, a
write). `<flow>/formal.json` maps each label to the one function call that does it in the code
(`better_ai.paths:append_line`, with the argument that picks the file). A label with no code, such as a lock the code
lacks, maps to `null`.

1. `tests/formal/orderings.py` runs TLC on each config that `formal.json` marks `"replay": true`, wrapped so that each
   state records which invariants it breaks, and reads TLC's state graph (`-dump dot`).
2. From the graph it takes every ordering a replay can make. A real command runs on from one mapped call to the next
   without pausing, so a step that maps to no code is taken as soon as its process reaches it; the other paths are
   orderings the code cannot be paused into, and are left out. Each ordering is written to `<flow>/orderings.json` as
   its mapped steps (`[process, label]`) and the invariants the model breaks at its end.
3. `tests/test_formal_flows.py` replays each ordering (`harness.py`): it starts one real `better.pyz` command per model
   process, from source, with each mapped function wrapped so that the process stops before the call and reports
   which step it reached. It then lets the processes through one step at a time in the ordering's order.
4. If a process reaches another call than the ordering takes next, or is stopped at a call the model never takes,
   the test fails with `Mismatch`: the code and the model differ, and the model or the mapping has to be fixed. When
   all processes have exited, `<flow>/replay.py` reads the real files and output and says which invariants they
   break. The test fails unless that is exactly the set the model breaks for that ordering.

The mapping test also checks, without TLC, that every label of a model is mapped once and that every function a
label maps to exists in the code. A renamed or removed function fails it, as `create` did when it stopped writing the
git exclude file.

What this proves: for the process counts in the replayed configs, the code goes through the mapped calls in the
model's order and ends in the model's outcome, on every ordering a replay can make. It does not cover larger process
counts, crashes, orderings inside one mapped call, or steps the mapping leaves to `null`.

### What the models found

The as-built configs model the code as it is. When one breaks a property, its orderings break the real commands the
same way, and the test passes because it expects the violation. A fix to the code then makes the replayed orderings
stop breaking the property, and the fix updates the model so the as-built config holds.

- `record` (fixed): two `add` runs at once could give two records the same id; an `add` and a `set` at once could lose
  the added record; two `set` runs at once could lose one edit. Each command checked that the file did not change
  since it read it, then wrote, and another writer could land between the check and the write. Each now holds the
  unit's write lock (`paths.lock_unit`, a `flock` on the unit's folder) from the check to the write; the as-built
  configs hold, and the `without-lock-*` configs, with the lock removed, still break.
- `start` (fixed): two `create` runs on one new folder could end in an internal error (exit 5): `make_folder` checked
  that a folder was missing and then made it, and the folder could appear in between; two runs that both copied the
  design's spec into a started change failed the same way. `make_folder` now takes a folder made in the meantime as
  made, and a spec copy that loses is busy (exit 4). The as-built configs hold, and the `without-tolerance-*`
  configs, with the old behaviour, still break.

### Run it

Without TLC, the link tests run with the rest: `python3 tests/run.py`.

With TLC (needs Java 11 or later and `tla2tools.jar`, [TLA+ v1.7.4](https://github.com/tlaplus/tlaplus/releases/tag/v1.7.4)):

```
export TLA2TOOLS=/path/to/tla2tools.jar TLA_JAVA=/path/to/java
python3 tests/run.py test_formal_conversation test_formal_code_threads test_formal_flows
```

Without `TLA2TOOLS`, the TLC tests skip with "not proven": nothing was checked. `BETTER_AI_SLOW_TLA=1` adds the slow
conversation configs (up to 15 minutes each).

After a change to a model, regenerate its fixture and commit it with the model:

```
python3 tests/formal/thread_states.py   # thread.tla
python3 tests/formal/orderings.py       # the flows
```

After editing the PlusCal part of a flow model, translate it first: `java -cp tla2tools.jar pcal.trans -nocfg
<flow>.tla`.

### Add a model

`tests/formal/README.md` gives the steps: pick a flow where two participants act on shared state at the same time,
write one label per access, map each label to its call in `formal.json`, state each property as a spec requirement,
give an as-built config and a config that removes a safeguard and must fail, then write `replay.py` and mark the
as-built configs for replay.
