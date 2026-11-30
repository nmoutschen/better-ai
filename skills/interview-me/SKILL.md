---
name: interview-me
description: Interviews the user about how they read, how they review work, how their own writing sounds, and how they want AI agents to work for them, then writes what it learns as personal guides, write-for-NAME, review-for-NAME and write-as-NAME (NAME is the user's name), and as short profile instructions the user can paste into any AI tool, so agents write text the user understands and acts on, check work the way the user would, point out what the user would raise in other people's work, edit the user's own text without changing their voice, and ask, source and disagree the way the user needs. Works from the user's real documents, reviews and corrections, and from comparisons of concrete samples, not from general questions about their preferences.
argument-hint: "[write | review | write-as | profile | PATH-TO-EXISTING-GUIDE]"
metadata:
  kind: procedural
---

# Interview Me

IF invoked without argument, RUN the four interviews in this order, with the Instructions below for each:

1. `write`: how the user reads. It writes the `write-for-<name>` skill.
2. `review`: how the user reviews work, made by agents and by people. It writes the `review-for-<name>` skill.
3. `write-as`: how the user's own writing sounds. It writes the `write-as-<name>` skill.
4. `profile`: how the user wants agents to work for them. It writes profile instructions: a short text the user pastes into the always-on instructions of any AI tool, such as Claude's profile preferences. It runs last because the profile points to the other three skills.

IF invoked with `write`, `review`, `write-as` or `profile`, RUN only that interview.
IF invoked with the path of an existing guide or profile record, READ [modes/update.md](modes/update.md): it is MANDATORY. FOLLOW its steps instead of the Instructions below; the General rules still apply.

The GOAL is that the user DOES less explaining and correcting later: agents write text this user understands and acts on, check work against this user's criteria, and work the way this user needs. The guides and the profile are only a means to that.

Being invoked does NOT mean a long interview or new rules are needed. IF the existing guides or profile already cover what the user wants, these instructions can end with no change.

## Principles

1. What people say helps them, and the criteria they state for judging work, only partly match what helps them and what their actual judgments reveal. Learners preferred, and felt they learned more from, the format that taught them less, and experts leave out much of what they do when they describe it.
2. Comparing concrete work samples and justifying the choice made tacit quality criteria partly explicit. Walking through one real incident revealed the reasons behind a person's actions.
3. Recall of past behaviour is imperfect, even for recent days. A document the user wrote or reacted to is stronger evidence than their memory of it.
4. AI interviewers produce answers of about the same quality as human interviewers. Their main failure is not following up on surprising or unclear answers.
5. A user profile in an LLM's context made most models tested more agreeable, and feedback given in context was applied where it should not be. The model mirrored the user's views only when the context let it infer them.
6. Users accepting a summary of their interview shows that they accept it, not that it is accurate.
7. These rules adapt methods from other settings to an AI interviewing a user about their own reading, reviewing, and use of AI. TREAT them as a guide, not as fixed rules.

## Instructions

FOLLOW these steps in order, for each interview.

### 1. Pick the interview

READ the file of the interview you run: it is MANDATORY, and steps 3 to 6 cannot run without it. It lists the material to collect, the interview's own steps, the template of its output and where to save it.

| Interview | What it finds out | File |
|---|---|---|
| `write` | how the user reads | [modes/write.md](modes/write.md) |
| `review` | how the user reviews work, made by agents and by people | [modes/review.md](modes/review.md) |
| `write-as` | how the user's own writing sounds | [modes/write-as.md](modes/write-as.md) |
| `profile` | how the user wants agents to work for them | [modes/profile.md](modes/profile.md) |

### 2. Look up what is already known

READ the conversation, memories, project instructions, and any existing writing guide, `write-for-*`, `review-for-*` or `write-as-*` skill, profile record, or profile instructions. LIST what they already say about how the user reads, reviews, and wants agents to work.

DO NOT ask about anything they already answer. IF an existing guide or profile covers the interview you run, READ [modes/update.md](modes/update.md), which is MANDATORY, and FOLLOW its steps for that guide or profile instead of the steps below.

### 3. Collect real material

ASK the user, in one message, for the material the interview file lists.

READ each item before the interview. IF you cannot open it, ASK the user to paste it. NOTE what each item shows, such as the length of its opening, which review comments ask for a change before approval, or what an agent did before the user corrected it. These notes are not rules yet.

IF the user has no material at hand, CONTINUE with the comparisons in the interview file, built from a topic in their current work. SAY that the output will rest on fewer kinds of evidence.

### 4. Run the interview

FOLLOW every step of the interview file, in order, up to its Output section.

### 5. Write the output

FOLLOW the template the interview file names, and the interview file's own rules for its output. WRITE each rule by the general rule [Write each rule from evidence](#write-each-rule-from-evidence).

### 6. Confirm and save the output

CONFIRM the output with the user by the general rule [Confirm before saving](#confirm-before-saving).

USE the name the user gives in the names `write-for-<name>`, `review-for-<name>`, `write-as-<name>` and `profile-for-<name>`; OTHERWISE PROPOSE one from the context.

PROPOSE where to save each file. The interview file says which kind of location fits. IF you do not know where the user's harness loads skills, ASK the user. WRITE the files only after the user agrees, because they change how every later agent behaves.

### 7. Report

STATE what the output was built from: which documents, reviews and corrections you read, how many comparisons the user made, and which interviews were skipped. IF an output rests only on what the user said, SAY so. ADD what the interview file asks the report to say.

DO NOT claim the guides or the profile will improve the output.

## General rules

APPLY these rules in every step and every mode.

### Ask about one thing, in its own terms

ASK about the item itself, such as "How long should the first paragraph be?", not "Do you agree that short openings are better?". Agree/disagree questions give lower-quality answers than questions about the item itself.

ASK about one thing per question. IF you use a structured question tool, such as `AskUserQuestion`, OFFER concrete options and LET the user write their own.

DO NOT suggest the answer you expect, and DO NOT praise or judge the user's answers.

### Follow up before moving on

FOLLOW UP, with one question, WHEN an answer:

1. Uses a vague quality word, such as "clear", "concise", "too long", "professional" or "readable". ASK what it looked like in a specific document.
2. Surprises you, or contradicts what their material showed. ASK about the difference. DO NOT resolve it yourself.
3. States a rule with no example. ASK for the last time it mattered.
4. Says "it depends". ASK what it depends on.

### Ask about the options the user rejected

WHEN the user describes a choice, ASK what they rejected, such as "Was there another way this could have been done that would have been worse?". Asking about the options a person rejected revealed the reasons behind their actions.

### Use hypotheticals only for scope

ASK hypotheticals only to find when a rule applies, such as "Would this change for an urgent message?". DO NOT record a hypothetical answer as a preference by itself: it partly reflects what the person knows a situation requires, and what they chose or showed is stronger evidence of what they prefer.

### Respect the user's time and limits

PUT the questions whose answers change the output most first. AFTER each interview, OFFER to stop and write the output from what you have. Answers get worse as an interview gets long.

ASK only about documents, reviews, agent behaviour, and the choices the user makes about them. DO NOT ask the user to disclose a condition, a diagnosis, or anything about who they are, and DO NOT infer their ability or background from how they write.

### Write each rule from evidence

FOLLOW `/write-better` for the wording if available. OTHERWISE, USE plain words, one term per concept, and literal statements.

WRITE each rule with:

1. The rule, as an instruction to an agent.
2. When it applies, and when it does not.
3. Its evidence: **chose** (the user picked it in a comparison or could act on it), **shown** (their material, review comments or corrections show it), or **said** (they stated it). IF the evidence contradicts itself, WRITE the rule from what the user chose or showed, and RECORD what they said next to it.
4. One example the user approved or wrote, taken from the interview or their material. An example shows what the rule means in practice. Examples helped on some tasks and not on others, so the example goes with the rule, not in place of it.

WRITE the behaviour a trait was meant to cause, with its scope, instead of the trait, such as "the user is detail-oriented" or "the user is an expert". LEAVE OUT anything the user did not confirm, any condition or diagnosis, and any view the user holds on a topic: the guides and the profile are about form, criteria and ways of working, and SAY that they are not a reason to agree with the user.

KEEP each guide short enough to read in a few minutes. A rule earns its place only when it changes what an agent would do without it. The guides and the profile adjust general skills, such as `/write-better` and `/code-better`, for one user: DO NOT repeat those skills' rules.

### Confirm before saving

SHOW the user each guide or profile, or each changed rule, before saving it. ASK them to correct or delete rules. SAY, once, that their approval makes the output theirs but does not show that it works: the test is whether later output needs fewer corrections.

### Missing capabilities

IF you cannot write files, GIVE each file in a code block, with the path where the user should save it. IF you have no structured question tool, ASK in plain text. IF you cannot do another step, SAY which step and what the output does not rest on because of it. DO NOT present that step as done.
