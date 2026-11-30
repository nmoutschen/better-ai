# `/interview-me`

Interviews you about how you read, how you review work, how your own writing sounds, and how you want agents to work for you, then writes personal guides agents follow.

![A chat: the user runs interview-me write; the agent shows two versions of a status message that differ only in where the question sits, and asks which the user would rather get and why](img/interview-me-chat.png)
*It shows two versions that differ in one thing, and asks which you would rather get and why.*

## When to use it

- Once, when you start with these skills: [`/write-better`](write-better.md) and [`/review-better`](review-better.md) follow the guides it writes.
- Agents' text often needs rewriting before you can act on it.
- Agents check work differently from how you would.
- Edits to your own text make it stop sounding like you.
- Agents ask, cite, guess or agree in ways you keep correcting.
- A rule in an existing guide no longer fits, or you corrected an agent in a way the guide does not cover.

Use [`/improve-better`](improve-better.md) instead to improve memory, instructions or skills from evidence in past sessions, without an interview.

## What you can do with it

| You want to | Run | You get |
|---|---|---|
| Run all four interviews | `/interview-me` | All four outputs below; you can stop after any interview |
| Teach agents how you read | `/interview-me write` | A `write-for-<name>` skill |
| Teach agents how you review | `/interview-me review` | A `review-for-<name>` skill, which you can also give to colleagues |
| Keep your voice when your text is edited | `/interview-me write-as` | A `write-as-<name>` skill, which you can also give to an editor or co-author |
| Tell any AI tool how to work for you | `/interview-me profile` | Short instructions to paste into its always-on settings |
| Change an existing guide | `/interview-me <path to the guide>` | The guide updated |

In every interview, it:

- **Works from your real material.** Documents you liked, reviews you wrote, corrections you made.
- **Asks you to compare concrete samples** instead of asking general questions about your preferences.
- **Shows you each guide before saving it**, so you can correct or delete rules.

## Your workflow

![The interview-me workflow: your steps on the top lane, the agent's on the bottom lane, in order](img/interview-me-workflow.svg)
*Your steps are on the top lane, the agent's on the bottom one. The terracotta outline marks where your input matters most.*

1. **Gather material** before you start: a document you found easy and one you found hard, a review you wrote, two or three times you corrected an agent.
2. **Run it** and share the material in one message.
3. **Answer its questions** about what you did with each piece.
4. **Pick between samples**: two short versions that differ in one thing. Say why.
5. **Check each guide** before it is saved: correct or delete rules, and choose where it goes.

## How long it takes

**How you work with it:** an interview. You are in the conversation the whole time, answering and choosing.

| Work | Rough time |
|---|---|
| One interview | 15–30 min |
| All four | 60–120 min |
| Update to one guide | 5–15 min |

It goes faster when you bring real material, and the guides rest on more evidence.

## Reference

<details>
<summary><b>What happens</b></summary>

1. **It reads what is already known.** It reads your memories, project instructions and any existing guides, and skips what they already answer. If a guide already covers the interview, it updates that guide instead.
2. **It asks for real material, in one message:**
   - `write`: a document you found easy to understand and act on, and one you found hard.
   - `review`: work you reviewed, with your comments: one piece a person made and one an agent made, if you have both.
   - `write-as`: two or three texts you wrote yourself, and edits of your text you rejected or accepted.
   - `profile`: two or three times you corrected an agent's way of working, plus any always-on instructions you already use.

   If you have nothing at hand, it builds comparisons from your current work and says the guide will rest on less evidence.
3. **It walks through the material with you.** It asks what you did with each document, review or correction, and follows up on vague words like "clear" or "too long", surprises and "it depends".
4. **It shows you samples to compare.** Two short versions differ in one thing, and you pick one, say why, and say what you would do next. For `review`, you also mark each criterion as blocking or a preference. For `write-as`, you mark each feature of your writing as one to keep or one that is fine to edit.
5. **It shows you each guide before saving it.** You correct or delete rules. It reminds you once that your approval makes the guide yours but does not show that it works. The real test is whether later work needs fewer corrections.
6. **It asks where to save each file** and writes them only after you agree.

It does not ask about any condition, diagnosis or who you are, and does not guess your ability from how you write.

</details>

<details>
<summary><b>What you get</b></summary>

- **`write-for-<name>`**: a skill with rules for writing text you understand and act on. You save it where your tool loads personal skills, or in a project's skills folder.
- **`review-for-<name>`**: a skill with your review criteria, split into blocking criteria and preferences, each marked for agent work, people's work or both. Saved the same way. It has three modes, picked from who made the work and who asks:
  - **Self-check**: an agent fixes its own work against your criteria before showing it to you.
  - **Pre-check**: a colleague you gave the guide to runs it on their work before sending it to you, and gets what you would point out. It is not your approval.
  - **Focus**: you run it on someone's work and get where to look first. It does not write your review.
- **`write-as-<name>`**: a skill with what makes your writing sound like you, and which edits you welcome. Agents, or people you give it to, use it to fix your text without changing your voice. It is for editing what you wrote, not for writing new text in your name. Saved the same way.
- **`profile-for-<name>.txt`**: short first-person instructions to paste into any AI tool's always-on instructions, such as Claude's profile preferences. It covers when to ask, how to source, how to state uncertainty, when to disagree, what to check before reporting work done, and which actions to confirm. It points to your other skills instead of copying them.
- **`profile-for-<name>.md`**: the record behind the profile, kept next to it. Updates start from this file.
- **A report** of what each output was built from, and which interviews you skipped.

Each rule records its scope, one example, and whether you chose it in a comparison, showed it in your material, or only said it. Each guide states that it is about form, criteria or ways of working, and is not a reason for an agent to agree with you.

The profile is loaded into every conversation and can make agents agree with you more. You can remove a rule at any time with `/interview-me <path of the record>`.

</details>

<details>
<summary><b>Works with</b></summary>

- [`/write-better`](write-better.md) reads your `write-for-<name>` skill and follows it on top of its own rules. The guide also applies to the text of [`/show-better`](show-better.md) canvases.
- [`/review-better`](review-better.md) adds your `review-for-<name>` criteria to every review, and treats your blocking criteria as blocking findings.
- [`/write-better`](write-better.md) follows your `write-as-<name>` skill when it edits text you wrote.
- It uses `/write-better` to word the guides.
- [`/improve-better`](improve-better.md) can later propose changes to these personal skills.

</details>

<details>
<summary><b>What it needs</b></summary>

- **Your material.** Without it, the guides rest on comparisons and what you say.
- **A question tool**, if your tool has one, for offering options. Otherwise it asks in plain text.
- **File access** to save the guides. Without it, it gives each file in a code block with the path to save it to.

It never changes a tool's settings itself. You paste the profile instructions.

</details>
