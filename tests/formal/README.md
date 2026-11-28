# TLA+ models and their link to the code

How the models are linked to the code, what a pass proves, and how to run them: [docs/testing.md](../../docs/testing.md#formal-verification).

```
tests/formal/
  tlc.py                runs TLC (TLA2TOOLS, TLA_JAVA)
  tla_values.py         reads the states TLC dumps
  harness.py            reads every ordering from TLC's state graph; replays one against the real commands
  orderings.py          writes <flow>/orderings.json from TLC (--check compares)
  thread_states.py      writes conversation/thread-states.json.gz from TLC (--check compares)
  thread-states.js      page.js's fold on the logs made from that fixture
  conversation/         the thread state machine (README.md there)
  <flow>/
    <flow>.tla          the PlusCal model and its translation (MODULE <flow>)
    formal.json         the links: properties -> spec ids, model steps -> flow steps -> code calls, assumptions, configs
    replay.py           setup, one command per model process, CHECKS, and the invariants as checks on the real files
    orderings.json      every ordering of the configs marked "replay", with what the model breaks (generated)
    as-built-*.cfg      the model of the code as it is
    without-*.cfg       a safeguard removed: must break a property (shows the property can fail)
    fix-*.cfg           a proposed fix: must hold
```

Tests: `tests/test_formal_flows.py` (flows), `tests/test_formal_code_threads.py` (thread fold),
`tests/test_formal_conversation.py` (conversation configs).

## How a flow gets its model

1. **Pick the flow and its requirements.** A flow qualifies when two or more of its participants can act at the same
   time on shared state (a file, a server, a queue), or a record moves through statuses. Its requirements are the spec
   records whose statement constrains every ordering, retry or status change of those steps. Requirements about
   formats, wording or a single call go to tests, not here.
2. **One model step per access to shared state.** Each read, check, write, append, rename, lock, network send or
   receive on shared state is one PlusCal label. Local computation joins the access that follows it. Each step maps,
   in `formal.json`, to the flow step it implements and to the one function call that does it (`module:function`,
   with `args` when the same function touches other state too). A step with no code (a lock the code lacks) maps to
   `null`.
3. **Write what each access is assumed to guarantee** (atomic append, atomic rename, a stat that changes on write) as
   `assumptions`, each with the call it is about.
4. **Each property is a requirement.** An invariant per spec id (or a few ids), with `says` restating it in plain
   words. A property no spec record states is a gap to report, not one to add.
5. **Configurations.** `as-built` models the code as it is: the smallest process counts that can show a problem
   (two of each kind is usually enough). If the as-built model holds, add a `without-*` configuration that removes one
   safeguard the code has (the check, the lock, the retry, `O_EXCL`) and must break a property; otherwise the
   property may be one that never fails. If it breaks, add a `fix-*` configuration with the smallest fix that holds,
   and a larger one (three of a kind) to check it.
6. **Replay.** `replay.py` gives the setup, the command each model process runs, `CHECKS` (the invariants it can read
   from the real files and output) and `check`, which reads them once every process has exited. Mark each `as-built`
   config a replay can drive `"replay": true` in `formal.json` and run `python3 tests/formal/orderings.py`. Every
   ordering is then replayed: the code must take the mapped calls in the model's order (else `Mismatch`: fix the model
   or the mapping, never the ordering) and break exactly what the model breaks. A flow the replay cannot drive says so
   in `replay.py` ("no commands"), and docs/testing.md lists it as not linked.

What a pass shows: the property holds in the model for the configured process counts, under the listed assumptions.
What the replay shows: on every ordering a replay can make for those counts, the code does what the model does. Neither
covers larger counts, crashes the model leaves out, or orderings inside one mapped call.
