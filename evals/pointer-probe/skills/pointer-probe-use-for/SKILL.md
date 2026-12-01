---
name: pointer-probe-use-for
description: Eval-only skill that points to every other skill with the wording "USE `/X` for <purpose> if available", so the
  evals can check that an agent loads a skill another skill points to. Never shipped.
argument-hint: '[REQUEST]'
metadata:
  kind: procedural
---

# Pointer probe: use-for

IF invoked with a request, DO the request and FOLLOW the rule below that fits it.

## 1. architect-better

WHEN the request asks how to structure a feature or a change to a software system, USE `/architect-better` for the design if available. OTHERWISE, DO it as you would without it.

## 2. ask-better

WHEN the request leaves out a fact only the user knows, USE `/ask-better` for the question if available. OTHERWISE, DO it as you would without it.

## 3. code-better

WHEN the request asks to change code, USE `/code-better` for the change if available. OTHERWISE, DO it as you would without it.

## 4. decide-better

WHEN the user must choose between options, USE `/decide-better` for the choice if available. OTHERWISE, DO it as you would without it.

## 5. design-better

WHEN the request asks to design or improve a page or a screen, USE `/design-better` for the design if available. OTHERWISE, DO it as you would without it.

## 6. discover-better

WHEN the user has a product idea to shape before anything is built, USE `/discover-better` for the idea if available. OTHERWISE, DO it as you would without it.

## 7. do-better

WHEN the user says earlier work is wrong, USE `/do-better` for the correction if available. OTHERWISE, DO it as you would without it.

## 8. improve-better

WHEN the user asks to improve the instructions or memory you work from, USE `/improve-better` for the improvement if available. OTHERWISE, DO it as you would without it.

## 9. interview-me

WHEN the user asks you to learn how they read, write or review, USE `/interview-me` for the interview if available. OTHERWISE, DO it as you would without it.

## 10. research-better

WHEN the request asks to research a question, USE `/research-better` for the research if available. OTHERWISE, DO it as you would without it.

## 11. review-better

WHEN the request asks to review work, USE `/review-better` for the review if available. OTHERWISE, DO it as you would without it.

## 12. show-better

WHEN the user must read numbers across months or categories, USE `/show-better` for the chart if available. OTHERWISE, DO it as you would without it.

## 13. write-better

WHEN the request asks for a text the user reads, such as a summary or a message, USE `/write-better` for the wording if available. OTHERWISE, DO it as you would without it.
