# How this repository is tested

Each change goes through lint, a byte-for-byte build check, the test suite and the page tests. The few parts that
must stay correct when agents act at the same time also have **formal models**: TLA+ descriptions whose every
ordering a model checker explores. A test **runs the real code on what each model produces**, so a model that no
longer matches the code fails CI.

Every check runs from the repository root. CI runs the same commands, in `.github/workflows/`.

| Layer | What it checks | Run it | CI job |
| --- | --- | --- | --- |
| Lint | Python style and errors | `uv run --frozen --project evals ruff check .` and `… ruff format --check .` | `lint` |
| Build | each committed `better.pyz` is what `src/` builds, byte for byte | `python3 tools/build.py --check` | `scripts` |
| Smoke | each committed `better.pyz` runs its main verbs on a fixture unit | `python3 -I tools/smoke.py` | `scripts` |
| Tests | the source in `src/better_ai/`, the build, the page code | `python3 tests/run.py` | `scripts` |
| Page code | `page.js` and each page's own code, in Node | `node --test tests/*.test.js` | `pages` |
| Formal models | the designs of the concurrent flows and of the thread state machine | see [Run the formal checks](#run-the-formal-checks) | `formal` |
| Skill text | wording rules for `skills/` | `vale skills` | `vale` |
| Evals | whether an agent follows a skill's rules, with the real Claude Code CLI | see `evals/README.md` | `evals` |

## Tests

`python3 tests/run.py` runs each `tests/test_*.py` module as its own process, in parallel, with the standard library
only. To run some modules only, name them: `python3 tests/run.py test_core`. The tests of the pages' code need Node.
`tests/README.md` covers the runner and the helpers.

The commands run from source in a subprocess (`tests/better.py`), so a test sees what a user of the shipped
`better.pyz` sees: exit codes, stdout and the files written.

The exhaustive tests, such as every wrong value in every field or every ordering of a model, run a fixed sample of
their cases by default: about one in ten, plus at least one case of every class the test tells apart.
`BETTER_AI_SWEEP=full` runs every case, as the scheduled CI run does on Mondays and Thursdays.

## Fuzz tests

Some code takes inputs that vary more than a few hand-written fixtures can cover, such as a drawing laid out from any
design. A fuzz test generates many valid inputs from a fixed seed, with the standard library's `random.Random(seed)`,
and checks one property that must hold for all of them. The cases are the same on every run.

| Module | Inputs | Property | Cases |
| --- | --- | --- | --- |
| `test_architect_fuzz.py` | random designs: a Containers view and a logic flow (`tests/architect_fuzz.py`) | the logic flow draws clear: no line crosses another or runs through a node, a connector or a label, and no label overlaps another or a node; the same with long words in the labels, such as identifiers | 1,000 each |
| | the same designs | in every grouping of the Containers view, no two boxes overlap, no line runs through a box it does not join or another edge's label, no two lines run along one another, and a group's outline holds its own boxes and no other | 1,000 |
| | the same designs, and the same with one to three random changes | a random design passes `validate` and the checks of a change folder; a changed design passes and draws, or gives errors | 1,000 each |
| | architect-better's, code-better's and research-better's example records, with random changes | the validators give errors that name a field, never a traceback or "could not be checked" | 40 per example |
| `test_page_fuzz.py` | random conversation logs: up to 40 events of the user, the agent and a worker, on several threads, among lines the reader leaves out | Python `page.threads` and page.js `pageThreads` give the same threads, each in a defined state; a thread the user closed stays closed until the user acts in it; a status whose `read` misses the user's latest event changes nothing | 3,000 |
| `test_board_scan.py` | random writes to a small research board, among them broken files, wrong names and deleted records | the live board, which reads only what changed, shows what a scan of the whole board shows | 100 |
| `test_show_fuzz.py` | random data for every show-better kind, random canvases, damaged specs | a valid spec draws without a scene problem or a cut text; a canvas places its components apart; a damaged spec gives errors | per kind |

The thread model checks every log of one thread up to 4 actions after it starts. The page-state fuzz test covers longer
logs with several threads, which the model's bound leaves out.

Like the exhaustive tests, a pull request runs about one in ten of the cases, and `BETTER_AI_SWEEP=full` runs them all.

A failing case prints its seed. The module's docstring says which function makes the case again, such as
`architect_fuzz.design(seed)` or `test_page_fuzz.random_log(seed)`.

When a full sweep finds cases that fail, open an issue for them and list their seeds in the module's `KNOWN`, with the
issue's number. A known case must keep failing, so the test fails once the bug is fixed, as a reminder to take the
seeds out of `KNOWN`. The fix then adds a named regression test for one of the cases, as the test for #174 in
`test_logic_flows.py` does.

## Formal verification

Some parts of the code must stay correct under every ordering of events:

- two agents writing one record file at the same time;
- two `create` runs on one folder;
- the user and the agent acting on one conversation thread at once.

Ordinary tests try a few orderings. For these parts we write a model in TLA+, a language for describing systems as
states and steps. TLC, the TLA+ model checker, then checks **every ordering the model allows, within a bound**, such as
two agents at once. Each property is an invariant: a statement that must be true in every state, such as "no two
records have the same id".

A model on its own proves something about the design, not about the code. So each model is **linked to the code** by a
test that runs the real code on what the model produces.

### What is modelled

The models are in `tests/formal/`.

| Model | What it covers | Properties | Linked to the code by |
| --- | --- | --- | --- |
| `conversation/thread.tla` | the one state machine every thread of a live page follows (Your turn, Agent's turn, Done), with the user and the agent acting at once | no lost write, a close sticks, Your turn only after reading, Not seen only while unread | every reachable log (26,642) run through Python `page.threads` and page.js `pageThreads` |
| `conversation/conversation.tla` | the per-item rules as first built, before the thread machine | the same | not linked: it models code that was replaced, and keeps the counterexamples that led to the change |
| `record/record.tla` | `add` and `set` on one JSONL record file, from several agents | unique ids, no lost record, no lost edit | every ordering (30) replayed with the real `add` and `set` |
| `start/start.tla` | `create` on one unit folder, from several agents | one create wins, no internal error | every ordering (688) replayed with the real `create` |
| `talk/talk.tla` | the page server and `reply` appending to `conversation.jsonl` at once | whole lines, no lost line | every ordering (6) replayed with the real `serve` and `reply` |
| `ask/ask.tla` | an agent asks the user a decision and sets the answer | decision shape, an answer points to the user's answer | not linked: the agent runs three commands and the user answers over HTTP, which the replay cannot drive yet |

### How a model is linked to the code

Each link has two halves, joined by a fixture: a file that TLC generates from the model and that is committed to the
repository.

![How a model is linked to the code: in the formal CI job, which has Java, TLC explores every model state, writes the fixture, and fails if the committed one differs; then, in every test run, which needs no Java, the tests read the committed fixture, run the real code on each case, and fail if the code differs from the model](img/testing-formal-link.svg)

1. The `formal` CI job runs TLC, rebuilds each fixture and fails if it differs from the committed one. A change to
   the model that the fixture does not follow fails CI.
2. Every test run reads the committed fixture and runs the real code on each case in it. A change to the code that
   the model does not allow fails CI. This half needs no Java and no TLC, so it runs on every machine that runs
   `python3 tests/run.py`.

There are two kinds of link: one for the thread state machine, which is a pure function of the log, and one for the
flows, where several commands run at once.

#### The thread: every log the model reaches

The page and `pending` work out a thread's state from its log in one pass over the events, a fold. In the model this is
`Fold` in `thread.tla`, built from `Step`, which applies one event.

![How the thread model is linked to the code: thread_states.py has TLC keep the model's view of the thread, reach every log, 26,642 of them, and store each log with its state; test_formal_code_threads.py writes each log as a real log file, folds it in Python and page.js, and checks that the state is the model's](img/testing-thread-fold.svg)

1. `conversation/thread.tla` keeps a variable `view`: the model's own state of the thread, updated with `Step` after
   each event. TLC checks in every state that `view` equals `Fold` of the whole log (the invariant `ViewIsFold`), so
   `view` is the model's fold, not a copy of it. `thread_states.tla` is the same model within smaller bounds.
2. TLC explores every state for each kind of thread, up to 4 actions after the thread starts. The kinds are a thread
   the user started, a question of the agent's and a report of the agent's. TLC writes the states to a file (`-dump`).
3. `tests/formal/thread_states.py` reads that file (`tla_values.py` reads TLC's value syntax) and stores each distinct
   log, with the model's state, step and "closed by the user", in `conversation/thread-states.json.gz`.
4. `tests/test_formal_code_threads.py` writes each model log as a real `conversation.jsonl`, one model event to one
   log event. For example, a note becomes `{"type": "note", "by": "user", "to": ...}`, and a status carries `read` as
   a line number. The test folds each log with Python `page.threads` and page.js `pageThreads`. It fails on any log
   where either one gives another state, step or "closed by the user" than the model.

What this proves: on every log the model reaches within the bound, the code's fold and the model's fold agree. With
the check that ignores stale agent statuses removed from the Python fold, 1,486 to 2,100 logs per kind of thread fail.

#### The flows: every ordering of the real commands

A flow model is written in PlusCal, a language that TLC translates into TLA+. It has one process per agent or server,
and one label per access to shared state, such as a read, a check or a write. `<flow>/formal.json` maps each label to
the one function call that does that access in the code, such as `better_ai.paths:append_line` with the argument that
names the file. A label with no code, such as a lock the code lacks, maps to `null`.

![How a flow model is linked to the code: orderings.py has TLC explore the model's states, keep the orderings a replay can make, and store each with what it breaks; test_formal_flows.py starts one real command per process, releases their calls in the ordering, and checks that the same properties break as in the model](img/testing-flow-replay.svg)

1. `tests/formal/orderings.py` runs TLC on each config that `formal.json` marks `"replay": true`. The model is wrapped
   so that each state records which invariants it breaks, and TLC writes the graph of states and steps (`-dump dot`).
2. From the graph, it keeps every ordering a replay can make. A real command runs on from one mapped call to the next
   without pausing, so a step with no code runs as soon as its process reaches it. Orderings that pause a process
   there are left out, because the code cannot be paused there. Each ordering is stored in `<flow>/orderings.json`, as
   its mapped steps (`[process, label]`) and the invariants the model breaks at its end.
3. `tests/test_formal_flows.py` replays each ordering with `harness.py`. It starts one real `better.pyz` command per
   model process, from source. Each mapped function is wrapped so that the process stops before the call and reports
   which step it reached. The harness then lets the processes through one step at a time, in the ordering's order.
4. If a process reaches another call than the ordering takes next, or stops at a call the model never takes, the test
   fails with `Mismatch`. The code and the model then differ, and the model or the mapping must be fixed. Once all
   processes have exited, `<flow>/replay.py` reads the real files and output and says which invariants they break.
   The test fails unless they break exactly the invariants the model breaks for that ordering.

A replay follows the model's order, so by itself it does not notice a lock that stops locking. A second test holds one
process inside the lock at each lock step and lets another through its own: the other must not reach its next call
until the first has ended. A third test gives each check in `replay.py` files that break it.

Without TLC, a mapping test also checks that each label of a model is mapped once, and that each function a label maps
to exists in the code. A renamed or removed function fails it, as `create` did when it stopped writing the git exclude
file.

What this proves: for the process counts in the replayed configs, the code goes through the mapped calls in the
model's order and ends in the model's outcome, on every ordering a replay can make. It does not cover larger process
counts, crashes, orderings inside one mapped call, or steps that map to `null`.

### What the models found

The as-built configs model the code as it is. When one breaks a property, its orderings break the real commands the
same way, and the test passes because it expects the violation. A fix to the code then stops the replayed orderings
from breaking the property, and the fix updates the model so the as-built config holds.

The models found two races, both fixed:

- `record`: two `add` runs at once could give two records the same id; an `add` and a `set` at once could lose the
  added record; two `set` runs at once could lose one edit. Each command checked that the file had not changed since
  it read it, then wrote, and another writer could land between the check and the write. Each command now holds the
  unit's write lock (`paths.lock_unit`, a `flock` on the unit's folder) from the check to the write. The as-built
  configs hold, and the `without-lock-*` configs, with the lock removed, still break.
- `start`: two `create` runs on one new folder could end in an internal error (exit 5). `make_folder` checked that a
  folder was missing and then made it, and the folder could appear in between. Two runs that both copied the design's
  spec into a started change failed the same way. `make_folder` now treats a folder made in the meantime as made, and
  a spec copy that loses is busy (exit 4). The as-built configs hold, and the `without-tolerance-*` configs, with the
  old behaviour, still break.

### Run the formal checks

Without TLC, the link tests run with the rest: `python3 tests/run.py`.

With TLC, which needs Java 11 or later and `tla2tools.jar` from
[TLA+ v1.7.4](https://github.com/tlaplus/tlaplus/releases/tag/v1.7.4):

```
export TLA2TOOLS=/path/to/tla2tools.jar TLA_JAVA=/path/to/java
python3 tests/run.py test_formal_conversation test_formal_code_threads test_formal_flows
```

Without `TLA2TOOLS`, the TLC tests skip with "not proven": nothing was checked. `BETTER_AI_SLOW_TLA`
adds the configs that run on demand: `thread` or `conversation` for one model's, `1` for all. Most take a few minutes
at most; the largest, `fix-agent-larger`, can take an hour.

After a change to a model, regenerate its fixture and commit it with the model:

```
python3 tests/formal/thread_states.py   # thread.tla
python3 tests/formal/orderings.py       # the flows
```

After editing the PlusCal part of a flow model, translate it first:
`java -cp tla2tools.jar pcal.trans -nocfg <flow>.tla`.

### Add a model

`tests/formal/README.md` gives the steps:

1. Pick a flow where two participants act on shared state at the same time.
2. Write one label per access to shared state.
3. Map each label to its call in `formal.json`.
4. State each property as a spec requirement.
5. Give an as-built config, and a config that removes a safeguard and must fail.
6. Write `replay.py`, and mark the as-built configs for replay.
