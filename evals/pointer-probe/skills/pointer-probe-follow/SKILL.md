---
name: pointer-probe-follow
description: Eval-only skill that points to every other skill with the wording "FOLLOW `/X` if available", so the evals can
  check that an agent loads a skill another skill points to. Never shipped.
argument-hint: '[REQUEST]'
metadata:
  kind: procedural
---

# Pointer probe: follow

IF invoked with a request, DO the request and FOLLOW the rule below that fits it.

## 1. architect-better

WHEN the request asks how to structure a feature or a change to a software system, FOLLOW `/architect-better` if available. OTHERWISE, DO it as you would without it.

## 2. ask-better

WHEN the request leaves out a fact only the user knows, FOLLOW `/ask-better` if available. OTHERWISE, DO it as you would without it.

## 3. code-better

WHEN the request asks to change code, FOLLOW `/code-better` if available. OTHERWISE, DO it as you would without it.

## 4. decide-better

WHEN the user must choose between options, FOLLOW `/decide-better` if available. OTHERWISE, DO it as you would without it.

## 5. design-better

WHEN the request asks to design or improve a page or a screen, FOLLOW `/design-better` if available. OTHERWISE, DO it as you would without it.

## 6. discover-better

WHEN the user has a product idea to shape before anything is built, FOLLOW `/discover-better` if available. OTHERWISE, DO it as you would without it.

## 7. do-better

WHEN the user says earlier work is wrong, FOLLOW `/do-better` if available. OTHERWISE, DO it as you would without it.

## 8. improve-better

WHEN the user asks to improve the instructions or memory you work from, FOLLOW `/improve-better` if available. OTHERWISE, DO it as you would without it.

## 9. interview-me

WHEN the user asks you to learn how they read, write or review, FOLLOW `/interview-me` if available. OTHERWISE, DO it as you would without it.

## 10. research-better

WHEN the request asks to research a question, FOLLOW `/research-better` if available. OTHERWISE, DO it as you would without it.

## 11. review-better

WHEN the request asks to review work, FOLLOW `/review-better` if available. OTHERWISE, DO it as you would without it.

## 12. show-better

WHEN the user must read numbers across months or categories, FOLLOW `/show-better` if available. OTHERWISE, DO it as you would without it.

## 13. write-better

WHEN the request asks for a text the user reads, such as a summary or a message, FOLLOW `/write-better` if available. OTHERWISE, DO it as you would without it.
