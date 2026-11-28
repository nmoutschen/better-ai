# Canvas spec

The spec is one record, type `canvas`. MAKE the unit with `create`, which takes the spec on stdin, and CHANGE it with `set`; the commands below are the ones you use on it.

```
python3 <skill dir>/scripts/better.pyz create .show/SLUG --by AGENT
python3 <skill dir>/scripts/better.pyz set .show/SLUG FIELD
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

`create` and `set` take the spec or the field on stdin, `reply` and `status --text` the words on stdin. `--read N` is the line of the last event you read: the `_i` of the last line `wait` or `serve` printed, or the number on the last line of `pending`.

`set .show/SLUG FIELD` takes the new value of one top-level field, such as `components` or `links`: `set` replaces the whole top-level field, so GIVE every component, not only the one you change. READ `spec.json` again before each `set`, because the user may have changed the canvas since you last read it, and RUN `check` after it.

A refusal names the field, the reason and what is allowed: `components[3].data.rows[2].cells[1].mark: unknown mark 'maybe'; use yes, partly, no or unknown`, `links[2].to: no component 'x'; components: a, b, c`. A component whose data passes every check but cannot be drawn without labels or lines colliding is refused with the collision it would make: GIVE fewer items, or shorter labels and notes.

`render` writes `.show/SLUG/page.html`: the canvas alone, with the user's moves, read-only, with no conversation; it opens without a server and is the same file as the page's Export. Text output takes `--width N` (default 72) and `--ascii` (ASCII characters only). `--format text --screen-reader` prints each component as sentences and value lists, without box lines, bars, rules or symbols.

## Top level

```json
{
  "type": "canvas",
  "title": "<the answer to the reader's question, as a sentence>",
  "question": "<the reader's question>",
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

`type` is always `"canvas"`. `create` stamps `at`, `by` and `format`: DO NOT type them. A field that is optional may be `null`, which means the same as leaving it out.

| Field | Required | Meaning |
|---|---|---|
| `title` | yes | The answer to the reader's question, as a sentence |
| `question` | no | The question the canvas answers, shown above the title |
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
| `source` | yes | What its values rest on: `"<text>"`, or `{"text", "section", "quote", "url"}`. `quote` is the passage, shown in place when the reader opens the source; `section` is the heading in `document`; `url` a link to the source |
| `highlight` | no | The items the point is about, by their label or id: the code draws them in terracotta, and nothing else |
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

- `options` (required): a list of 1 to 12, each text, at most 40 characters
- `uses`: a list of at most 6, each an object
  - `id` (required): text, at most 20 characters
  - `label` (required): text, at most 40 characters
- `groups` (required): a list of 1 to 60, each an object
  - `title` (required): text, at most 40 characters
  - `rows` (required): a list of 1 to 60, each an object
    - `label` (required): text, at most 40 characters
    - `tags`: a list of at most 6, each text, at most 20 characters
    - `cells` (required): a list of 1 to 12, each an object
      - `mark` (required): one of `yes`, `partly`, `no` or `unknown`
      - `note`: text, at most 8 words

`highlight` names an option, by its name, or a row, by its label.

```json
{"kind": "matrix", "data": {"options": ["<option 1>", "<option 2>", "<option 3>", "<option 4>", "<option 5>", "<option 6>"], "groups": [{"title": "<title>", "rows": [{"label": "<label 1>", "cells": [{"mark": "yes", "note": "<note 1>"}, {"mark": "unknown"}, {"mark": "no"}, {"mark": "no"}, {"mark": "partly"}, {"mark": "yes", "note": "<note 2>"}], "tags": ["<tag>"]}]}], "uses": [{"id": "<id>", "label": "<label 2>"}, {"id": "<tag>", "label": "<label 3>"}]}}
```

### `quadrant`: Quadrant, for options on two judged scales

- `x` (required): an object
  - `label` (required): text, at most 24 characters
  - `low` (required): text, at most 12 characters
  - `high` (required): text, at most 12 characters
- `y` (required): an object
  - `label` (required): text, at most 24 characters
  - `low` (required): text, at most 12 characters
  - `high` (required): text, at most 12 characters
- `items` (required): a list of 1 to 12, each an object
  - `id`: text, at most 30 characters
  - `label` (required): text, at most 30 characters
  - `x` (required): a number from 0 to 1
  - `y` (required): a number from 0 to 1
- `corners`: an object
  - `top_left`: text, at most 18 characters
  - `top_right`: text, at most 18 characters
  - `bottom_left`: text, at most 18 characters
  - `bottom_right`: text, at most 18 characters

`highlight` names an item, by its id or label.

```json
{"kind": "quadrant", "data": {"x": {"label": "<label 1>", "low": "<low 1>", "high": "<high 1>"}, "y": {"label": "<label 2>", "low": "<low 2>", "high": "<high 2>"}, "items": [{"label": "<label 3>", "x": 0.55, "y": 0.11}, {"label": "<label 4>", "x": 0.44, "y": 0.48}, {"label": "<label 5>", "x": 0.57, "y": 0.77}], "corners": {"top_left": "<top_left>", "bottom_right": "<bottom_right>"}}}
```

### `decision`: Decision tree, for which condition leads where

- `questions` (required): a list of 1 to 30, each an object
  - `label` (required): text, at most 40 characters
  - `yes` (required): text, at most 40 characters
- `otherwise` (required): text, at most 40 characters

`highlight` names a question or an outcome, by its label, or the `otherwise` outcome by its text.

```json
{"kind": "decision", "data": {"questions": [{"label": "<label 1>", "yes": "<yes 1>"}, {"label": "<label 2>", "yes": "<yes 2>"}, {"label": "<label 3>", "yes": "<yes 3>"}, {"label": "<label 4>", "yes": "<yes 4>"}, {"label": "<label 5>", "yes": "<yes 5>"}, {"label": "<label 6>", "yes": "<yes 6>"}], "otherwise": "<otherwise>"}}
```

### `figure`: Figure in a sentence, for one or two numbers

- `value` (required): text, at most 20 characters
- `label` (required): text, at most 80 characters
- `compare`: an object
  - `value` (required): text, at most 20 characters
  - `label` (required): text, at most 80 characters
- `difference`: text, at most 20 characters

`highlight` names a part of the figure: `value`, `compare` or `difference`.

```json
{"kind": "figure", "data": {"value": "80%", "label": "<label 1>", "compare": {"value": "92.8%", "label": "<label 2>"}, "difference": "<difference>"}}
```

### `table`: Table, for exact values

- `columns` (required): a list of 1 to 8, each an object
  - `label` (required): text, at most 40 characters
  - `numeric`: `true` or `false`
- `rows` (required): a list of 1 to 30, each a list of 1 to 8, each text, at most 40 characters

`highlight` names a row, by its first cell, or one cell, as `<first cell> / <column label>`.

```json
{"kind": "table", "data": {"columns": [{"label": "<label 1>"}, {"label": "<label 2>", "numeric": true}, {"label": "<label 3>"}], "rows": [["<cell 1>", "90896%", "<cell 2>"], ["<cell 3>", "$88.75", "<cell 4>"], ["<cell 5>", "16610", "<cell 6>"], ["<cell 7>", "990", "<cell 8>"], ["<cell 9>", "31.1", "<cell 10>"], ["<cell 11>", "0.0", "<cell 12>"], ["<cell 13>", "4.8", "<cell 14>"], ["<cell 15>", "$0.31", "<cell 16>"]]}}
```

### `dotplot`: Dot plot, for values compared across items

- `unit` (required): text, at most 40 characters
- `keep_order`: `true` or `false`
- `items` (required): a list of 1 to 30, each an object
  - `id`: text, at most 40 characters
  - `label` (required): text, at most 40 characters
  - `value` (required): a number, 0 or more

`highlight` names an item, by its id or label.

```json
{"kind": "dotplot", "data": {"unit": "<unit>", "items": [{"label": "<label 1>", "value": 95.21, "id": "<id 1>"}, {"label": "<label 2>", "value": 70.7}, {"label": "<label 3>", "value": 77.8}, {"label": "<label 4>", "value": 56.3, "id": "<id 2>"}, {"label": "<label 5>", "value": 68.97}, {"label": "<label 6>", "value": 44.28}, {"label": "<label 7>", "value": 84.7}], "keep_order": true}}
```

### `bars`: Segmented bars, for a total and its make-up

- `unit` (required): text, at most 40 characters
- `categories`: a list of 2 to 4, each text, at most 20 characters
- `items` (required): a list of 1 to 30, each an object
  - `id`: text, at most 40 characters
  - `label` (required): text, at most 40 characters
  - `value`: a number, 0 or more
  - `segments`: a list of at most 4, each a number, 0 or more
  - `note`: text, at most 12 words
- `change`: an object
  - `from` (required): text, at most 40 characters
  - `to` (required): text, at most 40 characters

`highlight` names a bar, by its id or label; a change is drawn in terracotta when both its bars are named.

```json
{"kind": "bars", "data": {"unit": "<unit>", "items": [{"label": "<label 1>", "value": 1.71, "note": "<note 1>"}, {"label": "<label 2>", "id": "<id 1>", "value": 1.27}, {"label": "<label 3>", "value": 10.0, "note": "<note 2>"}, {"label": "<label 4>", "id": "<id 2>", "value": null}, {"label": "<label 5>", "value": 3.28}, {"label": "<label 6>", "value": 6.0, "note": "<note 3>"}, {"label": "<label 7>", "value": 1.76}], "change": {"from": "<label 7>", "to": "<label 1>"}}}
```

### `slope`: Slope chart, for change between two states

- `metric` (required): text, at most 40 characters
- `unit` (required): text, at most 20 characters
- `from` (required): text, at most 24 characters
- `to` (required): text, at most 24 characters
- `items` (required): a list of 1 to 30, each an object
  - `id`: text, at most 40 characters
  - `label` (required): text, at most 40 characters
  - `before` (required): a number
  - `after` (required): a number

`highlight` names an item, by its id or label.

```json
{"kind": "slope", "data": {"metric": "<metric>", "unit": "<unit>", "from": "<from>", "to": "<to>", "items": [{"label": "<label 1>", "before": 1.0, "after": 0.8}, {"label": "<label 2>", "before": 0.8, "after": 0.8}, {"label": "<label 3>", "before": 0.6, "after": -0.17}, {"label": "<label 4>", "before": 0.2, "after": -0.1, "id": "<id 1>"}, {"label": "<label 5>", "before": 0.6, "after": 0.5, "id": "<id 2>"}, {"label": "<label 6>", "before": 0.0, "after": -1.0}]}}
```

### `line`: Line with notes, for a trend

- `unit` (required): text, at most 40 characters
- `x_name` (required): text, at most 40 characters
- `x` (required): a list of 2 to 40, each text, at most 24 characters
- `series` (required): a list of 1 to 4, each an object
  - `id`: text, at most 40 characters
  - `label` (required): text, at most 40 characters
  - `values` (required): a list of 2 to 40, each a number
- `notes`: a list of at most 6, each an object
  - `line` (required): text, at most 40 characters
  - `at` (required): text
  - `text` (required): text, at most 160 characters

`highlight` names a series, by its id or label.

```json
{"kind": "line", "data": {"unit": "<unit>", "x_name": "<x_name>", "x": ["1", "2"], "series": [{"label": "<label 1>", "values": [0.0, 1.0], "id": "<id>"}, {"label": "<label 2>", "values": [0.3, 0.4]}, {"label": "<label 3>", "values": [0.1, 0.0]}, {"label": "<label 4>", "values": [0.6, 1.0]}], "notes": [{"line": "<label 3>", "at": "1", "text": "<text 1>"}, {"line": "<label 2>", "at": "1", "text": "<text 2>"}]}}
```

### `scatter`: Scatterplot, for two measures across items

- `x` (required): an object
  - `label` (required): text, at most 30 characters
  - `unit` (required): text, at most 20 characters
  - `min`: a number
  - `max`: a number
- `y` (required): an object
  - `label` (required): text, at most 30 characters
  - `unit` (required): text, at most 20 characters
  - `min`: a number
  - `max`: a number
- `points` (required): a list of 1 to 30, each an object
  - `id`: text, at most 30 characters
  - `label` (required): text, at most 30 characters
  - `x` (required): a number
  - `y` (required): a number

`highlight` names a point, by its id or label.

```json
{"kind": "scatter", "data": {"x": {"label": "<label 1>", "unit": "<unit 1>"}, "y": {"label": "<label 2>", "unit": "<unit 2>"}, "points": [{"label": "<label 3>", "x": 0.003, "y": -0.002}, {"label": "<label 4>", "x": 0.001, "y": -0.0}, {"label": "<label 5>", "x": 0.002, "y": 0.001}, {"label": "<label 6>", "x": 0.008, "y": -0.001}, {"label": "<label 7>", "x": 0.002, "y": 0.001}]}}
```

### `units`: Icon array, for a count out of a total

- `unit` (required): text, at most 20 characters
- `total` (required): a whole number from 1 to 100
- `count` (required): a whole number from 0 to 100
- `label` (required): text, at most 30 characters
- `rest_label` (required): text, at most 30 characters
- `mark`: one of `yes` or `no`

`highlight` names the counted part, by `label`, or the rest, by `rest_label`.

```json
{"kind": "units", "data": {"unit": "<unit>", "total": 2, "count": 1, "label": "<label>", "rest_label": "<rest_label>", "mark": "no"}}
```

### `distribution`: Strip and box, for the spread of values

- `unit` (required): text, at most 20 characters
- `groups` (required): a list of 1 to 6, each an object
  - `label` (required): text, at most 30 characters
  - `values` (required): a list of 1 to 60, each a number

`highlight` names a group, by its label.

```json
{"kind": "distribution", "data": {"unit": "<unit>", "groups": [{"label": "<label 1>", "values": [88721.32]}, {"label": "<label 2>", "values": [5746.0, 8627.9, 5779.6, 5617.6, 12592.7]}, {"label": "<label 3>", "values": [34487.0]}, {"label": "<label 4>", "values": [15107.2, 20475.52]}]}}
```

### `quantile`: Quantile dots, for an uncertain outcome

- `unit` (required): text, at most 20 characters
- `values` (required): a list of 2 to 30, each a number
- `threshold` (required): an object
  - `value` (required): a number
  - `label`: text, at most 30 characters

`highlight` names the threshold, as `threshold`, by its label or by its value.

```json
{"kind": "quantile", "data": {"unit": "<unit>", "values": [1.0, 0.9], "threshold": {"value": 1.0, "label": "<label>"}}}
```

### `multiples`: Small multiples, for several series

- `metric` (required): text, at most 40 characters
- `unit` (required): text, at most 20 characters
- `x` (required): a list of 2 to 40, each text, at most 24 characters
- `series` (required): a list of 1 to 12, each an object
  - `id`: text, at most 40 characters
  - `label` (required): text, at most 40 characters
  - `values` (required): a list of 2 to 40, each a number

`highlight` names a series, by its id or label.

```json
{"kind": "multiples", "data": {"metric": "<metric>", "unit": "<unit>", "x": ["<x 1>", "<x 2>", "<x 3>", "<x 4>", "<x 5>", "<x 6>", "<x 7>", "<x 8>", "<x 9>", "<x 10>", "<x 11>", "<x 12>", "<x 13>", "<x 14>", "<x 15>", "<x 16>", "<x 17>", "<x 18>"], "series": [{"label": "<label>", "values": [4.0, 5.0, 6.0, 4.0, 3.0, 3.0, 2.0, 2.0, 2.0, 4.0, 2.0, 1.0, 1.0, 3.0, 4.0, 6.0, 7.0, 7.0], "id": "<id>"}]}}
```

### `concept`: Concept map, for how ideas relate

- `concepts` (required): a list of 2 to 16, each an object
  - `id` (required): text, at most 40 characters
  - `label` (required): text, at most 40 characters
  - `note`: text, at most 6 words
- `links` (required): a list of 1 to 24, each an object
  - `from` (required): text, at most 40 characters
  - `to` (required): text, at most 40 characters
  - `label` (required): text, at most 40 characters
- `direction`: one of `down` or `right`

`highlight` names a node, by its id or label.

```json
{"kind": "concept", "data": {"concepts": [{"id": "<id 1>", "label": "<label 1>"}, {"id": "<id 2>", "label": "<label 2>"}, {"id": "<id 3>", "label": "<label 3>"}, {"id": "<id 4>", "label": "<label 4>", "note": "<note 1>"}, {"id": "<id 5>", "label": "<label 5>", "note": "<note 2>"}], "links": [{"from": "<id 1>", "to": "<id 2>", "label": "<label 6>"}], "direction": "right"}}
```

### `route`: Node-link diagram, for a route

- `nodes` (required): a list of 2 to 16, each an object
  - `id` (required): text, at most 40 characters
  - `label` (required): text, at most 40 characters
  - `note`: text, at most 6 words
- `links` (required): a list of 1 to 24, each an object
  - `from` (required): text, at most 40 characters
  - `to` (required): text, at most 40 characters
  - `label`: text, at most 40 characters
- `path` (required): an object
  - `label`: text, at most 40 characters
  - `nodes` (required): a list of 2 to 16, each text, at most 40 characters
- `direction`: one of `down` or `right`

`highlight` names a node, by its id or label; the path is always drawn in terracotta.

```json
{"kind": "route", "data": {"nodes": [{"id": "<id 1>", "label": "<label 1>"}, {"id": "<id 2>", "label": "<label 2>"}, {"id": "<id 3>", "label": "<label 3>", "note": "<note>"}, {"id": "<id 4>", "label": "<label 4>"}], "links": [{"from": "<id 2>", "to": "<id 1>"}], "path": {"nodes": ["<id 2>", "<id 1>"]}, "direction": "right"}}
```

### `adjacency`: Adjacency matrix, for many connections

- `verb` (required): text, at most 30 characters
- `entities` (required): a list of 1 to 30, each text, at most 40 characters
- `links` (required): a list of at most 900, each an object
  - `from` (required): text, at most 40 characters
  - `to` (required): text, at most 40 characters

`highlight` names an entity, by its name: its row and its column.

```json
{"kind": "adjacency", "data": {"verb": "<verb>", "entities": ["<entity 1>", "<entity 2>", "<entity 3>", "<entity 4>", "<entity 5>", "<entity 6>", "<entity 7>", "<entity 8>", "<entity 9>", "<entity 10>"], "links": [{"from": "<entity 9>", "to": "<entity 2>"}]}}
```

### `tree`: Tree, for a whole and its parts

- `root` (required): text, at most 40 characters
- `unit`: text, at most 20 characters
- `branches` (required): a list of 1 to 30, each an object
  - `label` (required): text, at most 40 characters
  - `leaves` (required): a list of at most 30, each text, at most 40 characters
  - `more`: a whole number from 0 to 99999

`highlight` names the root, a branch or a leaf, by its label.

```json
{"kind": "tree", "data": {"root": "<root>", "branches": [{"label": "<label 1>", "leaves": []}, {"label": "<label 2>", "leaves": ["<leaf 1>", "<leaf 2>", "<leaf 3>", "<leaf 4>", "<leaf 5>", "<leaf 6>"], "more": 99999}, {"label": "<label 3>", "leaves": ["<leaf 7>", "<leaf 8>", "<leaf 9>", "<leaf 10>", "<leaf 11>", "<leaf 12>"]}, {"label": "<label 4>", "leaves": ["<leaf 13>", "<leaf 14>", "<leaf 15>", "<leaf 16>", "<leaf 17>", "<leaf 4>"], "more": 99999}], "unit": "<unit>"}}
```

### `sets`: Linear sets, for items in several categories

- `sets` (required): a list of 1 to 6, each text, at most 40 characters
- `items` (required): a list of 1 to 30, each an object
  - `label` (required): text, at most 40 characters
  - `in` (required): a list of at most 6, each text, at most 40 characters

`highlight` names an item, by its label.

```json
{"kind": "sets", "data": {"sets": ["<set 1>", "<set 2>"], "items": [{"label": "<label 1>", "in": ["<set 2>"]}, {"label": "<label 2>", "in": []}, {"label": "<label 3>", "in": ["<set 1>", "<set 2>"]}, {"label": "<label 4>", "in": []}, {"label": "<label 5>", "in": ["<set 1>", "<set 2>"]}, {"label": "<label 6>", "in": ["<set 2>"]}, {"label": "<label 7>", "in": ["<set 1>"]}, {"label": "<label 8>", "in": ["<set 1>"]}, {"label": "<label 9>", "in": ["<set 1>"]}]}}
```

### `structure`: Structure map, for a long document

- `sections` (required): a list of 1 to 30, each an object
  - `label` (required): text, at most 40 characters
  - `share` (required): a number from 0 to 100
- `relations`: a list of at most 30, each an object
  - `from` (required): text, at most 40 characters
  - `to` (required): text, at most 40 characters
  - `label` (required): text, at most 30 characters

`highlight` names a section, by its label.

```json
{"kind": "structure", "data": {"sections": [{"label": "<label 1>", "share": 39.2}, {"label": "<label 2>", "share": 2.9}, {"label": "<label 3>", "share": 7.0}, {"label": "<label 4>", "share": 2.9}, {"label": "<label 5>", "share": 38.5}, {"label": "<label 6>", "share": 2.4}, {"label": "<label 7>", "share": 4.8}, {"label": "<label 8>", "share": 2.3}], "relations": [{"from": "<label 3>", "to": "<label 1>", "label": "<label 9>"}]}}
```

### `flow`: Flow with a loop, for a repeated process

- `steps` (required): a list of 1 to 12, each an object
  - `id` (required): text, at most 40 characters
  - `label` (required): text, at most 40 characters
  - `note`: text, at most 6 words
- `loop`: an object
  - `from` (required): text, at most 40 characters
  - `to` (required): text, at most 40 characters
  - `label` (required): text, at most 40 characters
- `stop`: an object
  - `from` (required): text, at most 40 characters
  - `exit` (required): text, at most 40 characters
  - `label` (required): text, at most 40 characters
  - `note`: text, at most 6 words

`highlight` names a step, by its id or label, or the stop, as `stop` or by its label.

```json
{"kind": "flow", "data": {"steps": [{"id": "<id 1>", "label": "<label 1>"}, {"id": "<id 2>", "label": "<label 2>"}, {"id": "<id 3>", "label": "<label 3>"}, {"id": "<id 4>", "label": "<label 4>"}, {"id": "<id 5>", "label": "<label 5>", "note": "<note>"}], "loop": {"from": "<id 2>", "to": "<id 1>", "label": "<label 6>"}, "stop": {"from": "<id 3>", "exit": "<exit>", "label": "<label 7>"}}}
```

### `lanes`: Swimlanes, for who does each step

- `actors` (required): a list of 2 to 6, each an object
  - `id` (required): text, at most 40 characters
  - `label` (required): text, at most 40 characters
- `steps` (required): a list of 1 to 16, each an object
  - `id` (required): text, at most 40 characters
  - `label` (required): text, at most 40 characters
  - `note`: text, at most 6 words
  - `actor` (required): text, at most 40 characters
- `direction`: one of `down` or `right`

`highlight` names a step, by its id or label, or an actor, by its id or label, which names all of its steps.

```json
{"kind": "lanes", "data": {"actors": [{"id": "<id 1>", "label": "<label 1>"}, {"id": "<id 2>", "label": "<label 2>"}, {"id": "<id 3>", "label": "<label 3>"}], "steps": [{"id": "<id 4>", "label": "<label 4>", "actor": "<id 2>"}, {"id": "<id 5>", "label": "<label 5>", "actor": "<id 1>", "note": "<note>"}, {"id": "<id 6>", "label": "<label 6>", "actor": "<id 1>"}, {"id": "<id 7>", "label": "<label 7>", "actor": "<id 3>"}], "direction": "down"}}
```

### `timeline`: Timeline, for events in time

- `events` (required): a list of 1 to 30, each an object
  - `date` (required): text
  - `label` (required): text, at most 40 characters
- `interval`: an object
  - `from` (required): text
  - `to` (required): text

`highlight` names an event, by its label, or the interval, as `interval` or by its length.

```json
{"kind": "timeline", "data": {"events": [{"date": "2027-02-06", "label": "<label 1>"}, {"date": "2026-07-18", "label": "<label 2>"}, {"date": "2026-06-20", "label": "<label 3>"}, {"date": "2027-01-12", "label": "<label 4>"}, {"date": "2027-01-30", "label": "<label 5>"}, {"date": "2026-08-22", "label": "<label 6>"}, {"date": "2026-08-09", "label": "<label 7>"}, {"date": "2026-11-22", "label": "<label 8>"}], "interval": {"from": "2027-02-15", "to": "2027-05-02"}}}
```
