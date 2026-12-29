# Design language: better-ai

better-ai's pages share one look: the live pages the skills serve (boards) and the better-ai website. It is the n14n "Journal" language, applied to two kinds of page:

- **Board**: a live page a skill serves while an agent works, such as research-better's board, code-better's dashboard, design-better's canvas, show-better's canvas, architect-better's design page and discover-better's board. One window, no page scroll, the conversation with the agent in a fixed right column.
- **Article page**: a page to read, such as a page of the website or a document a skill writes. Scrolls, with a column of prose.

[DESIGN.html](DESIGN.html) shows the colours, type and components rendered from the shared stylesheet.

## Where it lives

| What | File | Rule |
|---|---|---|
| Tokens and shared components | `src/better_ai/page/page.css` | The one copy. Every board's page loads it, and no board restyles what it defines. |
| The conversation column | `src/better_ai/page/page.js`, `shell.html` | The one copy, as page.css. |
| What only one board shows | `src/better_ai/*/` (`board.css`, `dashboard.css`, `canvas.css`, `show.css`, `page.css` in architect and discover) | Uses only the tokens and components below. |
| This document | `DESIGN.md`, `DESIGN.html` | The names here are the names in page.css. DESIGN.html holds copies of page.css and page.js, so it works as a single file: after changing either, paste it again into DESIGN.html (the test says which). |

`tests/test_design.py` fails when a page uses a colour that is not in the colour table below, a raw px value for a space or a type size, a `font` shorthand that is not a `--font-*` token, or when this document and page.css disagree.

## What it must express

- Qualities: calm and readable; a journal, not a dashboard product. The agent's work and what waits for the user are found at a glance.
- Audience: the user of a skill, on a desktop browser with a pointer and a keyboard, while the agent works. Boards must still work at 800px wide. Website readers decide whether to use better-ai, on any device.
- Family: part of n14n.dev in colours, typefaces, the sayagata bands and the square, thin-lined forms. The website does not have to use n14n.dev's site header.

## Colour

Light only. Every colour a page uses is one of these roles. Write it as `var(--name)` in CSS; an SVG attribute or a canvas that is exported on its own may write the value. The values are n14n's, and the hue each one is in n14n comes first in its Role. A brand theme gives every role a value of its own (see Themes below); the untinted surround, frame and shadow tokens are not themed.

| Name | Value | Role | Allowed on |
|---|---|---|---|
| `--background` | `#FFFCF7` | cream: page background | — |
| `--surface` | `#F2EDE5` | linen: the agent's messages, code, a quiet panel | — |
| `--field` | `#FFFFFF` | white: inside fields; the user's own messages | — |
| `--primary` | `#5C4033` | umber: the header bar, primary buttons, the band, "waiting for you" | as text: background 9.2:1, surface 8.1:1, field 9.4:1 |
| `--on-primary` | `#FFFCF7` | cream: text and outlines on primary and the other dark fills (done, error, ink) | on primary 9.2:1, ink 12.8:1, done 4.6:1, error 6.8:1 |
| `--ink` | `#33302B` | body text, borders that separate the conversation | background 12.8:1, surface 11.3:1, field 13.1:1 |
| `--heading` | `#1C1A17` | headings, names | background 17.0:1, surface 14.9:1; also on highlight 5.8:1 and border 8.7:1 |
| `--muted` | `#78736B` | times, metadata, hints | background 4.6:1 and field 4.7:1 only. Not on surface (4.0:1) |
| `--highlight` | `#E8725C` | terracotta: edges and bands: the title band, the "working" bar, the selected tab, a selected outline | never as text (2.9:1 on background). As a fill, heading text only |
| `--highlight-text` | `#AA5141` | terracotta-dark: the highlight as text: a link hover, "1 comment" | background 5.2:1, surface 4.5:1 |
| `--done` | `#66795A` | moss-dark: done, accepted, a feature, a verifier | as text on background 4.6:1 only; on-primary text on it 4.6:1 |
| `--done-fill` | `#6B7F5E` | moss: fill only: a done mark on a map or a component | not as text |
| `--border` | `#C4B69C` | sand: thin borders of boxes, "seen" bars, a quiet fill | not as text (2.0:1). As a fill, heading text only |
| `--rule` | `#DDD6CA` | line: hairlines between rows and around panels | not as text |
| `--error` | `#9A3B2A` | failure, blocked, the page's server not answering | background 6.8:1, surface 5.9:1; on-primary text on it 6.8:1 |
| `--surround` | `#F5F5F5` | behind the versions on design-better's canvas and behind show-better's canvas | ink 12.1:1 |
| `--surround-dark` | `#1E1E1E` | the canvas's dark surround | on-primary text only |
| `--frame` | `#BDBDBD` | the outline of a version on the light surround | not as text |
| `--frame-dark` | `#5A5A5A` | the outline of a version on the dark surround | not as text |
| `--shadow` | `0 8px 24px rgba(28,26,23,.25)` | pop-ups and the toast, the only shadow | — |

- Meaning: four colours carry a state, each with a word or a shape: done ("Done", ✓), highlight for working (a pulsing bar, "Working"), primary for waiting for the user ("Waiting for you"), error for blocked or reopened ("Blocked", ⊘). The progress bars in page.js always show the word.
- show-better's drawings also use four series colours, which are not CSS variables: `series-1` umber `#5C4033`, `series-2` moss-dark `#66795A`, `series-3` sand `#C4B69C` and `series-4` linen `#F2EDE5`, in that order; text on them is on-primary, on-primary, heading and ink.

### Themes

A brand theme replaces every colour role and, optionally, the two typefaces. It is a JSON file: a project's `.better/theme.json` wins over the user's own: `~/.better/theme.json`, else `~/.config/better-ai/theme.json` (`$XDG_CONFIG_HOME/better-ai/theme.json`). `src/better_ai/page/theme.py` reads it; `better.pyz theme` shows which file applies and the pairs of colours above that fall under 4.5:1.

```json
{"colours": {"background": "#FFFFFF", "surface": "#F1F4F9", "field": "#FFFFFF", "primary": "#12306B",
             "on-primary": "#FFFFFF", "ink": "#1F2430", "heading": "#0B0F19", "muted": "#535B6B",
             "highlight": "#F2A900", "highlight-text": "#7A4F00", "done": "#1E6B3A", "done-fill": "#2E8B57",
             "border": "#A9B4C8", "rule": "#D5DBE6", "error": "#A1162B", "series-1": "#1D4E9E",
             "series-2": "#2F6B4F", "series-3": "#9DB3D9", "series-4": "#E3E8F2"},
 "fonts": {"sans": {"family": "Acme Sans", "regular": "fonts/AcmeSans-Regular.ttf",
                    "bold": "fonts/AcmeSans-Bold.ttf", "url": "https://fonts.example.com/acme-sans.css"}}}
```

- Every colour role is required, as `#RRGGBB`. A theme that is not valid is refused: the page and the export are not drawn, and the message names the file and the field.
- A font gives its family, a regular and a bold file (TTF, OTF or WOFF; not WOFF2, a collection or a variable font), relative to the theme file, and optionally `url`, a style sheet that loads it. show-better measures its text with the files. The live page loads the files; an exported canvas only links `url`, so it never carries a font file. A role the theme leaves out keeps n14n's typeface.
- The live page adds `/theme.css` after page.css: it sets every role, the fonts, and `--saya:none`, so the band is plain primary. Contrast is reported, never corrected: the theme's own colours are drawn as given.

## Type

Two typefaces, loaded from Google Fonts: **Libre Baskerville** (`--serif`) for titles and prose to read, **Space Grotesk** (`--sans`) for the interface.

A type style is one token that sets weight, size, line height and typeface together. Write `font:var(--font-message)`. Override only what a box needs, such as `line-height:24px` to centre a pin's number. Labels add their spacing and case: `letter-spacing:.08em; text-transform:uppercase`.

| Token | Value | Use |
|---|---|---|
| `--font-label` | `700 var(--text-label)/1.3 var(--sans)` | buttons, tags, progress words, table heads, in uppercase |
| `--font-small` | `400 var(--text-small)/1.4 var(--sans)` | times, metadata, the legend |
| `--font-small-strong` | `700 var(--text-small)/1.3 var(--sans)` | section labels (uppercase), names in the conversation |
| `--font-message` | `400 var(--text-message)/1.45 var(--sans)` | the conversation, pop-ups, cards, tables |
| `--font-message-strong` | `700 var(--text-message)/1.4 var(--sans)` | tabs, a name or number that leads a row |
| `--font-body` | `400 var(--text-body)/1.55 var(--sans)` | the board's body text and fields |
| `--font-body-strong` | `700 var(--text-body)/1.3 var(--sans)` | a version's label, a strong line in a pop-up |
| `--font-subtitle` | `400 var(--text-body)/1.4 var(--serif)` | the sub-title under the board's title in the banner |
| `--font-heading` | `700 var(--text-heading)/1.3 var(--serif)` | a card, pop-up or section heading |
| `--font-title` | `700 var(--text-title)/1.2 var(--serif)` | the board's title |
| `--font-figure` | `700 var(--text-title)/1.1 var(--sans)` | a figure in the banner; its "/ total" in `--text-message` |
| `--font-code` | `400 .9em/1.4 ui-monospace, SFMono-Regular, Menlo, monospace` | code in messages |

The styles are built from these sizes:

| Token | Size |
|---|---|
| `--text-label` | 11px |
| `--text-small` | 12px |
| `--text-message` | 14px |
| `--text-body` | 15px |
| `--text-heading` | 17px |
| `--text-title` | 20px |

Drawings, such as show-better's components, the research map and architect-better's diagrams, keep their own type: they are documents and pictures that scale with their frame.

An article page, such as the website or a document a skill writes, uses these, as n14n.dev:

| Token | Value | Use |
|---|---|---|
| `--font-site` | `700 var(--text-site)/1.2 var(--sans)` | the site's name in the site header |
| `--font-article-title` | `700 var(--text-article-title)/1.15 var(--serif)` | the title of an article page |
| `--font-lead` | `400 var(--text-lead)/1.55 var(--serif)` | the paragraph under an article title |
| `--font-prose` | `400 var(--text-prose)/1.75 var(--serif)` | article text, at most 42rem wide (about 70 characters) |
| `--text-site` | 1.5rem | |
| `--text-article-title` | 2.75rem | 2rem under 700px, set in page.css |
| `--text-lead` | 1.25rem | |
| `--text-prose` | 17px | |

- Use a style from these tables. A new style or size is a change to this document.
- Uppercase only for labels of two or three words. Never for sentences.

## Spacing and layout

Boards use these tokens for every padding, margin and gap, named by what the space does. Write `padding:var(--space-item)`, and `calc(-1 * var(--space-item))` for a negative margin. 1px is a hairline, such as a tag's top padding, not a space.

| Token | Value | Use |
|---|---|---|
| `--space-tight` | 4px | inside small things: a badge, a tag; between a mark and its word, between lines of a list |
| `--space-control` | 8px | between controls: buttons, tags, the parts of a pop-up |
| `--space-item` | 12px | inside an item or a card, between cards, above the view |
| `--space-section` | 16px | between sections of a column, between tabs |
| `--space-edge` | 20px | the sides of the header, the view and the side column |
| `--space-group` | 24px | between groups of cards |
| `--space-wide` | 40px | between the header's title and its figures, the end of a scrolling view |

When no role fits, pick the token whose role is closest, and do not add a value.

Drawings keep their own spacing, as their type.

| Layout | Rule |
|---|---|
| Board | See Board layout below. |
| Article page | Band (10px), a header, the title with a highlight band under it, then the prose column, max 42rem. A figure or a side panel may sit beside the prose from 960px. |

## Board layout

A board fills the window and never scrolls as a page: each area scrolls inside itself, so the header and the message box stay in view. [DESIGN.html](DESIGN.html) draws each layout below.

### Areas

From top to bottom, then left to right. Every board has all of them, in this order.

| Area | Markup | Holds | Scrolls |
|---|---|---|---|
| Band | `div.band` | the sayagata band, 6px | no |
| Header | `header` | the title, and the figures or the controls (see Headers) | no |
| Offline notice | `p.offline` | only when the server stops answering | no |
| Work | `div.work` | a grid: the view, then the side column at `minmax(20rem, 24rem)` behind a 2px ink rule | no |
| View | `main` | what the agent is working on; one of the view patterns below | inside itself |
| Side column | `aside.notes` | the conversation, and what else the agent says (see Side column) | the thread only |
| Toast, pop-ups | `div.toast`, `.qpop`, `.pop` | over everything, outside `.work` | no |

Padding is `--space-edge` at the sides of the header, the view and the side column, and `--space-item` above the view's first row (tabs bring their own `--space-section`).

### Banner

Every board has the same banner, drawn by `page/banner.py`: the shell and show-better's rendered deck put it at the top.

| Part | Markup | Holds |
|---|---|---|
| Mark | `svg.logo` | the skill's mark: a 7 × 7 grid of square cells (Key Frets), every stroke and every gap one cell wide; the same mark is the tab icon, on-primary on primary |
| Skill name | `p.skill` | the skill's name, such as research-better, in small capitals |
| Title | `h1#title` | the skill's `heading` title: what this board is about |
| Sub-title | `p.subtitle#subtitle` | the skill's `heading` sub-title: one line that frames the title |
| Figures and buttons | `.stats#status` | `.stat` figures, then the buttons, at the right edge |

| Board | Title | Sub-title |
|---|---|---|
| architect | the design's title | its summary, else the request |
| code | the goal's first line | the rest of the goal, else what the change builds against |
| canvas | the canvas's title | the question to the user, else "Compare the versions side by side" |
| discover | the idea's first sentence | the rest of the idea, else the appetite |
| research | the board's title | its goal |
| show | the deck's title | its subtitle; an old deck's question, else its summary |

- A skill gives only its `heading(data)`: the title and the sub-title. The server adds them to the page's data as `heading`, and `pageHeading` in page.js writes them into the banner and the tab's title.
- Every part sits on one line, centred on the banner's height. The title and the sub-title cut off with an ellipsis, and each element's `title` attribute holds the whole text.
- Every board has a title and a sub-title, so every banner has the same height.
- Figures come first and buttons last. Keep to the controls used on every visit; put settings changed rarely in a menu, as the canvas's Display menu.

### View patterns

| Pattern | Layout of the view | Board |
|---|---|---|
| Tool row and canvas | `.tools`: the legend on the left, the view's buttons on the right; then one drawing that takes the rest of the height and pans and zooms inside its frame | research, show |
| Key and timeline tables | a legend and the time range on one row, then the Working, Pending and Merged tables, one row per task with its state and a timeline on a shared time axis; the view scrolls | code |
| Tabs and sections | `.tabs` fixed at the top of the view, then one section at a time; the view scrolls under the tabs | architect, discover |
| Versions side by side | a label row per version (its name, Full size, and thumbs up and down from three versions), then the versions in equal columns on the neutral surround, each scrolling inside its frame | canvas |

- A new board uses one of these patterns. A new pattern is a change to this document.
- Put what the user acts on most at the top of the view, and what they read for detail below it or in a pop-up.
- A drawing or a version sits on `--surround` or in a 1px `--rule` frame. Panels of text sit on background.

### Side column

From top to bottom:

The side column holds the conversation, and above it a list of the agents at work when they are not what the view shows.

1. Optional: the agents at work, with a section label, at most 30% of the height, scrolling on its own (research, architect, discover). Put them here when the view shows something else, such as the map. When the view shows the agents' work itself, as code-better's task rows do, leave the list out.
2. `.notes-top`: the label "Conversation", and the All / Open filter when the board has items the user accepts.
3. `p.empty` until the first message; it says what the user can click to comment, and that they can write below.
4. `ol.thread`: the items in time order. What waits for the user comes last, next to the message box.
5. `.composer`: a panel for a decision when one is open (`.decide`), the `.unwatched` notice, the label "Message to …" naming the agent, the box, then `.send`: Send first, then the quiet buttons (Approve… or Review again…, and Copy all), then the status line.

- What waits for the user comes last in the thread. A button figure in the banner may also count it and go to it.
- A page opened as a file, with no agent, hides the side column and the view takes the whole width (show-better).

### Narrow windows

- Under 900px, the work stops being a grid: the view comes first at 85% of the window height, the side column under it behind a 2px ink rule, and the page scrolls.
- The banner keeps one row: the title and the sub-title cut off, and its buttons show their icon only, named by their `aria-label`.
- Boards are made for a desktop window. Phones are not tested.

## Components

All of these are in page.css. A board that needs one uses it; it does not restyle it.

### Band

- Use for: the top edge of every page. Primary with the sayagata pattern (`.band`, `--saya`). On an article page, a highlight band with the pattern sits under the title.
- Name and role: decorative, no role.

### Figures

- Use for: the few figures in the banner that tell the user where the work stands.
- Markup: a `.stat` per figure in `.stats`: `<b>` the figure, then one word, such as "done", "closed" or "running". A total is `<span class="of"> / n</span>` inside `<b>`. No progress bars: the total says it.
- A figure that takes the user somewhere, such as to what waits for them, is a `<button class="stat">` and is underlined. A plain figure is a `<span>` and is not.
- States: default; hover and focus thicken the underline of a button figure.
- Correct: "2 / 6 accepted". Wrong: "2 / 6 sections accepted", a sentence where a word would do.

### Banner buttons

- Use for: the board's modes, views and actions in the banner, such as Comment, Switch and Export.
- Markup: `button.tool`, `button.morebtn` for a menu, or `.seg.cycle` for a setting with a few options, which shows the current option as one button and takes the next on a click. Each holds an 18px icon and a `<span>` with its word, and has an `aria-label`.
- Every banner button looks the same: on-primary outline, icon and word in small capitals, no fill. The word says which option is on.
- States: hover fills on-primary; an open menu's button stays filled while the menu is open.
- Under 900px a banner button shows its icon only.

### Section label

- Use for: naming a part of the board, such as Agents, Tasks, Conversation (`.section-h`, or any `h2` in `.notes`).
- Name and role: a real `h2`.

### Legend

- Use for: saying what each mark on the board means (`<ul class="legend">`, one `li` per mark with its word).
- Correct: a mark and "blocked". Wrong: a mark without a word.

### Tabs and segmented controls

- Tabs (`.tabs`, `role="tab"`): switch between sections of one page; the selected tab has a highlight underline; a count badge in primary, or the done colour when done. `.tabs--wrap` on the row lets a page with many tabs wrap them onto more lines instead of scrolling the row.
- Segmented control (`.seg`, `.seg--light` on background): one of a few options, the chosen one filled, `aria-pressed`.

### Buttons

| Class | Use |
|---|---|
| `.btn` | the main action of a place: Send, Answer |
| `.btn--quiet` | the other actions: Reply, Approve…, Copy all |
| `.btn--sm` | an action inside a conversation item |

- Labels are uppercase `--font-small-strong` (`--font-label` on a small button). Square corners. A button names its action.

### Chip

- Use for: a short state word on an item, in a table or a header, such as "Supported" or "Waiting for you" (`.chip`).
- Markup: `<span class="chip ok">Supported</span>`. The modifier carries the meaning, and the word always says it too:

| Class | Meaning | Look |
|---|---|---|
| `.ok` | done, confirmed | done border and word |
| `.error` | blocked, contradicted | error border and word; page.css puts ⊘ before the word |
| `.working` | being worked on | highlight border, highlight-text word, a pulsing bar |
| `.wait` | waiting for the user | primary border and word |
| `.plain` (or none) | anything else | border-coloured border, ink on surface |

- The word is in the label style, uppercase, one or two words. Do not recolour a chip or add a modifier for a new meaning: use the nearest one and change the word.
- Name and role: text only, no role. A chip that is a link is an `a.chip`.

### Table

- Use for: records with the same fields, one per row (`table.tbl`, on a `table` element only); its heads are in the label style and muted, its rows are separated by hairlines.
- Markup: `<table class="tbl"><thead><tr><th>…` with `th` heads and `td` cells.
- Name and role: a real `table` with `th` heads. A page-specific highlight, such as an outline on a row, belongs to that page's file.

### Decision panel

- Use for: a decision the user is asked to make on the page body, next to the figure or table it is about (`.decide`): a background box with a border-coloured border, a short paragraph, then the options.
- Markup: `<div class="decide"><p>…</p>` and its buttons.
- Name and role: a `div` in the page's flow; its buttons name their options. The conversation's own decisions use "Decision in the conversation".

### Section intro

- Use for: one line under a section's title that says what the section is for (`.intro`), in `--font-message`, up to 72 characters wide. One sentence, not a paragraph.
- Markup: `<p class="intro">…</p>`.
- Name and role: a plain paragraph.

### Inline record form

- Use for: adding, changing or removing one record in place (`.rec`): a background box with a border-coloured border, a label above each field, and one button under the last.
- Markup: `<form class="rec">` with a `label` and its `input`, `textarea` or `select` for each field, a `fieldset` with a `legend` for a group of radio buttons or checkboxes, and one `.btn`.
- Name and role: a `form` with a name (its heading, or `aria-label`); every field has its `label`.

### Agents at work

- Use for: the agents working now, one row each: who, what on, and how long (`.agentsec`, built by `pageAgents` in page.js). Put it at the top of the side column when a run can have many agents and the view shows something else (see Side column).
- Markup: `<section class="agentsec" aria-labelledby="agents-h"><h2 class="section-h" id="agents-h">Agents</h2><ul class="agents" id="agents"></ul></section>`, then `pageAgents(rows, {now, empty})` gives the `li` rows. A row is who, what, since (when its work began), and last (when the agent last wrote a record). Nothing else is read: the board says what each agent does, and the list reads no log.
- A row with since shows `.chip.working` with the age, "Checking, 12 min". From 30 minutes after its last record (the server's `quiet_after`, the same for every page) the row reads "No word from analyst-2 for 40 min" in the error colour. A second try reads "second try". A row that opens something is a `button`; an agent that checks what others wrote (`.verifier`) has a done-fill edge, the others a highlight one.
- The section scrolls on its own, at most 30% of the height.
- Name and role: a section named by its heading, a plain list; a row that is a button is named by its text.

### Conversation

- The right column of every board (`.notes`), built by page.js: one row per thread, then the message box.
- A row holds, left to right: the state chip, the agent's progress, "You:" or "Agent:" and the first sentence of the thread, a drawn equilateral triangle (▼ opens the thread, ▲ folds it; no outline), where the head of the row opens and folds the thread, the message count, and the buttons for the state. An open thread's messages run flat across the row, with no box inside the row.
- Thread states and their left edge: Your turn primary, Agent's turn border (Not seen, Seen) or highlight (Working), Done in done. The progress says the state in words.
- Progress is three bars with a green Done step: Not seen shows none, Seen one, Working two, Done all three in the done colour.
- Buttons by state: Answer is the one filled (primary) button on a row, with ✓ beside it; ✓, Reply and Reopen are outlined; a thread done by the agent offers ✓ (Confirm done) and Reopen; one you closed offers Reopen. Buttons differ by more than their text.
- ✓ closes a thread. The row stays in place as Closed with its own Undo for 6 seconds, then leaves Open and shows Done in All.
- A page's own kind, such as a decision, an approval or a worker's report, keeps its body inside the row, and its own Answer or Reply in the place of the row's; every thread you have not closed offers ✓ first, whatever its kind, and a done one Reopen last. A user's action that needs no reply, such as a verdict or a confirmation, and a worker's report start closed: they show in All with Reopen, never in Open.
- Do not rebuild any part of it. A page that needs the conversation embeds page.js.

### Pop-up

- Use for: details of a question or an agent (`.qpop`, 34rem wide), or a comment box (`.pop`, 22rem, with `.target`, a textarea and a `.row2` of buttons). Background under the n14n band (primary with the saya pattern, 6px), no outline, `--shadow`, square corners.
- A details pop-up has a header (`.hd`): what it is and its state as a phrase (`.kind`), the title, and the full question (`.full`) when there is one. A hairline separates it from the body (`.bd`): the answer or summary, then sections (`.sec`), each under a section label, the last one the conversation with its message box. Tags keep their own colours in the header, such as a task's mode.
- The comment box's `.target`, where the comment points, is its header, above a hairline.
- Name and role: `role="dialog"` with a name (its heading, or `aria-label`); Escape closes it; the close button is `.x`.

### Decision in the conversation

- An agent's decision or question is a `li.msg.decision`, with a primary edge and the agent's name and time in primary.
- An open question's row offers ✓ (Close), an outlined "Use the default" in words, and a filled Answer, on one row. ✓ always closes or confirms a thread, never answers it. Each control's accessible name includes the question. After Use the default the focus goes to the next open question, then to what waits next.
- A page whose defaults never apply on a timer sets `pageDecision({suggested: true})`: the default reads "Suggested default" and no deadline shows.

### Notices

| Class | Use |
|---|---|
| `.unwatched` | above the message box when no agent is watching, so the user knows a message waits |
| `.offline` | under the header when the page's server stops answering |
| `.toast` | a short confirmation at the bottom; the done colour for done, error for failure |

### Diagram boxes

- Nodes are background boxes with a 1px border-coloured border and square corners, ink text. A dashed border for a group or a boundary. Surface to shade related boxes. Highlight only as the outline of the selected box. No coloured fills, no rounded corners, no heavy ink strokes.

### Article page parts

- Site header: the site's name in `--font-site`, with what the page is in muted. It does not have to be n14n.dev's header.
- Title: serif, with the highlight band under it; a lead paragraph under the band.
- Figure: a box with a border-coloured border, its caption under a rule.

## Rules

- Use only the colours, type sizes, spaces and components in this document, by their token, because one board that drifts makes the others look inconsistent. Correct: `color:var(--muted); padding:var(--space-control); font:var(--font-message)`. Wrong: `color:#777; padding:9px; font:400 14px/1.4 var(--sans)`.
- Make a shared part shared: if two boards need the same rule, it goes in page.css, because copies drift. Correct: `.legend` in page.css. Wrong: the same `.key` rules in two boards.
- Square corners everywhere, except the round comment pins and numbered markers, because n14n never rounds boxes.
- One shadow (`--shadow`), on things that float over the page only.
- A thing that looks clickable is clickable, and the reverse: underline only links and button figures.
- Pair every colour that means a state with a word or a mark.
- Text colour and background follow the "Allowed on" column above.

## Known conflicts

None. A conflict between a rule above and a page is listed here until the user decides it.

## Changes and exceptions

- 2026-11-20: first version, drawn from the five boards. Added the names `--moss`, `--terracotta-dark`, `--white`, `--shadow`, `--surround-dark`, `--frame` and `--frame-dark` for values the boards already used. Moved the stats header, meter, section label, legend, pop-up, question box, decision item and the "not watching" notice into page.css. The research board's waiting figure is now a button that goes to the waiting decision, as on code-better's dashboard. architect-better's comment box now has the shared pop-up border, shadow and textarea, and its "architect is away" notice the shared `.unwatched` style it lacked.
- 2026-11-20: small buttons, tags, progress words and the canvas and slide labels went from 10px to 11px (the user's decision): text that carries meaning is never under 11px.
- 2026-11-20: architect-better's view has 20px at the sides, as the other boards; the `--pad` token is gone. The agents at work stay in the side column on research-better's board (a run can have twenty) and in the view on code-better's dashboard (they are the work): the side column rule says when to use which.
- 2026-11-20: spacing and type sizes became tokens (`--space-*`, `--text-*`) in every board. Off-scale values moved to the nearest step: 3px to 4, 5 to 6, 7 to 8, 14 to 16, 18 to 20, 28 to 24, 48 to 40. Type sizes merged: 13px into 14 (`--text-message`), 16 and 18 into 17 (`--text-heading`), 22 into 20 (`--text-title`). On linen, muted text and the progress words use ink, and research-better's "contested" uses `--terracotta-dark`.
- 2026-11-20: spacing tokens named by role, in seven steps instead of eleven (the user's choice): 2px became 4, 6 became 8, 10 became 12, and 32 became 40.
- 2026-11-20: type styles became tokens (`--font-*`): each sets weight, size, line height and typeface, and replaces the full shorthand written in each rule. Line heights of the same style were made equal (1.4, 1.45 and 1.5 became the style's one value), and weight 600, which the page never loaded, became 700.
- 2026-11-21: pop-ups lost the 2px ink border for the n14n band (the user's decision): the outline read heavy against the Journal style. Details pop-ups now open with a header (what, title, full question) and labelled sections; the research board shows a question's claims open, not folded, and states its status as a phrase instead of a dot-joined line.
- 2026-11-28: one banner for every board (the user's decision), replacing the stats header and the question header: the skill's mark (Key Frets, 7 × 7 cells, also the tab icon) and name, a one-line title and sub-title from each skill's `heading`, figures then buttons, all centred. Every board has a sub-title; show-better's `subtitle` replaced its `question`. Figure labels are one word and the progress meters are gone. Banner buttons have one outlined look: the canvas's two-option buttons are no longer filled.
- 2026-12-01: colours named by role (`--background`, `--primary`, `--highlight`…) instead of by hue, with n14n's values unchanged, so that a brand theme (`.better/theme.json`) can give each role its own value. show-better's drawings use the same roles and four series colours.
- 2026-12-29: brought up to date with the boards: code-better's view is its task timeline, discover-better's board is listed, the canvas's button reads Approve…, a `.seg.cycle` can hold more than two options, and `.mini`, which no page used, is gone.
