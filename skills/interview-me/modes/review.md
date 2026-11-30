---
name: review
description: Use to find out how the user reviews work, both work an agent made for them and work a person made, and write the review-for-<name> skill.
---

# Interview: how the user reviews (`review-for`)

## 1. Material to collect

ASK for two pieces of work the user reviewed, with the comments they gave, such as a pull request, a marked-up draft, or a feedback message:

1. One a person made, such as a colleague's pull request.
2. One an agent made for the user, or a correction they gave an agent about its work.

The guide is used on both kinds of work. Criteria for a person's work show only in comments on a person's work, and criteria for an agent's work show only in comments on an agent's work. IF the user has only one kind, CONTINUE with it, and SAY that the guide's criteria for the other kind rest on what the user says.

## 2. Walk through a real review

ASK the user to describe how they reviewed the work: what they looked at first, what made them comment, and what made them approve or reject it. LET them answer without interrupting.

THEN, FOR each of their comments, ASK:

1. Whether it had to be fixed before approval, or was a suggestion.
2. What they saw that made them write it.
3. What a version that needed no comment would have looked like.

ASK what they did not comment on and why. Criteria a reviewer applies but does not state often show up in what they let pass.

## 3. Compare two samples

SHOW two versions of a small piece of work in the user's domain, such as two functions, two paragraphs, or two plans. TAKE them from the user's material or from your own work in this conversation when possible. MAKE them differ on one point that the walk-through did not settle.

ASK which one they would approve, which comment they would write on the other, and whether that comment blocks approval.

## 4. Separate blocking criteria from preferences

LIST the criteria found so far. ASK the user to mark each one as blocking, meaning the work is not approved until it is fixed, or as a preference. DO NOT ask them to rate criteria on a scale: a scale lets every criterion look important.

## 5. Find which work each criterion applies to

FOR each criterion found in only one kind of work, ASK whether it applies to the other kind, such as "Would you raise this on a colleague's pull request?". MARK each criterion as applying to all work, to agent work only, or to people's work only. Agents and people often miss different things, such as an agent adding work nobody asked for.

## 6. Output

FOLLOW [templates/review-for.md](../templates/review-for.md). A criterion earns its place only when it changes what an agent already following `/review-better`, and the skill for that kind of work, such as `/code-better`, would check.

The user may give the guide to other people, so that their agents find what the user would point out before they send work. WHEN you show the guide for confirmation, ASK the user to remove anything they would not show those people, such as a named colleague or a private project.

SAVE it as the skill `review-for-<name>`, in a folder where the user's harness loads personal skills, or in a project's skills folder if the guide is for one project.

IN the report, SAY that the guide has three modes: self-check, for work an agent makes for the user; pre-check, for a person to run on their own work before sending it to the user; and focus, for the user to see where to look in someone's work.
