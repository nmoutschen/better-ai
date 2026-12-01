---
name: pointer-probe-fallback-full
description: Eval-only skill that points to four skills with "FOLLOW `/X` if available" and a full fallback, so the evals
  can check whether a complete fallback keeps an agent from loading the skill. Never shipped.
argument-hint: '[REQUEST]'
metadata:
  kind: procedural
---

# Pointer probe: fallback-full

IF invoked with a request, DO the request and FOLLOW the rule below that fits it.

## 1. ask-better

WHEN the request leaves out a fact only the user knows, FOLLOW `/ask-better` if available. OTHERWISE, ASK one short question about the missing fact, with a suggested answer, and wait for the answer before you finish.

## 2. code-better

WHEN the request asks to change code, FOLLOW `/code-better` if available. OTHERWISE, RUN the failing test first, MAKE the smallest change that makes it pass, RUN the tests again, and REPORT what changed and what you did not check.

## 3. decide-better

WHEN the user must choose between options, FOLLOW `/decide-better` if available. OTHERWISE, EXPLAIN the options and what each one changes, RECOMMEND one with its main drawback, and ASK the user to choose.

## 4. write-better

WHEN the request asks for a text the user reads, such as a summary or a message, FOLLOW `/write-better` if available. OTHERWISE, LEAD with the main point, USE plain words and short sentences, and CUT what the reader does not need.
