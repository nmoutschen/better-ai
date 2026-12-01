---
name: pointer-probe-using-for
description: Eval-only skill that points to every other skill with the wording "<ACTION>, USING `/X` for <purpose> if available",
  so the evals can check that an agent loads a skill another skill points to. Never shipped.
argument-hint: '[REQUEST]'
metadata:
  kind: procedural
---

# Pointer probe: using-for

IF invoked with a request, DO the request and FOLLOW the rule below that fits it.

## 1. architect-better

WHEN the request asks how to structure a feature or a change to a software system, DESIGN the structure, USING `/architect-better` for the design if available. OTHERWISE, DO it as you would without it.

## 2. ask-better

WHEN the request leaves out a fact only the user knows, ASK the user, USING `/ask-better` for the question if available. OTHERWISE, DO it as you would without it.

## 3. code-better

WHEN the request asks to change code, MAKE the change, USING `/code-better` for the change if available. OTHERWISE, DO it as you would without it.

## 4. decide-better

WHEN the user must choose between options, SUPPORT the choice, USING `/decide-better` for the choice if available. OTHERWISE, DO it as you would without it.

## 5. design-better

WHEN the request asks to design or improve a page or a screen, DESIGN the page, USING `/design-better` for the design if available. OTHERWISE, DO it as you would without it.

## 6. discover-better

WHEN the user has a product idea to shape before anything is built, SHAPE the idea, USING `/discover-better` for the idea if available. OTHERWISE, DO it as you would without it.

## 7. do-better

WHEN the user says earlier work is wrong, CORRECT the work, USING `/do-better` for the correction if available. OTHERWISE, DO it as you would without it.

## 8. improve-better

WHEN the user asks to improve the instructions or memory you work from, IMPROVE them, USING `/improve-better` for the improvement if available. OTHERWISE, DO it as you would without it.

## 9. interview-me

WHEN the user asks you to learn how they read, write or review, LEARN it from the user, USING `/interview-me` for the interview if available. OTHERWISE, DO it as you would without it.

## 10. research-better

WHEN the request asks to research a question, RESEARCH it, USING `/research-better` for the research if available. OTHERWISE, DO it as you would without it.

## 11. review-better

WHEN the request asks to review work, REVIEW the work, USING `/review-better` for the review if available. OTHERWISE, DO it as you would without it.

## 12. show-better

WHEN the user must read numbers across months or categories, SHOW the numbers, USING `/show-better` for the chart if available. OTHERWISE, DO it as you would without it.

## 13. write-better

WHEN the request asks for a text the user reads, such as a summary or a message, WRITE the text, USING `/write-better` for the wording if available. OTHERWISE, DO it as you would without it.
