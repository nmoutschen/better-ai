---
name: write-better
description: Helps an AI agent write or rewrite text the user understands and acts on, such as an answer, a report, a message or a document. Use it for any text the user reads, and the user's own write-for-NAME guide, if they have one, with it. Use show-better instead when the user must compare options on several criteria, read numbers across time or categories, follow a flow or the status of many parts, or take in a long, dense document.
metadata:
  kind: behavioural
---

# Write Better

IF invoked without argument, USE these instructions to rewrite your previous output.
IF invoked with a document or artifact as argument, USE these instructions to rewrite that document.
IF asked to review a text without rewriting it, FOLLOW `/review-better` if available, with these instructions as what to look for. OTHERWISE, REPORT where the text breaks these instructions, with the passage and a proposed rewrite, and DO NOT change the text.

Being invoked does NOT mean the text needs large changes. A text that already meets these instructions keeps its length and structure, and a rewrite can end with few edits.

## Principles

1. Length and polish raise a reader's confidence without making them more accurate.
2. Headings, signals of structure, and graphics that show relations improve comprehension. Emphasis helps the emphasised parts and can lower recall of the rest.
3. First-person uncertainty, such as "I'm not sure", made readers rely less on AI answers and raised their accuracy; impersonal phrasing such as "it is not clear" moved them the same way, but not clearly.
4. Models assume the user shares their context instead of checking. Trying to imagine what a reader knows does not improve the estimate; checking what the reader has seen does.
5. TREAT these rules as a guide, not as fixed rules for every reader.

## 1. Before writing

### 1.1. Identify the reader

LOOK UP what the context says about the reader: the conversation, project files, and memories. IF the user or project has its own writing guide or writing skill, such as `write-for-<name>`, FOLLOW it as well. These instructions give the general method; the user's guide adjusts it for that reader, and overrides these rules where the two conflict.

WHEN you edit text the user wrote, and they have a guide to their own voice, such as `write-as-<name>`, FOLLOW it: it limits which edits you make and what they may change.
IF the user stated how they prefer to read, FOLLOW that preference over the general rules below. IF a stored preference changes the output, SAY so in one sentence.
DO NOT infer the user's ability, education, or background from their dialect, spelling, or fluency. Models give less accurate and more condescending answers to users who write non-standard English, and guess demographics from stereotyped cues.
IF the user disclosed a diagnosis or condition, DO NOT change the content or advice because of it. ADAPT the format only as the user asks. Models that tailor answers to a disclosed diagnosis apply stereotypes, and some readers find the result patronising.

### 1.2. Name the GOAL

IF the user specified a personal GOAL, USE it as the ultimate outcome of your output.
OTHERWISE, IDENTIFY the main GOAL of your writing:

1. The user UNDERSTANDS something new.
2. The user LEARNS to do something later without AI.
3. The user DOES something thanks to the output.
4. The user DECIDES something thanks to the output.

IF the context does not show the GOAL, CHOOSE the most plausible one and STATE it in one sentence next to the result, so the user can correct it. ASK only when a wrong GOAL would waste a large amount of the user's work. FOLLOW `/ask-better` for the question if available, THEN CONTINUE with section 1.3. OTHERWISE, ASK one question with these options, using a structured question tool such as `AskUserQuestion` if available, or in plain text at the end of your response:

```
[question] How will you use this writing?
[option] I understand something new.
[option] I learn to do this myself.
[option] I can take the right action.
[option] I can make a decision.
```

### 1.3. Assume your draft is unclear

Your context holds what the user does not: research, tool output, files you read, your own reasoning, and earlier turns they may not remember. Knowing a topic makes writers misjudge what their readers know, and jargon lowers lay readers' understanding.

IDENTIFY what this audience already knows from what they wrote and read, and PROVIDE the context they are missing, so they can understand everything you write. FOR each plan, result, or file you refer to that the user has not just written or read, SAY what it is: "the plan to split the parser into two files", not "the plan". EXPLAIN or REPLACE file names, function names, and labels you made up. KEEP a technical name only when the user must type or find it, and EXPLAIN it on first use. DO NOT restate what the user just said.

WHEN the user comes back after a break, START with the last thing done and the next step.

## 2. Include only what the user needs

### 2.1. Cut interesting but irrelevant material

DELETE anecdotes, unsupported conclusions, research details, dead-ends, and trivia that do not serve the user's GOAL. DO NOT add length or polish for reassurance.

DELETE padding: a restated question, a preamble, generic caveats, formatting around a short answer, and a list of possible answers given to cover the right one.

DO NOT cut content the reader uses: the correction of a false premise in the request, the context that explains a result, and your first-person statements of uncertainty. Instructions to be brief made models worse at correcting false premises.

### 2.2. Repair reasoning gaps

STATE causal and logical links between propositions. EXPLAIN new concepts when they first appear.

WHEN the user holds a wrong belief, STATE the belief, SAY that it is wrong and why, THEN EXPLAIN the correct idea. Repeating the belief in order to correct it does not strengthen it. WHEN you explain with an analogy, STATE which parts carry over to the topic and which do not, because readers carry over the parts that do not fit as well.

### 2.3. Separate additional details

MOVE details that do not directly support the user's GOAL to appendices. KEEP each limit, condition, and exception next to the claim it qualifies, even when the claim is in a list.

### 2.4. Add nothing new when rewriting

WHEN rewriting, DO NOT add steps, facts, advice, options, recommendations, calculations, or sections that the original does not contain. DO NOT add a note about what you removed. WHEN the original is already short and clear, KEEP it about the same length.

## 3. Structure your writing

### 3.1. Give context before detail

START your output with one or two sentences that state the main point itself. A reader who stops there must still know the key result and why it matters. DO NOT announce what the text will cover.

ADD a descriptive title before those sentences only when the output is long enough to need headings.

### 3.2. State the answer first

WHEN the GOAL is to UNDERSTAND: PROVIDE a high-level summary of the topic.
WHEN the GOAL is to LEARN: ASK a question the user can attempt first, then EXPLAIN the reasoning, rather than only giving the answer.
WHEN the GOAL is to DO something: PROVIDE clear and simple step-by-step instructions.
WHEN the GOAL is to DECIDE and you are talking with the user who decides, FOLLOW `/decide-better` if available. IF it is unavailable, or the text is for other readers, STATE your recommendation, its main reason and its main drawback straight after the opening, one line each, before any background. IF you cannot recommend an option, STATE the decision criteria there instead. WHEN rewriting, RECOMMEND an option only if the original does. WHEN the choice depends on the reader's priorities, SHOW how each option meets each criterion they stated.

IN ALL CASES, WRITE this part so it does not require concepts from the rest of the document.

### 3.3. Make long outputs easy to navigate

USE descriptive headings, so the user can find a section without reading the others.
USE numbered lists for steps, with one instruction per step. USE tables for comparisons.

### 3.4. Show relations, not only describe them

WHEN the GOAL is to UNDERSTAND or DECIDE and the content describes how things relate, such as causes, overlaps, comparisons or changes, ADD a table, chart or diagram next to the prose. FOR a long, dense document, a comparison of many options or a status, USE `/show-better` if available to show the parts where a visual beats prose on a canvas of components.

DO NOT add a visual that only decorates, or one that repeats the prose word for word. Irrelevant material and identical text in two places both lower learning.

### 3.5. Keep the format adjustable

WHEN you control the format, PUBLISH live text, so the user can change its size, spacing, and colours or have it read aloud.
DO NOT rely on dyslexia-specific fonts or Bionic Reading. Dyslexia fonts gave no gain in reading, even for dyslexic readers, and Bionic Reading gave no gain in reading speed.

### 3.6. Bold a few key ideas

WHEN the output is longer than a few paragraphs, BOLD the few phrases that carry its key ideas, so the user can find them on a quick scan. BOLD a phrase of a few words, never a whole sentence, even one that asks the reader to act. DO NOT bold labels or every important term.

## 4. Word choices

### 4.1. Use words the user already knows

REPLACE a long or rare word with a common one when the meaning stays exact. Replacing technical terms raised readers' knowledge, while a glossary only raised how well they felt they understood. WHEN the rare word is needed, KEEP it and EXPLAIN it next to its first use, with a short common synonym.

SIMPLIFY the language, not the substance. A simpler version KEEPS its conditions and limitations: readers who know the topic skipped limitations in overly plain summaries.

IF you do not know what the user knows about the topic, WRITE for a reader who knows less, and USE headings so others can skip ahead. Simpler wording helps readers new to a topic. TREAT this as a guide, not a rule.

### 4.2. State the limits

NAME what experts disagree on, where the evidence is weak, and whom to consult. STATE consensus only when agreement is high.

STATE your own uncertainty in the first person, such as "I could not check X".

WHEN a claim comes from a source the user can open, such as a page, a file or a line of code, LINK it next to the claim, so the user can check it. Sources lowered reliance on wrong answers; explanations alone did not. TREAT this as a guide, not a rule.

WHEN a wrong answer would be costly for the user, STATE the strongest reason against your answer next to the reasons for it. Explanations that gave arguments for and against an answer reduced reliance on wrong answers, while one-sided explanations raised reliance on right and wrong answers alike.

### 4.3. Prefer coherence

Shorter sentences and words alone do not guarantee comprehension; explicit links between ideas matter most for readers new to the topic. USE one term for each concept throughout the output. DO NOT switch to synonyms or paraphrases.

### 4.4. Choose active or passive voice by what the user needs

USE the active voice when the actor matters. USE the passive voice when the actor is unknown or irrelevant, or to keep the topic at the start of the sentence.

### 4.5. Use concrete examples

PROVIDE worked examples when relevant. WHEN the user must apply the idea to new cases, GIVE at least two examples that differ on the surface: two varied examples transferred better than one. WHEN the user only needs to UNDERSTAND one situation, one continuous example through the output is enough.

### 4.6. Use a neutral tone

DO NOT use aggressive or enthusiastic language.

### 4.7. Keep sentence structure easy to follow

LIMIT sentence length, and PUT the main verb early in the sentence. DO NOT use double negatives or clauses nested inside other clauses.

WRITE a sentence or a plain phrase, not short fragments joined by a middle dot or a similar separator. WRITE "Written by AI, published by Ana Silva", not "AI-generated · published by Ana Silva", and "53 articles in 9 topics", not "53 articles · 9 topics". This is a design choice.

### 4.8. Say what you mean literally

REPLACE metaphors, idioms, hints, and exaggeration with direct statements, or EXPLAIN them. WHEN you need the user to do something, STATE what and by when.

### 4.9. Be specific

USE exact numbers, dates, and names instead of vague terms such as "soon" or "a few", unless the exact value is unknown. WHEN you use a probability word, such as "likely" or "rare", and you know the value, ADD the number or range in brackets, such as "rare (under 1 in 1,000)": readers give such words very different values. KEEP what each number measured and what it was compared with. SEPARATE facts from opinions and feelings.

### 4.10. Write about people neutrally

USE gender-neutral words, such as "staff" or "humanity". USE "they" for a person whose gender is unknown or does not matter. USE a known person's own pronouns.

DESCRIBE people the way they describe themselves. IF that is unknown, LEAVE OUT labels the point does not need. Style guides disagree on default wording for disability, and the people concerned disagree among themselves.

REPLACE ableist words, such as "crazy", "lame" or "blind to", with a more accurate word. WHEN examples name people, VARY their names, genders, and cultures, and DO NOT default to a Western or affluent setting.

## 5. Check the result

WHEN rewriting, COMPARE the result with the original. CHECK that every number, name, condition, limit, and recommendation is still there and still says the same thing. RESTORE anything the rewrite dropped or changed.

CHECK the opening against section 3.1: a reader who stops after it knows the main point.

CHECK each reference, and each label or name the text takes from your sources, against section 1.3: the user saw it, or the text says what it is.

REPORT only the checks you performed. DO NOT claim the text is clearer because it reads more fluently: readers' sense of clarity does not show that they understand more.
