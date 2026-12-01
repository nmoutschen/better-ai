# `/show-better`

Shows content where a visual beats prose, such as a dense document, data, a choice between options, a status or an answer, as a canvas of components: comparison matrices, segmented bars, slope charts, concept maps, flows and more, each chosen by what you need to do with it. You see how the parts fit together at a glance, open any component to read it, and check any value against its source. On the live page you comment, move components and ask for new ones, and the agent answers and changes the canvas in place.

## When to use it

- Before reading a long, dense document, to see the question it answers, its answer and how its main ideas relate.
- To choose between options from a dense comparison, with "unknown" never shown as "no".
- To see whether a process converges, or where a status stands.
- After an agent wrote a long report or answer, to see its structure and values instead of reading them.

It does not turn every point into a visual. A point one sentence states well stays a sentence.

Use something else nearby:

- For the wording of a text, use [`/write-better`](write-better.md). `/write-better` sends content where a visual beats prose here.
- To design or build an interface, use [`/design-better`](design-better.md).

## What you can do with it

| You want to | Run | You get |
|---|---|---|
| See a document as a canvas | `/show-better reports/pricing-strategy.md` | A canvas of components on a live page you can comment on and arrange |
| See the agent's last output | `/show-better` | The same, for that output |
| Share it with others | Export from the page | One html file with the canvas alone, which opens without the agent |
| Read it in a terminal | Ask for text | Plain text, Markdown, ASCII, or sentences for a screen reader |
| Draw it in your brand | Put your colours and fonts in `.better/theme.json`, or in `~/.better/theme.json` for every project | The canvas, its export and every skill's page in your colours and fonts |

On every canvas, it:

- **Groups the components by the questions you bring**, each group a dashed outline, with labelled arrows between components that relate.
- **Captions each component with its point**: the conclusion you should draw, and the items it is about drawn in the highlight colour (terracotta, unless your theme sets another).
- **Draws every component from data, by code**, so labels never collide and every chart shows its scales and units.
- **Checks every value against its source**, and opens the quoted passage when you click a value or a source line.

![A canvas with two groups: a comparison matrix linked to a slope chart, and a review loop linked to segmented bars of findings per round](img/show-better-canvas.png)
*A canvas from made-up data: each group answers one question, and each arrow is labelled with how two components relate.*

## Your workflow

![The show-better workflow: your steps on the top lane, the agent's on the bottom lane, in order](img/show-better-workflow.svg)
*Your steps are on the top lane, the agent's on the bottom one. The terracotta outline marks where your input matters most.*

1. **Start it** on the content.
2. **Read the canvas** on the live page: the whole map first, then open a component, and click a value or its source line to see the passage it comes from.
3. **Comment** on any part of a component, or ask a question. The agent replies under your message and changes the canvas in place.
4. **Arrange** the canvas: drag a component next to one it relates to, or add a box with a note, such as "show cost against time here". The agent turns the box into a component checked against the source, in the same place, and never moves what you moved.
5. **Accept** each done item, then say you are done. **Export** the canvas to share it.

## How long it takes

**How you work with it:** it builds the canvas on its own, then you lead a live session on the page for as long as you want to comment and arrange.

| Work | Rough time |
|---|---|
| A canvas for one document | 10–20 min, without you |
| Session on the page | 10–30 min, with you |

It takes longer for longer content, and with each round of comments.

## Reference

<details>
<summary><b>What happens</b></summary>

1. **It names the goal.** It works out what you must understand, learn, do or decide, and what you already know. For an expert reader it shows less. If it guesses the goal, it says so when it hands over.
2. **It reads all of the content** and writes an extract: your question and the answer, the parts, the relations between them, and every value and claim with the passage it comes from.
3. **It plans the canvas.** Groups by the questions you bring, one component per relation, the kind chosen by what you must do with it, a point that states a conclusion, highlights only on what the point names, and labelled links. It cuts a component that answers no question.
4. **It writes the canvas as data**: the items, values, labels and links of each component, never drawings or positions. The code lays out and draws everything.
5. **It checks the canvas.** A checker refuses data that cannot be drawn cleanly and prints every point, value and source; the agent compares each against the content.
6. **It shows you the canvas** and works with you in the page until you say it is done.

</details>

<details>
<summary><b>Your brand</b></summary>

`/design-better` writes one for you from your brand or design language. A theme file gives every colour role a value, and optionally a sans and a serif font: a regular and a bold TTF, OTF or WOFF file each, which the canvas measures its labels with. A project's `.better/theme.json` wins over your own `~/.better/theme.json` (or `~/.config/better-ai/theme.json`). [DESIGN.md](../DESIGN.md#themes) lists the roles and shows a whole file.

- Run `better.pyz theme` to see which theme applies and which pairs of your colours fall under 4.5:1 contrast. Your colours are drawn as you give them.
- A theme that is not valid is refused, with the file and the field named, so a canvas never goes out half in your brand.
- An exported canvas names your fonts and links each font's `url`, but carries no font file, so it shares no licensed font.

</details>

<details>
<summary><b>The component library</b></summary>

Each component is chosen by what you need to do with the content:

- **Choosing between options:** comparison matrix (marks with notes, unknown drawn apart from no, row groups, a use-case filter that dims the other rows and recounts each option), quadrant, decision tree.
- **Numbers:** figure in a sentence, table, dot plot, segmented bars (values on segments, the total at the end, a note per bar, a pending item as a dashed bar), slope chart, line with notes, scatterplot, icon array, strip and box, quantile dots, small multiples.
- **Relations:** concept map, node-link diagram, adjacency matrix, tree, linear sets, structure map.
- **Process and time:** flow with a loop, swimlanes, timeline.

Every component has a text equivalent: a table of its values or an outline of its relations, used by the text renderings and by screen readers.

</details>

<details>
<summary><b>What you get</b></summary>

- **A live page**, served on your machine. The canvas opens fitted to the window: groups as dashed outlines, each component captioned by its point, labelled arrows between them. Click a component, or press Enter on it, to open it in place; click a value or the source line to see the quoted passage. Esc or Show whole map goes back to the whole. Pan by dragging or with the arrow keys; zoom with the wheel, a pinch or the zoom buttons.
- **Read, Comment and Arrange.** In Comment, click any part of a component to comment on it, or write a message in the column on the right. In Arrange, drag a component to move it, or use New box to place a rough box with a note on what you want shown there. Drag a box or its corner to move or resize it, or use the arrow keys, with Shift to resize. The agent replies under your message, each item shows whether it is seen, being worked on or done, and you accept a done item or reply to send it back. A new version loads in place once you stop typing.
- **Export**, which downloads the canvas alone as one html file: read-only, with your moves, the sources inside it, no conversation, and it opens without a server.
- **Text instead**, for a terminal or chat: plain text, Markdown, ASCII only, or sentences and value lists for a screen reader.
- The spec the canvas was drawn from, `.show/<slug>/spec.json` (untracked in git until you commit or ignore it), and the content's answer stated in the chat.

</details>

<details>
<summary><b>Works with</b></summary>

- [`/write-better`](write-better.md) checks the wording of points, labels, links and sources.
- [`/write-better`](write-better.md) calls `/show-better` for content where a visual beats prose.

</details>

<details>
<summary><b>What it needs</b></summary>

| Capability | Without it |
|---|---|
| Python 3, and a browser that can reach the machine where the agent runs | It publishes the exported page if it can, or renders text or Markdown for the terminal or chat. |
| A way to hear about page actions as they happen | It asks you to say "sent" in the chat, then reads what you sent from the page's log. |
| Running commands at all | It says the canvas cannot be made or checked, and stops. |
| Viewing the page or a screenshot | It says it could not look at the result. |

</details>
