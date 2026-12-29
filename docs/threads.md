# How a thread of a live page works

Every live page has a conversation between the user and the agent. It is made of **threads**: a message that starts one,
and every message under it. This page holds the rules that say what state a thread is in. A state is never stored. It
is read back from `conversation.jsonl`, the log of the conversation, in one pass over its events.

Two copies of the code follow these rules, and must give the same threads for the same log:

- `threads` in `src/better_ai/page/conversation.py`, which `pending`, `status` and `reply` use;
- `pageThreads` in `src/better_ai/page/page.js`, which draws the panel.

`tests/fixtures/threads.json` holds logs that both are run on, and `tests/formal/conversation/thread.tla` is the formal
model of the same rules ([testing.md](testing.md#formal-verification)). A change to a rule changes this page, both
copies, the model and the fixtures. The labels in brackets, such as (D12), are the names the code and the tests use.

## States

| State | In the code | Means |
| --- | --- | --- |
| Your turn | `you` | The agent asked something in the thread, and the user has not written since. |
| Agent's turn, not seen | `agent`, step `new` | The user wrote, and the agent has not read it yet. |
| Agent's turn, seen | `agent`, step `seen` | The agent read the user's latest message. |
| Agent's turn, working | `agent`, step `working` | The agent is working on it. |
| Done | `done` | The agent finished it, or the user closed it. |

A thread also says whether **the user closed it**. A thread the agent finished stays in the panel's Open list until the
user closes it with ✓. Open holds every thread the user has not closed, and All holds every thread.

## What starts a thread

| Event | Starts as |
| --- | --- |
| a message, comment or answer of the user's that the agent tracks | Agent's turn, not seen |
| a question of the agent's (`reply --state asked`) | Your turn |
| a report of the agent's (`reply` without `--to`) | Done, and open until the user closes it (D13) |
| an action of the user's that is no message to the agent, such as a verdict or a confirmation | Done, closed by the user (D8) |
| a worker's report that it closed a question | Done, closed by the user (D10) |

A page that shows decision records starts a thread for each one too, in `pageThreads` only, since they are not in the
log: Your turn while the decision waits, Done once the agent decided it or it took its default, and Done, closed by the
user, once the user answered it (D14). An answer the record has not taken yet, such as a change of mind, is the agent's
turn (D15).

An event belongs to the thread it names in `to`, or to the thread of the message it names there. An answer names its
decision. A comment sent again with the same id is an edit: the thread keeps its state, takes the new words and is no longer deleted.

## What changes a thread

| Event | In | The thread becomes |
| --- | --- | --- |
| the user writes in it, or reopens it | any state | Agent's turn, not seen, and no longer closed |
| the user closes it with ✓, or the agent records the user's acceptance in words | any state | Done, closed by the user |
| the agent's status `asked` | any thread the user has not closed | Your turn |
| the agent's status `done` | any thread the user has not closed | Done |
| the agent's status `seen` or `working` | Agent's turn | Agent's turn, with that step |
| the user deletes their comment | any state | deleted: `pending` does not list it |

A reply alone changes no state: `reply` writes a status with it, `done` unless the agent says otherwise.

## What changes nothing, on purpose

- **An agent's status on a thread the user closed.** Only the user opens it again.
- **`seen` or `working` in Your turn.** The thread still waits on the user.
- **A status the agent decided too early (D12).** Each status carries `read`, the line of the last event the agent had
  read. It counts only if that covers the user's latest event in the thread. Without this rule, a late `done` or
  `asked` would hide a message the agent never saw. `status` and `reply --to` also refuse such a `read` before they
  write.

## Seen follows from reading

Once the agent's `read` covers the user's latest event in a thread, that thread shows at least Seen, also when the
status that carried the `read` was for another thread. A status on a thread that holds nothing of the user's, such as
the agent's own report, is no sign of reading.

## Logs from before these rules

- A status without `read` counts.
- A `done` without `read` closes the thread as the user's ✓ does (D13).
- A report without a status of its own, in which the user wrote nothing, is closed (D13).

## Controls

| State | Buttons |
| --- | --- |
| Your turn | ✓ and Answer |
| Agent's turn | ✓ and Reply |
| Done by the agent | ✓ and Reopen |
| Done, closed by the user | Reopen |

These are the same on every page, with two exceptions:

- A page's own kind of message can bring buttons of its own. While the user has not closed the thread, they stand where
  Answer or Reply would, also on a done thread, before Reopen. A decision brings "Answer" ("Reply" once it asks
  nothing) and, while it waits and has a default, "Use the default".
- A thread without an id has no buttons, since a close or a reopen names its thread by id. A verdict from before
  verdicts had ids is one.

✓ can be undone for a few seconds before it is recorded.
