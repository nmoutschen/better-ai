# `/write-better`

Writes or rewrites text so you understand it and can act on it: an answer, a report, a message or a document.

![A chat: a vague agent answer about gaps between skills, the user runs write-better, and the agent rewrites it to name the two skills that skip a handoff, stating the goal it assumed](img/write-better-chat.png)
*It rewrites the agent's last answer with the main point first, and states the goal it assumed.*

## When to use it

- An agent's answer or report is hard to read or act on.
- You have a document you want rewritten for its readers.
- You want a text reviewed without changes.

You often get it without naming it: it loads by itself when an agent writes text you will read, and the other skills use it for their reports.

Running it does not mean the text needs large changes. A text that already meets its rules keeps its length and structure.

Use [`/show-better`](show-better.md) instead when content is better shown than told, such as a long, dense document, a comparison of many options or a status: it shows it as a canvas of components.

## What you can do with it

| You want to | Run | You get |
|---|---|---|
| Fix the agent's last answer | `/write-better` | The answer rewritten |
| Rewrite a document | `/write-better docs/onboarding.md` | The file rewritten |
| Find what makes a text hard to read | `/write-better review docs/onboarding.md` | Each problem with its passage and a proposed rewrite; the text unchanged |
| Have every text written for you | Run [`/interview-me`](interview-me.md) once | Rewrites that follow your `write-for-<name>` guide |

In every text, it:

- **Names your goal** for the text: understand, decide, do or learn.
- **Puts the main point first** and cuts what you don't need.
- **Uses plain, specific words**, one term per idea, and adds a table or diagram when the text describes how things relate.

## Your workflow

![The write-better workflow: your steps on the top lane, the agent's on the bottom lane, in order](img/write-better-workflow.svg)
*Your steps are on the top lane, the agent's on the bottom one. The terracotta outline marks where your input matters most.*

1. Run it after an answer you find hard to read, or on a document.
2. Read the opening: it gives you the result in one or two sentences.
3. Check the goal it assumed, stated next to the result when it had to guess one.
4. If the text still misses, say what is wrong, or run [`/do-better`](do-better.md).

## Reference

<details>
<summary><b>What happens</b></summary>

1. **It looks up who will read the text**, from the conversation, project files and memories.
   - If you have a writing guide, such as `write-for-<name>`, it follows it. Where the two conflict, your guide wins.
   - When it edits text you wrote and you have a `write-as-<name>` guide, it makes only the edits the guide allows and keeps your voice.
   - A reading preference you stated wins over its general rules.
2. **It names the goal of the text**: you understand something, learn to do it yourself, take an action, or make a decision.
   - If the goal is unclear, it picks the most plausible one and states it next to the result.
   - It asks only when a wrong goal would waste much of your work.
3. **It writes:**
   - It adds the context you are missing, and says what each plan, file or result it mentions is.
   - It cuts padding and side material.
   - It states links between ideas, and moves details to appendices.
   - It opens with the main point, so you can stop after one or two sentences and still know the result.
   - It shapes the rest by the goal: a summary to understand, a question to attempt first to learn, numbered steps to act, a recommendation in one line to decide.
   - It uses common words, one term per concept, short sentences, exact numbers, and first-person statements of what it is unsure of.
4. **It checks the result.**
   - In a rewrite, it compares with the original. Every number, name, condition, limit and recommendation must still be there and mean the same.
   - It adds nothing the original did not contain.
   - It checks that the opening carries the main point.
   - It checks that you saw each thing the text mentions, or that the text says what it is.

</details>

<details>
<summary><b>What you get</b></summary>

- The rewritten text, or the new text.
- A one-sentence statement of the goal it assumed, if it had to choose one.
- For a review: where the text breaks the rules, the passage, and a proposed rewrite, with the text left unchanged.

It reports only the checks it performed. It does not claim the text is clearer because it reads more fluently.

</details>

<details>
<summary><b>Works with</b></summary>

It calls:

- Your `write-for-<name>` guide, if you have one from [`/interview-me`](interview-me.md).
- [`/ask-better`](ask-better.md) if it must ask about the goal.
- [`/decide-better`](decide-better.md) when the text is for a decision you make.
- [`/review-better`](review-better.md) to review a text without rewriting it.
- [`/show-better`](show-better.md) to show content where a visual beats prose as a canvas of components.

It is called by most skills, for the text you read:

- [`/code-better`](code-better.md) for its report and explanations.
- [`/design-better`](design-better.md) for the words in an interface and its report.
- [`/research-better`](research-better.md) to present its findings.
- [`/review-better`](review-better.md) for its report.
- [`/show-better`](show-better.md) to check the wording of its points, labels and sources.
- [`/interview-me`](interview-me.md) for the wording of your guides.
- [`/do-better`](do-better.md) to check a correction to text.

</details>

<details>
<summary><b>What it needs</b></summary>

- **Reading the conversation, project files and memories** to know the reader.
- **Asking you.** With a structured question tool, it asks through it. Otherwise, it asks in plain text at the end of its response.
- **Editing the document**, for rewrites of a file.

</details>
