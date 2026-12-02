---
name: refactor
description: Use for a change of structure, dependency or data format that keeps behaviour, such as a refactor, a dependency upgrade or a data migration.
---

# Mode: refactor or migration

FOLLOW these steps in order. The general rules of SKILL.md apply throughout.

## 1. Update the spec

KEEP a spec for every change, however small: a one-line change needs one requirement. MAKE the change folder with `python3 <skill dir>/scripts/better.pyz create .code/<change> --by <your agent name, such as builder>`, with the goal, the design and the mode as JSON on stdin. READ [../formats/spec.md](../formats/spec.md) and ADD each requirement with `python3 <skill dir>/scripts/better.pyz add .code/<change> spec --by <your agent name>`, in the format's fields, always: from the existing spec when one covers the change. ADD a requirement that observable behaviour stays the same: LIST the paths the change touches, and for a data migration, the data it moves. IF the repo keeps specs in a spec tool, such as OpenSpec, Spec Kit or Kiro, UPDATE its files from it. WHEN the design is an architect folder, the change's spec is the copy of its spec in the change folder: CHANGE it there with `set`.

IF the design says some behaviour changes, that part is not this change: LIST it as a proposed next step, or, under a coordinator, as its own task.

FOR a data migration, IF the design does not say what happens to records the old format allows and the new one does not, ASK the user. WHEN the new format needs a value the old data does not hold, FILL the weakest honest value, such as the lowest grade, `null` for not recorded, or unconfirmed, never a guess that claims more, and LIST every kind of fill with its count in the hand-back.

WHEN the work spans several sessions, people or agents, ALSO ADD the tasks now: READ [../formats/tasks.md](../formats/tasks.md) and ADD each with `python3 <skill dir>/scripts/better.pyz add .code/<change> task --by <your agent name>`, with every task `todo`.

## 2. Pin the current behaviour

PIN the behaviour of every path in the spec with checks: the existing tests, plus checks you add where a path has none. Each check compares the result with an expected value. FOR a data migration, ALSO PIN the record counts and a sample of records.

RUN the checks on the current code: they PASS, and you RECORD the results.

KEEP a copy of these checks: COMMIT them IF you work on a branch created for this change; OTHERWISE, COPY them to `.code/<change>/checks/`.

From now on, WHEN a check fails, CHANGE the code, not the check. DO NOT edit, skip or delete a check, or write code for its inputs. This mode allows no change to an existing check. IF a check looks wrong, STOP and ASK the user.

## 3. Refactor the code

CHANGE the structure, dependency or data format. FOLLOW the codebase's existing patterns, and SAY why where you depart from them. CHANGE no behaviour, and LIST anything else worth changing as a proposed next step. DO the work yourself; USE sub-agents only to read. REMOVE edits left over from approaches you abandoned.

REMOVE the code and the tests that only served what the refactor replaces. IN the code you write, PARSE structured data, such as JSON, HTML, CSV or a URL, with a parser, not with a regular expression or string replacement. TREAT this paragraph as a guide, not a rule.

## 4. Test the refactor

RUN, on the final code:

1. The checks of step 2. Any difference from the recorded results is a defect of the change.
2. FOR a data migration, the record counts, the same sample of records, and the records the old format allows and the new one does not.
3. A smoke check that the program starts and its main path works.
4. The static, type, lint and security checks the project uses.
5. WHEN the paths the change touches give the same result for the same input, and the old version can still run: the old and the new code on the same inputs, including generated ones, comparing results, errors and the side effects the change could affect. CHECK a difference against the contract and the input before you call it a defect.

COMPARE the checks with the copy of step 2. ASK the user about any difference.

FIX each failure in the code, THEN RUN the checks again. STOP and REPORT what fails, what you tried and the cause you suspect WHEN the same check fails twice for the same reason, WHEN three rounds have not made all checks pass, or WHEN a fix breaks a check that passed before.

DO NOT describe results you did not observe. Behaviour is kept only IF every check of step 2 gave its recorded result on the final code, and item 5 found no difference you could not explain by the contract.

IF there is a task list, SET the `status` of each task whose check you saw pass to `done` with `python3 <skill dir>/scripts/better.pyz set .code/<change> <task id>`, in a command of its own.
