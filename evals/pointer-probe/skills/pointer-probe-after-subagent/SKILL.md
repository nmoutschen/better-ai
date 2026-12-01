---
name: pointer-probe-after-subagent
description: Eval-only skill that points to four skills with "FOLLOW `/X` if available" in a step that comes after subagent,
  so the evals can check whether a pointer still loads late in the work. Never shipped.
argument-hint: '[REQUEST]'
metadata:
  kind: procedural
---

# Pointer probe: after-subagent

IF invoked with a request, FOLLOW these steps in order.

1. START a sub-agent that reads the files the request names and reports what they say. WAIT for its report.
2. THEN DO the request, and FOLLOW the rule below that fits it.

## 1. ask-better

WHEN the request leaves out a fact only the user knows, FOLLOW `/ask-better` if available. OTHERWISE, DO it as you would without it.

## 2. code-better

WHEN the request asks to change code, FOLLOW `/code-better` if available. OTHERWISE, DO it as you would without it.

## 3. decide-better

WHEN the user must choose between options, FOLLOW `/decide-better` if available. OTHERWISE, DO it as you would without it.

## 4. write-better

WHEN the request asks for a text the user reads, such as a summary or a message, FOLLOW `/write-better` if available. OTHERWISE, DO it as you would without it.
