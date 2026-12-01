---
name: pointer-probe-fallback-short
description: Eval-only skill that points to four skills with "FOLLOW `/X` if available" and a short fallback, so the evals
  can check whether a complete fallback keeps an agent from loading the skill. Never shipped.
argument-hint: '[REQUEST]'
metadata:
  kind: procedural
---

# Pointer probe: fallback-short

IF invoked with a request, DO the request and FOLLOW the rule below that fits it.

## 1. ask-better

WHEN the request leaves out a fact only the user knows, FOLLOW `/ask-better` if available. OTHERWISE, DO it as you would without it.

## 2. code-better

WHEN the request asks to change code, FOLLOW `/code-better` if available. OTHERWISE, DO it as you would without it.

## 3. decide-better

WHEN the user must choose between options, FOLLOW `/decide-better` if available. OTHERWISE, DO it as you would without it.

## 4. write-better

WHEN the request asks for a text the user reads, such as a summary or a message, FOLLOW `/write-better` if available. OTHERWISE, DO it as you would without it.
