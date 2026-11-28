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

The fields of each kind's `data`, and one example of the data, made by the code from random words. The limits are checked by `create`, `set` and `check`.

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

```json
{"kind": "matrix", "data": {"options": ["agent review configura 1"], "groups": [{"title": "run record time", "rows": [{"label": "internat 1", "cells": [{"mark": "unknown"}]}, {"label": "agent in 2", "cells": [{"mark": "unknown"}]}, {"label": "internationalisation age 3", "cells": [{"mark": "partly"}]}]}]}}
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

```json
{"kind": "quadrant", "data": {"x": {"label": "effort", "low": "cheap", "high": "costly"}, "y": {"label": "value", "low": "small", "high": "large"}, "items": [{"label": "Text export 1", "x": 0.49, "y": 0.52}]}}
```

### `figure`: Figure in a sentence, for one or two numbers

- `value` (required): text, at most 20 characters
- `label` (required): text, at most 80 characters
- `compare`: an object
  - `value` (required): text, at most 20 characters
  - `label` (required): text, at most 80 characters
- `difference`: text, at most 20 characters

```json
{"kind": "figure", "data": {"value": "670 minutes", "label": "run case", "compare": {"value": "69,903 runs", "label": "configuration judge cost dependency internationalisation judge reproducibility"}, "difference": "up 20%"}}
```

### `table`: Table, for exact values

- `columns` (required): a list of 1 to 8, each an object
  - `label` (required): text, at most 40 characters
  - `numeric`: `true` or `false`
- `rows` (required): a list of 1 to 30, each a list of 1 to 8, each text, at most 40 characters

```json
{"kind": "table", "data": {"columns": [{"label": "model ti 1"}, {"label": "unreadab 2", "numeric": true}], "rows": [["reproduc 1", "$8.17"], ["reproducibility flow 2", "862%"], ["dependency page model internationalisa 3", "8047%"]]}}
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

```json
{"kind": "scatter", "data": {"x": {"label": "Implementation effort", "unit": "USD per run"}, "y": {"label": "score", "unit": "count"}, "points": [{"label": "a longer name of it 1", "x": 0.854, "y": 119.183}]}}
```

### `units`: Icon array, for a count out of a total

- `unit` (required): text, at most 20 characters
- `total` (required): a whole number from 1 to 100
- `count` (required): a whole number from 0 to 100
- `label` (required): text, at most 30 characters
- `rest_label` (required): text, at most 30 characters
- `mark`: one of `yes` or `no`

```json
{"kind": "units", "data": {"unit": "runs", "total": 1, "count": 1, "label": "late", "rest_label": "fail", "mark": "no"}}
```

### `distribution`: Strip and box, for the spread of values

- `unit` (required): text, at most 20 characters
- `groups` (required): a list of 1 to 6, each an object
  - `label` (required): text, at most 30 characters
  - `values` (required): a list of 1 to 60, each a number

```json
{"kind": "distribution", "data": {"unit": "$ per run", "groups": [{"label": "v1", "values": [1.15, 1.0]}, {"label": "version 2", "values": [2.4, 2.44, 2.0, 2.0, 2.44]}, {"label": "ver 3", "values": [10.42]}]}}
```

### `quantile`: Quantile dots, for an uncertain outcome

- `unit` (required): text, at most 20 characters
- `values` (required): a list of 2 to 30, each a number
- `threshold` (required): an object
  - `value` (required): a number
  - `label`: text, at most 30 characters

```json
{"kind": "quantile", "data": {"unit": "minutes", "values": [95956.9, 58898.1, 44921.33, 56468.0, 67443.81, 96051.8, 90034.29, 70840.99, 82441.11, 65084.0], "threshold": {"value": 90879.4, "label": "Service level target"}}}
```

### `adjacency`: Adjacency matrix, for many connections

- `verb` (required): text, at most 30 characters
- `entities` (required): a list of 1 to 30, each text, at most 40 characters
- `links` (required): a list of at most 900, each an object
  - `from` (required): text, at most 40 characters
  - `to` (required): text, at most 40 characters

```json
{"kind": "adjacency", "data": {"verb": "uses", "entities": ["record c 1", "check re 2"], "links": [{"from": "record c 1", "to": "record c 1"}, {"from": "record c 1", "to": "check re 2"}]}}
```

### `sets`: Linear sets, for items in several categories

- `sets` (required): a list of 1 to 6, each text, at most 40 characters
- `items` (required): a list of 1 to 30, each an object
  - `label` (required): text, at most 40 characters
  - `in` (required): a list of at most 6, each text, at most 40 characters

```json
{"kind": "sets", "data": {"sets": ["budget configu 1", "judge pa 2", "budget dependency 3", "dependency unreadable 4", "configuration check model 5", "time cost reco 6"], "items": [{"label": "configuration check mode 1", "in": ["budget dependency 3", "configuration check model 5"]}]}}
```
