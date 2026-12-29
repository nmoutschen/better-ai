# Canvas spec

The spec is one record, type `canvas`. MAKE the unit with `create`, which takes the spec on stdin, and CHANGE it with `set`; the commands below are the ones you use on it.

```
python3 <skill dir>/scripts/better.pyz create .show/SLUG --by AGENT
python3 <skill dir>/scripts/better.pyz set .show/SLUG canvas --by AGENT
python3 <skill dir>/scripts/better.pyz check .show/SLUG
python3 <skill dir>/scripts/better.pyz render .show/SLUG
python3 <skill dir>/scripts/better.pyz render .show/SLUG --format text
python3 <skill dir>/scripts/better.pyz render .show/SLUG --format md
python3 <skill dir>/scripts/better.pyz serve .show/SLUG --open
python3 <skill dir>/scripts/better.pyz wait .show/SLUG --timeout S
python3 <skill dir>/scripts/better.pyz reply .show/SLUG --to ID --read N
python3 <skill dir>/scripts/better.pyz status .show/SLUG seen|asked|working|done ID... --read N
python3 <skill dir>/scripts/better.pyz status .show/SLUG accepted ID... --text
python3 <skill dir>/scripts/better.pyz pending .show/SLUG
```

`create` takes the spec on stdin, `set` the fields it replaces, `reply` and `status --text` the words on stdin. `--read N` is the line of the last event you read: the `_i` of the last line `wait` or `serve` printed, or the number on the last line of `pending`.

`set .show/SLUG canvas` takes a JSON object of the top-level fields to replace, such as `{"components": [...]}`: each field given is replaced whole, so GIVE every component in `components`, not only the one you change, and the fields you leave out stay as they are. READ `spec.json` again before each `set`, because the user may have changed the canvas since you last read it, and RUN `check` after it.

A refusal names the field, the reason and what is allowed: `components[3].data.rows[2].cells[1].mark: unknown mark 'maybe'; use yes, partly, no or unknown`, `links[2].to: no component 'x'; components: a, b, c`. A component whose data passes every check but cannot be drawn without labels or lines colliding is refused with the collision it would make: GIVE fewer items, or shorter labels and notes.

`render` writes `.show/SLUG/page.html`: the canvas alone, with the user's moves, read-only, with no conversation; it opens without a server and is the same file as the page's Export. Text output takes `--width N` (20 or more; plain text wraps at 72 by default, Markdown only when you give it) and `--ascii` (ASCII characters only); a table keeps its columns whatever the width. `--format text --screen-reader` prints each component as sentences and value lists, without box lines, bars, rules or symbols.

## Top level

```json
{
  "type": "canvas",
  "title": "<the answer to the reader's question, as a sentence>",
  "subtitle": "<what the canvas is about or for, in one line>",
  "source": "<where the content comes from>",
  "document": {"title": "<the document the canvas is about>", "address": "https://example.org/the-document"},
  "lang": "en",
  "groups": [
    {"id": "g1", "title": "<the question this group answers>"},
    {"id": "g2", "title": "<the question this group answers>"}
  ],
  "components": [
    {
      "id": "c1",
      "group": "g1",
      "kind": "figure",
      "point": "<the conclusion the reader should draw, as a sentence>",
      "source": {"text": "<what the values rest on>", "section": "<section heading>", "quote": "<the passage, word for word>"},
      "data": {"value": "<figure>", "label": "<what it counts>", "compare": {"value": "<other figure>", "label": "<what that counts>"}}
    },
    {
      "id": "c2",
      "group": "g2",
      "kind": "table",
      "point": "<the conclusion the reader should draw, as a sentence>",
      "source": "<what the values rest on>",
      "data": {"columns": [{"label": "<column>"}, {"label": "<column>"}], "rows": [["<item>", "<value>"]]}
    }
  ],
  "links": [{"from": "c1", "to": "c2", "label": "<what the link means>"}]
}
```

`type` is always `"canvas"`. `create` stamps `at`, `by` and `format`: DO NOT type them. A field outside `data` that is optional may be `null`, which means the same as leaving it out. INSIDE `data`, LEAVE an optional field out: `null` is refused there, except as the `value` of a `bars` item, where it means a value still pending.

| Field | Required | Meaning |
|---|---|---|
| `title` | yes | The answer to the reader's question, as a sentence |
| `subtitle` | yes | What the canvas is about or for, in one line: the banner shows it under the title |
| `source` | no | Where the content as a whole comes from |
| `document` | no | The document the canvas is about: its `title`, and its `address` when it has a URL, so that each component's `section` becomes a link to that section |
| `lang` | no | The language code of the text, such as `en` |
| `groups` | yes | The parts of the canvas, each `{"id", "title"}`, drawn as dashed outlines. Every group holds at least one component |
| `components` | yes | The components, in reading order |
| `links` | no | Arrows from one component to another, each `{"from", "to", "label"}` |

## Every component

A component is data only: never SVG, coordinates or sizes. The code places, sizes and draws every component, and keeps each component the user moved where they put it, by its `id`.

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | A name for the component: letters, digits, `-` and `_`. Links and the user's moves name it. KEEP it when you change the component |
| `group` | yes | The `id` of its group |
| `kind` | yes | How it is drawn: one of the kinds below |
| `point` | yes | The conclusion the reader should draw, as a sentence of at most 120 characters. It captions the component |
| `source` | yes | What its values rest on: `"<text>"`, or `{"text", "section", "quote", "url"}`. `quote` is the passage, shown in place when the reader opens the source; `section` is the heading where the reader finds it, a link when `document` has an `address` and plain text otherwise; `url` a link to the source |
| `highlight` | no | A list of the names of the items the point is about, each a name its kind accepts (listed per kind below): the code draws them in terracotta, and nothing else; `check` refuses any other name |
| `fills` | no | The `id` of a box the user drew in Arrange: the component takes the box's place and size |
| `data` | yes | The kind's data, with the fields its section below lists |

## Links

```json
{"from": "<component id>", "to": "<component id>", "label": "<what the link means>"}
```

The text renderings print each link as `<from point> → <to point>: <label>`. WRITE the label so that line reads as a sentence, such as `explains why` or `is the cost of`.

## Retired kinds

A spec that uses one is refused with what replaces it.

| Kind | Use instead |
|---|---|
| `svg` | a sentence in the conversation, or the kind that shows the relation |
| `text` | a sentence in the conversation, or the kind that shows the relation |
| `numbers` | `figure` |
| `dots` | `distribution` |
| `map` | `structure` |
| `fork` | `decision` |
| `groups` | `tree` or `sets` |
| `pairs` | `matrix` or `dotplot` |
| `effects` | `matrix` or `dotplot` |

## Kinds

The fields of each kind's `data`, what its `highlight` names, and one example of the data with placeholders for its text. The limits are checked by `create`, `set` and `check`.

### `matrix`: Comparison matrix, for choosing between options

- `options` (required): the options compared, one column each; a list of 1 to 12, each text, at most 40 characters
- `uses`: the use cases a reader can filter the rows by; a list of at most 6, each an object
  - `id` (required): the name the rows' `tags` give it; text, at most 20 characters
  - `label` (required): the use case as the filter shows it; text, at most 40 characters
- `groups` (required): the requirements, in groups; a list of 1 to 60, each an object
  - `title` (required): the group's heading; text, at most 40 characters
  - `rows` (required): one requirement per row; a list of 1 to 60, each an object
    - `label` (required): the requirement; text, at most 40 characters
    - `tags`: the `id` of each use case the requirement matters for; a list of at most 6, each text, at most 20 characters
    - `cells` (required): one cell per option, in the order of `options`; a list of 1 to 12, each an object
      - `mark` (required): how far the option meets the requirement; `unknown` when the source does not say; one of `yes`, `partly`, `no` or `unknown`
      - `note`: why, in a few words, shown under the mark; text, at most 8 words and 80 characters

`highlight` names an option, by its name, or a row, by its label.

```json
{"kind": "matrix", "data": {"options": ["<option 1>", "<option 2>", "<option 3>", "<option 4>", "<option 5>", "<option 6>"], "groups": [{"title": "<title>", "rows": [{"label": "<label 1>", "cells": [{"mark": "yes", "note": "<note 1>"}, {"mark": "unknown"}, {"mark": "no"}, {"mark": "no"}, {"mark": "partly"}, {"mark": "yes", "note": "<note 2>"}], "tags": ["<id 1>"]}]}], "uses": [{"id": "<id 2>", "label": "<label 2>"}, {"id": "<id 1>", "label": "<label 3>"}]}}
```

### `quadrant`: Quadrant, for options on two judged scales

- `x` (required): the horizontal scale; an object
  - `label` (required): what the scale judges; text, at most 24 characters
  - `low` (required): the left end; text, at most 12 characters
  - `high` (required): the right end; text, at most 12 characters
- `y` (required): the vertical scale; an object
  - `label` (required): what the scale judges; text, at most 24 characters
  - `low` (required): the bottom end; text, at most 12 characters
  - `high` (required): the top end; text, at most 12 characters
- `items` (required): the options placed; a list of 1 to 12, each an object
  - `id`: a short name a highlight can use; text, at most 30 characters
  - `label` (required): the option; text, at most 30 characters
  - `x` (required): its place on the horizontal scale, 0 at the left end; a number from 0 to 1
  - `y` (required): its place on the vertical scale, 0 at the bottom end; a number from 0 to 1
- `corners`: names for the four quarters; an object
  - `top_left`: the top-left quarter; text, at most 18 characters
  - `top_right`: the top-right quarter; text, at most 18 characters
  - `bottom_left`: the bottom-left quarter; text, at most 18 characters
  - `bottom_right`: the bottom-right quarter; text, at most 18 characters

`highlight` names an item, by its id or label.

```json
{"kind": "quadrant", "data": {"x": {"label": "<label 1>", "low": "<low 1>", "high": "<high 1>"}, "y": {"label": "<label 2>", "low": "<low 2>", "high": "<high 2>"}, "items": [{"label": "<label 3>", "x": 0.55, "y": 0.11}, {"label": "<label 4>", "x": 0.44, "y": 0.48}, {"label": "<label 5>", "x": 0.57, "y": 0.77}], "corners": {"top_left": "<top_left>", "bottom_right": "<bottom_right>"}}}
```

### `decision`: Decision tree, for which condition leads where

- `questions` (required): the questions, in the order they are asked; a no leads to the next one; a list of 1 to 30, each an object
  - `label` (required): the question; text, at most 40 characters
  - `yes` (required): the outcome a yes leads to; text, at most 40 characters
- `otherwise` (required): the outcome when every answer is no; text, at most 40 characters

`highlight` names a question or an outcome, by its label, or the `otherwise` outcome by its text.

```json
{"kind": "decision", "data": {"questions": [{"label": "<label 1>", "yes": "<yes 1>"}, {"label": "<label 2>", "yes": "<yes 2>"}, {"label": "<label 3>", "yes": "<yes 3>"}, {"label": "<label 4>", "yes": "<yes 4>"}, {"label": "<label 5>", "yes": "<yes 5>"}, {"label": "<label 6>", "yes": "<yes 6>"}], "otherwise": "<otherwise>"}}
```

### `figure`: Figure in a sentence, for one or two numbers

- `value` (required): the figure, as it is written, such as 47%; text, at most 20 characters
- `label` (required): what it counts; text, at most 80 characters
- `compare`: the figure it is compared with; an object
  - `value` (required): that figure; text, at most 20 characters
  - `label` (required): what that figure counts; text, at most 80 characters
- `difference`: the difference, as written, such as +8 points; text, at most 20 characters

`highlight` names a part of the figure: `value`, `compare` or `difference`.

```json
{"kind": "figure", "data": {"value": "80%", "label": "<label 1>", "compare": {"value": "92.8%", "label": "<label 2>"}, "difference": "<difference>"}}
```

### `table`: Table, for exact values

- `columns` (required): the columns, in order; a list of 1 to 8, each an object
  - `label` (required): the column heading; text, at most 40 characters
  - `numeric`: `true` when the column holds numbers: it is aligned right; `true` or `false`
- `rows` (required): one list of cells per row, one cell per column; the first cell names the row; a list of 1 to 30, each a list of 1 to 8, each text, at most 40 characters

`highlight` names a row, by its first cell, or one cell, as `<first cell> / <column label>`.

```json
{"kind": "table", "data": {"columns": [{"label": "<label 1>"}, {"label": "<label 2>"}, {"label": "<label 3>", "numeric": true}, {"label": "<label 4>"}], "rows": [["<cell 1>", "<cell 2>", "1%", "<cell 3>"], ["<cell 4>", "<cell 5>", "603", "<cell 6>"], ["<cell 7>", "<cell 8>", "$681.53", "<cell 9>"]]}}
```

### `dotplot`: Dot plot, for values compared across items

- `unit` (required): the unit of the values; text, at most 40 characters
- `keep_order`: `true` to keep the items in the order given instead of sorting them by value; `true` or `false`
- `items` (required): one dot per item; a list of 1 to 30, each an object
  - `id`: a short name a highlight can use; text, at most 40 characters
  - `label` (required): the item; text, at most 40 characters
  - `value` (required): its value; a number, 0 or more

`highlight` names an item, by its id or label.

```json
{"kind": "dotplot", "data": {"unit": "<unit>", "items": [{"label": "<label 1>", "value": 95.21, "id": "<id 1>"}, {"label": "<label 2>", "value": 70.7}, {"label": "<label 3>", "value": 77.8}, {"label": "<label 4>", "value": 56.3, "id": "<id 2>"}, {"label": "<label 5>", "value": 68.97}, {"label": "<label 6>", "value": 44.28}, {"label": "<label 7>", "value": 84.7}], "keep_order": true}}
```

### `bars`: Segmented bars, for a total and its make-up

- `unit` (required): the unit of the values; text, at most 40 characters
- `categories`: the parts each bar is split into, in order, when the bars have `segments`; a list of 2 to 4, each text, at most 20 characters
- `items` (required): one bar per item; a list of 1 to 30, each an object
  - `id`: a short name a highlight or `change` can use; text, at most 40 characters
  - `label` (required): the item; text, at most 40 characters
  - `value`: the bar's total when it is not split; `null` for a value still pending, drawn dashed; a number, 0 or more
  - `segments`: the value of each part, in the order of `categories`, instead of `value`; a list of at most 4, each a number, 0 or more
  - `note`: a note under the bar; text, at most 12 words and 160 characters
- `change`: a bracket between two bars that shows the change from one total to the other; an object
  - `from` (required): the `id` or `label` of the first bar; text, at most 40 characters
  - `to` (required): the `id` or `label` of the second bar; text, at most 40 characters

`highlight` names a bar, by its id or label; a change is drawn in terracotta when both its bars are named.

```json
{"kind": "bars", "data": {"unit": "<unit>", "items": [{"label": "<label 1>", "value": 1.71, "note": "<note 1>"}, {"label": "<label 2>", "id": "<id 1>", "value": 1.27}, {"label": "<label 3>", "value": 10.0, "note": "<note 2>"}, {"label": "<label 4>", "id": "<id 2>", "value": null}, {"label": "<label 5>", "value": 3.28}, {"label": "<label 6>", "value": 6.0, "note": "<note 3>"}, {"label": "<label 7>", "value": 1.76}], "change": {"from": "<label 7>", "to": "<label 1>"}}}
```

### `slope`: Slope chart, for change between two states

- `metric` (required): what is measured; text, at most 40 characters
- `unit` (required): its unit; text, at most 20 characters
- `from` (required): the first state, such as a year; text, at most 24 characters
- `to` (required): the second state; text, at most 24 characters
- `items` (required): one line per item; a list of 1 to 30, each an object
  - `id`: a short name a highlight can use; text, at most 40 characters
  - `label` (required): the item; text, at most 40 characters
  - `before` (required): its value in the first state; a number
  - `after` (required): its value in the second state; a number

`highlight` names an item, by its id or label.

```json
{"kind": "slope", "data": {"metric": "<metric>", "unit": "<unit>", "from": "<from>", "to": "<to>", "items": [{"label": "<label 1>", "before": 1.0, "after": 0.8}, {"label": "<label 2>", "before": 0.8, "after": 0.8}, {"label": "<label 3>", "before": 0.6, "after": -0.17}, {"label": "<label 4>", "before": 0.2, "after": -0.1, "id": "<id 1>"}, {"label": "<label 5>", "before": 0.6, "after": 0.5, "id": "<id 2>"}, {"label": "<label 6>", "before": 0.0, "after": -1.0}]}}
```

### `line`: Line with notes, for a trend

- `unit` (required): the unit of the values; text, at most 40 characters
- `x_name` (required): what the steps of the horizontal axis are, such as months; text, at most 40 characters
- `x` (required): the steps, in order, evenly spaced; a list of 2 to 40, each text, at most 24 characters
- `series` (required): one line per series; a list of 1 to 4, each an object
  - `id`: a short name a highlight or a note can use; text, at most 40 characters
  - `label` (required): the series, named at its end; text, at most 40 characters
  - `values` (required): one value per step of `x`; a list of 2 to 40, each a number
- `notes`: notes at chosen points; a list of at most 6, each an object
  - `line` (required): the `id` or `label` of the series; text, at most 40 characters
  - `at` (required): the step, one of the values of `x`; text
  - `text` (required): the note; text, at most 160 characters

`highlight` names a series, by its id or label.

```json
{"kind": "line", "data": {"unit": "<unit>", "x_name": "<x_name>", "x": ["1", "2"], "series": [{"label": "<label 1>", "values": [0.0, 1.0], "id": "<id>"}, {"label": "<label 2>", "values": [0.3, 0.4]}, {"label": "<label 3>", "values": [0.1, 0.0]}, {"label": "<label 4>", "values": [0.6, 1.0]}], "notes": [{"line": "<label 3>", "at": "1", "text": "<text 1>"}, {"line": "<label 2>", "at": "1", "text": "<text 2>"}]}}
```

### `scatter`: Scatterplot, for two measures across items

- `x` (required): the horizontal measure; an object
  - `label` (required): what it measures; text, at most 30 characters
  - `unit` (required): its unit; text, at most 20 characters
  - `min`: where the axis starts, when not at the lowest value; a number
  - `max`: where the axis ends, when not at the highest value; a number
- `y` (required): the vertical measure; an object
  - `label` (required): what it measures; text, at most 30 characters
  - `unit` (required): its unit; text, at most 20 characters
  - `min`: where the axis starts, when not at the lowest value; a number
  - `max`: where the axis ends, when not at the highest value; a number
- `points` (required): one point per item; a list of 1 to 30, each an object
  - `id`: a short name a highlight can use; text, at most 30 characters
  - `label` (required): the item; text, at most 30 characters
  - `x` (required): its horizontal value; a number
  - `y` (required): its vertical value; a number

`highlight` names a point, by its id or label.

```json
{"kind": "scatter", "data": {"x": {"label": "<label 1>", "unit": "<unit 1>"}, "y": {"label": "<label 2>", "unit": "<unit 2>"}, "points": [{"label": "<label 3>", "x": 0.003, "y": -0.002}, {"label": "<label 4>", "x": 0.001, "y": 0.0}, {"label": "<label 5>", "x": 0.002, "y": 0.001}, {"label": "<label 6>", "x": 0.008, "y": -0.001}, {"label": "<label 7>", "x": 0.002, "y": 0.001}]}}
```

### `units`: Icon array, for a count out of a total

- `unit` (required): what one mark counts, such as runs; text, at most 20 characters
- `total` (required): the number of marks: the whole; a whole number from 1 to 100
- `count` (required): how many of them are counted; a whole number from 0 to 100
- `label` (required): what the counted ones are; text, at most 30 characters
- `rest_label` (required): what the others are; text, at most 30 characters
- `mark`: the mark of the counted ones: `yes` (✓) or `no` (✕, the default); the others get the other mark; one of `yes` or `no`

`highlight` names the counted part, by `label`, or the rest, by `rest_label`.

```json
{"kind": "units", "data": {"unit": "<unit>", "total": 7, "count": 3, "label": "<label>", "rest_label": "<rest_label>", "mark": "no"}}
```

### `distribution`: Strip and box, for the spread of values

- `unit` (required): the unit of the values; text, at most 20 characters
- `groups` (required): one strip and box per group, on one scale; a list of 1 to 6, each an object
  - `label` (required): the group; text, at most 30 characters
  - `values` (required): every value observed in the group; a list of 1 to 60, each a number

`highlight` names a group, by its label.

```json
{"kind": "distribution", "data": {"unit": "<unit>", "groups": [{"label": "<label 1>", "values": [0.98, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]}, {"label": "<label 2>", "values": [1.41, 1.85]}, {"label": "<label 3>", "values": [1.0, 4.8, 3.0, 3.37, 3.82, 2.0, 1.0, 4.8, 5.46, 1.96, 2.0, 3.75, 1.1]}, {"label": "<label 4>", "values": [3.0]}]}}
```

### `quantile`: Quantile dots, for an uncertain outcome

- `unit` (required): the unit of the outcome; text, at most 20 characters
- `values` (required): the outcomes, each one equal share of the chances; a list of 2 to 30, each a number
- `threshold` (required): the line the reader judges the outcomes against; an object
  - `value` (required): where it lies; a number
  - `label`: what it is, such as a target; text, at most 30 characters

`highlight` names the threshold, as `threshold`, by its label, or by its value as drawn, such as 1 or 0.25.

```json
{"kind": "quantile", "data": {"unit": "<unit>", "values": [1.0, 0.9], "threshold": {"value": 1.0, "label": "<label>"}}}
```

### `multiples`: Small multiples, for several series

- `metric` (required): what is measured, named once above the panels; text, at most 40 characters
- `unit` (required): its unit; text, at most 20 characters
- `x` (required): the steps, in order, the same in every panel; a list of 2 to 40, each text, at most 24 characters
- `series` (required): one panel per series, on the same scales; a list of 1 to 12, each an object
  - `id`: a short name a highlight can use; text, at most 40 characters
  - `label` (required): the series; text, at most 40 characters
  - `values` (required): one value per step of `x`; a list of 2 to 40, each a number

`highlight` names a series, by its id or label.

```json
{"kind": "multiples", "data": {"metric": "<metric>", "unit": "<unit>", "x": ["<x 1>", "<x 2>", "<x 3>", "<x 4>", "<x 5>", "<x 6>", "<x 7>", "<x 8>", "<x 9>", "<x 10>", "<x 11>", "<x 12>", "<x 13>", "<x 14>", "<x 15>", "<x 16>", "<x 17>", "<x 18>"], "series": [{"label": "<label>", "values": [4.0, 5.0, 6.0, 4.0, 3.0, 3.0, 2.0, 2.0, 2.0, 4.0, 2.0, 1.0, 1.0, 3.0, 4.0, 6.0, 7.0, 7.0], "id": "<id>"}]}}
```

### `concept`: Concept map, for how ideas relate

- `concepts` (required): the ideas; a list of 2 to 16, each an object
  - `id` (required): the name links give it; text, at most 40 characters
  - `label` (required): the idea; text, at most 40 characters
  - `note`: a few words under it; text, at most 6 words and 80 characters
- `links` (required): the relations; each reads as `<from> <label> <to>`; a list of 1 to 24, each an object
  - `from` (required): the `id` of a concept; text, at most 40 characters
  - `to` (required): the `id` of a concept; text, at most 40 characters
  - `label` (required): the relation, such as causes; text, at most 40 characters
- `direction`: the way the map runs, `down` (the default) or `right`; one of `down` or `right`

`highlight` names a node, by its id or label.

```json
{"kind": "concept", "data": {"concepts": [{"id": "<id 1>", "label": "<label 1>"}, {"id": "<id 2>", "label": "<label 2>"}, {"id": "<id 3>", "label": "<label 3>"}, {"id": "<id 4>", "label": "<label 4>", "note": "<note 1>"}, {"id": "<id 5>", "label": "<label 5>", "note": "<note 2>"}], "links": [{"from": "<id 1>", "to": "<id 2>", "label": "<label 6>"}], "direction": "right"}}
```

### `route`: Node-link diagram, for a route

- `nodes` (required): the nodes; a list of 2 to 16, each an object
  - `id` (required): the name links and the path give it; text, at most 40 characters
  - `label` (required): the node; text, at most 40 characters
  - `note`: a few words under it; text, at most 6 words and 80 characters
- `links` (required): the links between nodes; a list of 1 to 24, each an object
  - `from` (required): the `id` of a node; text, at most 40 characters
  - `to` (required): the `id` of a node; text, at most 40 characters
  - `label`: what the link is; text, at most 40 characters
- `path` (required): the route the reader traces, drawn in terracotta; an object
  - `label`: what the route is; text, at most 40 characters
  - `nodes` (required): the `id` of each node on the route, in order, each linked to the next; a list of 2 to 16, each text, at most 40 characters
- `direction`: the way the drawing runs, `right` (the default) or `down`; one of `down` or `right`

`highlight` names a node, by its id or label; the path is always drawn in terracotta.

```json
{"kind": "route", "data": {"nodes": [{"id": "<id 1>", "label": "<label 1>"}, {"id": "<id 2>", "label": "<label 2>"}, {"id": "<id 3>", "label": "<label 3>", "note": "<note>"}, {"id": "<id 4>", "label": "<label 4>"}], "links": [{"from": "<id 2>", "to": "<id 1>"}], "path": {"nodes": ["<id 2>", "<id 1>"]}, "direction": "right"}}
```

### `adjacency`: Adjacency matrix, for many connections

- `verb` (required): what a filled cell means, as the row's entity <verb> the column's, such as uses; text, at most 30 characters
- `entities` (required): the entities, the same in the rows and the columns; a list of 1 to 30, each text, at most 40 characters
- `links` (required): one filled cell per link; a list of at most 900, each an object
  - `from` (required): the row's entity, one of `entities`; text, at most 40 characters
  - `to` (required): the column's entity, one of `entities`; text, at most 40 characters

`highlight` names an entity, by its name: its row and its column.

```json
{"kind": "adjacency", "data": {"verb": "<verb>", "entities": ["<entity 1>", "<entity 2>", "<entity 3>", "<entity 4>", "<entity 5>", "<entity 6>", "<entity 7>", "<entity 8>", "<entity 9>", "<entity 10>"], "links": [{"from": "<entity 9>", "to": "<entity 2>"}]}}
```

### `tree`: Tree, for a whole and its parts

- `root` (required): the whole; text, at most 40 characters
- `unit`: what the counts count; text, at most 20 characters
- `branches` (required): its parts; a list of 1 to 30, each an object
  - `label` (required): the part; text, at most 40 characters
  - `leaves` (required): what it holds, listed under it; a list of at most 30, each text, at most 40 characters
  - `more`: how many more it holds than the leaves listed; a whole number from 0 to 99999

`highlight` names the root, a branch or a leaf, by its label.

```json
{"kind": "tree", "data": {"root": "<root>", "branches": [{"label": "<label 1>", "leaves": ["<leaf 1>", "<leaf 2>", "<leaf 3>"], "more": 1}, {"label": "<label 2>", "leaves": ["<leaf 4>", "<leaf 5>", "<leaf 6>", "<leaf 7>"], "more": 1}, {"label": "<label 3>", "leaves": ["<leaf 8>", "<leaf 9>", "<leaf 10>", "<leaf 11>"], "more": 8}, {"label": "<label 4>", "leaves": ["<leaf 12>", "<leaf 13>", "<leaf 14>"]}], "unit": "<unit>"}}
```

### `sets`: Linear sets, for items in several categories

- `sets` (required): the categories; a list of 1 to 6, each text, at most 40 characters
- `items` (required): the items; a list of 1 to 30, each an object
  - `label` (required): the item; text, at most 40 characters
  - `in` (required): each category it is in, one of `sets`; empty when it is in none; a list of at most 6, each text, at most 40 characters

`highlight` names an item, by its label.

```json
{"kind": "sets", "data": {"sets": ["<set 1>", "<set 2>"], "items": [{"label": "<label 1>", "in": ["<set 2>"]}, {"label": "<label 2>", "in": []}, {"label": "<label 3>", "in": ["<set 1>", "<set 2>"]}, {"label": "<label 4>", "in": []}, {"label": "<label 5>", "in": ["<set 1>", "<set 2>"]}, {"label": "<label 6>", "in": ["<set 2>"]}, {"label": "<label 7>", "in": ["<set 1>"]}, {"label": "<label 8>", "in": ["<set 1>"]}, {"label": "<label 9>", "in": ["<set 1>"]}]}}
```

### `structure`: Structure map, for a long document

- `sections` (required): the sections of the document, in reading order; a list of 1 to 30, each an object
  - `label` (required): the section heading; text, at most 40 characters
  - `share` (required): its share of the text, in percent; a number from 0 to 100
- `relations`: how sections relate, drawn to the side; a list of at most 30, each an object
  - `from` (required): the `label` of a section; text, at most 40 characters
  - `to` (required): the `label` of a section; text, at most 40 characters
  - `label` (required): the relation, such as gives the evidence for; text, at most 30 characters

`highlight` names a section, by its label.

```json
{"kind": "structure", "data": {"sections": [{"label": "<label 1>", "share": 39.2}, {"label": "<label 2>", "share": 2.9}, {"label": "<label 3>", "share": 7.0}, {"label": "<label 4>", "share": 2.9}, {"label": "<label 5>", "share": 38.5}, {"label": "<label 6>", "share": 2.4}, {"label": "<label 7>", "share": 4.8}, {"label": "<label 8>", "share": 2.3}], "relations": [{"from": "<label 3>", "to": "<label 1>", "label": "<label 9>"}]}}
```

### `flow`: Flow with a loop, for a repeated process

- `steps` (required): the steps, in order; a list of 1 to 12, each an object
  - `id` (required): the name the loop and the stop give it; text, at most 40 characters
  - `label` (required): the step; text, at most 40 characters
  - `note`: a few words under it; text, at most 6 words and 80 characters
- `loop`: a return to an earlier step; an object
  - `from` (required): the `id` of the step it leaves; text, at most 40 characters
  - `to` (required): the `id` of the earlier step it returns to; text, at most 40 characters
  - `label` (required): why the process repeats; text, at most 40 characters
- `stop`: where the process ends; an object
  - `from` (required): the `id` of the step it is reached from; text, at most 40 characters
  - `exit` (required): the condition that ends the process, written on the arrow to the stop; text, at most 40 characters
  - `label` (required): what the stop is; text, at most 40 characters
  - `note`: a few words under it; text, at most 6 words and 80 characters

`highlight` names a step, by its id or label, or the stop, as `stop` or by its label.

```json
{"kind": "flow", "data": {"steps": [{"id": "<id 1>", "label": "<label 1>"}, {"id": "<id 2>", "label": "<label 2>"}, {"id": "<id 3>", "label": "<label 3>"}, {"id": "<id 4>", "label": "<label 4>"}, {"id": "<id 5>", "label": "<label 5>", "note": "<note>"}], "loop": {"from": "<id 2>", "to": "<id 1>", "label": "<label 6>"}, "stop": {"from": "<id 3>", "exit": "<exit>", "label": "<label 7>"}}}
```

### `lanes`: Swimlanes, for who does each step

- `actors` (required): who acts, one lane each; a list of 2 to 6, each an object
  - `id` (required): the name the steps give it; text, at most 40 characters
  - `label` (required): the actor; text, at most 40 characters
- `steps` (required): the steps, in order; each leads to the next; a list of 1 to 16, each an object
  - `id` (required): a short name a highlight can use; text, at most 40 characters
  - `label` (required): the step; text, at most 40 characters
  - `note`: a few words under it; text, at most 6 words and 80 characters
  - `actor` (required): the `id` of the actor who does it; text, at most 40 characters
- `direction`: the way the steps run, `right` (the default, lanes as rows) or `down` (lanes as columns); one of `down` or `right`

`highlight` names a step, by its id or label, or an actor, by its id or label, which names all of its steps.

```json
{"kind": "lanes", "data": {"actors": [{"id": "<id 1>", "label": "<label 1>"}, {"id": "<id 2>", "label": "<label 2>"}, {"id": "<id 3>", "label": "<label 3>"}], "steps": [{"id": "<id 4>", "label": "<label 4>", "actor": "<id 2>"}, {"id": "<id 5>", "label": "<label 5>", "actor": "<id 1>", "note": "<note>"}, {"id": "<id 6>", "label": "<label 6>", "actor": "<id 1>"}, {"id": "<id 7>", "label": "<label 7>", "actor": "<id 3>"}], "direction": "down"}}
```

### `timeline`: Timeline, for events in time

- `events` (required): the events; a list of 1 to 30, each an object
  - `date` (required): when it happened, as YYYY-MM-DD; text
  - `label` (required): the event; text, at most 40 characters
- `interval`: a span marked above the axis with its length; an object
  - `from` (required): where it starts, as YYYY-MM-DD; text
  - `to` (required): where it ends, as YYYY-MM-DD; text

`highlight` names an event, by its label, or the interval, as `interval` or by its length.

```json
{"kind": "timeline", "data": {"events": [{"date": "2027-02-06", "label": "<label 1>"}, {"date": "2026-07-18", "label": "<label 2>"}, {"date": "2026-06-20", "label": "<label 3>"}, {"date": "2027-01-12", "label": "<label 4>"}, {"date": "2027-01-30", "label": "<label 5>"}, {"date": "2026-08-22", "label": "<label 6>"}, {"date": "2026-08-09", "label": "<label 7>"}, {"date": "2026-11-22", "label": "<label 8>"}], "interval": {"from": "2027-02-15", "to": "2027-05-02"}}}
```
