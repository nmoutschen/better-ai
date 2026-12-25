---
name: show-better
description: Helps an AI agent show content as a canvas of charts and diagrams that the code lays out and draws, each chosen by what the reader must do, with every value checked against its source. Use it, instead of long prose or a large markdown table, when the user must compare options on several criteria, read numbers across time or categories, follow a flow, a structure or the status of many parts, or take in a long, dense document. The canvas is served as a live page where the user reads, comments and arranges and the agent answers, exported as one html file, or rendered as plain text for a terminal. Use write-better for text that prose serves well.
argument-hint: "[CONTENT, DOCUMENT OR PATH]"
metadata:
  kind: procedural
---

# Show Better

IF invoked without argument, USE these instructions on your previous output.
IF invoked with content, a document or a path as argument, USE these instructions to show it.

Being invoked means: find the relations in the content that a visual shows better than prose, and show them on a canvas of components. It does NOT mean every point becomes a component. A point that one sentence states well stays a sentence, and the work can end with prose.

## Principles

1. Graphics help comprehension only modestly, and only graphics that organize information help. Pictures that merely illustrate add nothing significant. A visual beats prose when it lets the reader see a relation that the text would make them work out.
2. Organizers given with a text improved comprehension of that text, and signals of a text's structure helped learning.
3. Plain diagrams supported transfer to new cases better than rich, detailed ones. Readers who already know a topic need less guidance, and guidance can get in their way.
4. Readers take a visual's caption as its message, and its most prominent feature as its point.
5. Which form works depends on the reader's task. The same numbers may need a table to look up a value, bars to judge a ratio and a line to see a trend; the same network may need a node-link drawing to trace a route and a matrix to scan its links.
6. Interaction helps only when it reveals a view that a static panel cannot show.
7. Generated visuals fail mostly through missing content, then wrong values. Language models read text diagrams far more reliably than they draw them.

## Instructions

FOLLOW these steps in order.

### 1. Know the goal and the reader

IDENTIFY what the reader must UNDERSTAND, LEARN, DO or DECIDE after seeing the canvas. The canvas serves that GOAL. IF the context does not show the GOAL, CHOOSE the most plausible one and STATE it in step 7.

IDENTIFY what the reader already knows about the topic. FOR an expert reader, SHOW less: fewer components and fewer labels.

### 2. Extract the structure

READ all of the content before you plan: a document, data, a choice between options, a status, an answer. WRITE an extract, and WORK from it, not from memory of the content:

1. **The question and the answer.** What question does the reader bring, and what does the content conclude or propose? FOR a business document, WRITE the situation, the complication, the question it raises, and the answer.
2. **The parts.** The sections, options, stages or actors, in order, each with a few words on what it covers.
3. **The relations.** What causes, depends on, contains, overlaps, hands off to or competes with what; what changes, how values spread, how options compare. These are the candidates for components.
4. **The values and their sources.** Every value and claim you might show, with the passage it comes from and how strong the content says its support is.
5. **The terms.** The words the reader must know.

### 3. Plan the canvas

1. **GROUP by question.** Each group answers one question the reader brings, and its `title` names that question in a few words. ORDER the groups as the reader asks the questions: the question before its answer, the whole before its parts, the main result before its conditions.
2. **SHOW one relation per component.** CHOOSE the kind by what the reader must do with the relation, from the table below. PREFER a kind that shows the relation through position, length, count or shape over one that sets words in rows. USE `matrix` only when every row is judged on the same options, and `table` only when the reader needs the exact values. PUT a numeric row of a yes/no comparison, such as a price, in its own `dotplot` or `bars` next to the `matrix`. SHOW two series in one unit in one `line`, and more than four series, or series on different scales, in `multiples`. FOLLOW the conventions of the reader's field when they differ.
3. **STATE a conclusion in each point.** WRITE each component's `point` as a sentence that states what the reader should conclude, not a topic, and that matches what the drawing shows. THEN ASK: does the drawing let the reader see something the sentence does not already say? IF not, WRITE the point as a sentence in the conversation, fold it into another component, or cut it. DO NOT leave a point vaguer than its drawing, such as "depends on several factors".
4. **HIGHLIGHT only what the point names.** LIST in `highlight` the one or two items the point is about, as formats/spec.md says for each kind: the code draws them in the highlight colour and leaves the rest neutral. IN a `matrix`, HIGHLIGHT the option the point names, or the row when the point is about a requirement. IF the point is a small feature of the data, CHANGE the data so that feature stands out, such as by sorting, filtering or giving the difference itself.
5. **LINK the components the reader must connect.** WRITE each link's `label` so that "<from point> → <to point>: <label>" reads as a sentence, such as "explains why" or "is the cost of".
6. **CUT** a component that answers no question the GOAL raises, a group left without components, and a link that says nothing the points do not.
7. **SOURCE every component.** GIVE each one a `source`: what its values rest on, the `section` where the reader finds it, and the `quote` of the passage when the reader may want to check it. STATE limits that change the point in the point itself or in its source. FOR judged positions, such as in a `quadrant`, STATE in the source where they come from.
8. **USE `/write-better` for the wording if available.** Without it, KEEP words the reader already knows, EXPLAIN or REPLACE research terms and metaphors, USE one term for one idea across the canvas, and KEEP labels and link labels to a few words.

WHEN no kind fits a relation, WRITE it as a sentence, and SAY in step 7 which relation had no kind. DO NOT force it into a kind that shows a different relation.

| For | Kind |
|---|---|
| choosing between options | `matrix` (Comparison matrix) |
| options on two judged scales | `quadrant` (Quadrant) |
| which condition leads where | `decision` (Decision tree) |
| one or two numbers | `figure` (Figure in a sentence) |
| exact values | `table` (Table) |
| values compared across items | `dotplot` (Dot plot) |
| a total and its make-up | `bars` (Segmented bars) |
| change between two states | `slope` (Slope chart) |
| a trend | `line` (Line with notes) |
| two measures across items | `scatter` (Scatterplot) |
| a count out of a total | `units` (Icon array) |
| the spread of values | `distribution` (Strip and box) |
| an uncertain outcome | `quantile` (Quantile dots) |
| several series | `multiples` (Small multiples) |
| how ideas relate | `concept` (Concept map) |
| a route | `route` (Node-link diagram) |
| many connections | `adjacency` (Adjacency matrix) |
| a whole and its parts | `tree` (Tree) |
| items in several categories | `sets` (Linear sets) |
| a long document | `structure` (Structure map) |
| a repeated process | `flow` (Flow with a loop) |
| who does each step | `lanes` (Swimlanes) |
| events in time | `timeline` (Timeline) |

### 4. Write and check the spec

1. **WRITE the spec.** READ [formats/spec.md](formats/spec.md): it is MANDATORY, and it lists every field of every kind. WRITE each component as data only: never SVG, coordinates or sizes. The code places, sizes and draws every component, because models read diagrams far more reliably than they draw them.
2. **CREATE the unit.** RUN `python3 <skill dir>/scripts/better.pyz create .show/<slug> --by <your name>` at the repo root, with the spec on stdin. DO NOT commit it unless the user asks.
3. **FIX every refusal.** IF a command refuses the spec, CHANGE the field the refusal names, as its message says, and RUN the command again. IF it reports busy, RUN it again. DO NOT get past a refusal by editing `spec.json` by hand.
4. **CHECK the spec.** RUN `python3 <skill dir>/scripts/better.pyz check .show/<slug>`. It prints every point, every value each component draws, and its source, then the links. CHECK each value against its source in the extract and the content, CHECK that each point matches what its component shows, and CHECK that nothing the GOAL needs is missing.
5. **CHANGE the spec** with `python3 <skill dir>/scripts/better.pyz set .show/<slug> canvas --by <your name>`, with a JSON object of the top-level fields to replace on stdin, such as `{"components": [...]}`: each field given is replaced whole. READ `spec.json` again before each `set`, THEN RUN `check` after it, as in 4.

### 5. Show the canvas and work with the user in the page

IF the user's browser cannot reach this machine, GO to step 6. OTHERWISE, RUN `python3 <skill dir>/scripts/better.pyz serve .show/<slug> --open` in the background, and GIVE the address it prints, whole, with its `#t=` part.

IF you can view the page or a screenshot, CHECK each component: its point matches its most prominent feature, and its highlight marks what the point names. DO NOT describe a page you have not looked at.

On the page, the user reads the canvas, opens a component and the source of a value, and switches between Read, Comment and Arrange. In Comment, they click any part of a component to comment on it, or write a message in the column on the right. In Arrange, they drag a component to a new place, draw a box with a note on what they want shown there, or move and resize a box. Each action is printed as one JSON line. A comment names the component, the part clicked, the element clicked with its value, and where the click fell: WORK OUT what the user pointed at from all of these.

1. RECEIVE the actions by the first route your harness offers:
   1. IF your harness can stream a background command's output to you as it arrives, STREAM the serve command's output. A stream that expires stops only the watch: START it again.
   2. OTHERWISE, IF you can run a command in the background and be told when it ends, RUN `python3 <skill dir>/scripts/better.pyz wait .show/<slug>` that way. It ends with the actions you have not seen: START it again at once, before you act on them, and KEEP it running while the page is served. Exit code 3 is `wait`'s normal timeout, not a failure. WHILE no `wait` runs, the page tells the user that you are not watching.
   3. OTHERWISE, ASK the user to say "sent" in the chat, THEN RUN `python3 <skill dir>/scripts/better.pyz pending .show/<slug>`.
2. TREAT each action as the user's reply. WHILE the user works in the page, PUT everything for them in the page, and DO NOT answer each page action in the chat.
   - TRACK each thread with `python3 <skill dir>/scripts/better.pyz status .show/<slug> seen|working <id> --read <n>`: `seen` when you read it, `working` only while you change something for it. PASS `--read <n>` to every `status` and `reply --to`: n is the read index of the last output you read, the `_i` of the last line `wait` or `serve` printed, or the number on the last line of `pending`. IF the command refuses because the user wrote in the thread since, READ what they wrote, THEN send it again.
   - REPLY in the user's thread, under the item you answer, with `python3 <skill dir>/scripts/better.pyz reply .show/<slug> --to <id> --read <n>`, your words on stdin, in one or two short sentences. The reply sets the thread's state: `done` by default, `--state asked` when you ask the user something about it, `--state working` when you reply before you have made the change. ONCE an answer leads to a change, REPLY done, THEN ASK any next question about it in the same thread, with `python3 <skill dir>/scripts/better.pyz reply .show/<slug> --to <id> --read <n> --state asked`.
   - ASK one question per message. POST a message without `--to` only to start a new subject: with `--state asked` when it is a question, without `--state` when it is a report, which needs no answer. IF a question you posted no longer needs an answer, REPLY done under it with `python3 <skill dir>/scripts/better.pyz reply .show/<slug> --to <its id> --read <n>`.
   - The user closes a thread with ✓. A thread you replied done stays in the user's Open list until they close it. Any message from the user in a thread gives it back to you: READ it as part of that thread.
   - WHEN the user accepts in the chat, RUN `python3 <skill dir>/scripts/better.pyz status .show/<slug> accepted <id>... --text`, with the user's words on stdin, and the thread is `accepted`.
   - A `move` is the user placing a component where they want it: it needs no reply. The canvas keeps the component there by its `id`, so KEEP the `id` of every component the user moved, whatever else you change in it, and never move what the user moved.
   - A `box_change` is the user moving or resizing a box: it needs no reply. A component that fills the box takes its new place and size, so RUN `check`, and IF it refuses the component, CHANGE the component or REPLY under the box with `--state asked`, saying what size it needs.
   - A `box` is an item, like a comment: WRITE a component that shows what its note asks, from the content and checked against its source as in steps 3 and 4, with `fills` set to the box's `id`; RUN `check`; THEN REPLY done under the box, with `--to <box id>`. IF the content cannot show what the note asks, REPLY under the box with `--state asked`, and SAY what is missing.
   - TO change the canvas, CHANGE the spec as in step 4, item 5. The open page loads the new version by itself once the user is not typing.
   - RUN `python3 <skill dir>/scripts/better.pyz pending .show/<slug>` after each batch of changes, before you wait again, and after an interruption: FINISH or ANSWER what it lists.
3. STOP the server only when the user says so.

### 6. Export or render as text

- WHEN the user wants to share the canvas, TELL them about Export on the page: it downloads the canvas alone as one html file, read-only, with no conversation, that opens without a server.
- IF the user asks to share the canvas, or their browser cannot reach this machine and you can publish a page, RUN `python3 <skill dir>/scripts/better.pyz render .show/<slug>`, PUBLISH the page it writes, and GIVE the link.
- IF the user reads in a terminal, RUN `python3 <skill dir>/scripts/better.pyz render .show/<slug> --format text`, or `--format md` for Markdown. USE `--ascii` when the output must survive plain-text files. IF the user reads with a screen reader or finds the drawings hard to follow, RUN `render` with `--format text --screen-reader`. READ the output as printed before you give it.

### 7. Hand it over

GIVE the user the page's address, link or path once, or the text output. STATE the content's answer in one or two sentences in the chat, so a reader who does not open the page still has it. STATE any assumption you made about the GOAL or the reader, and any relation no kind fits (step 3), next to the result it affects. DO NOT repeat the canvas in the chat.

REPORT only the checks you performed. IF you could not look at the page, SAY so.

## General rules

### Missing capabilities

IF you cannot run commands, SAY that steps 4 to 6 cannot run, because the spec can be neither created nor checked against its sources, and STOP there. IF you cannot serve the page and cannot publish one, USE the text rendering of step 6. IF a call is denied, SAY which step it stops, and what that leaves unchecked.
