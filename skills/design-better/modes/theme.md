---
name: theme
description: Use when the user wants better-ai's own pages, such as show-better's canvases and their exported files, in their brand or design language.
---

# Mode: theme

FOLLOW these steps in order. The general rules of SKILL.md apply throughout. A theme is one file that gives better-ai's own pages the colours and typefaces of the user's brand: every skill's live page, show-better's canvases and the files they export read it. Asking where the theme applies, proposing missing roles from the brand's palette, showing the theme before it is placed, and reporting contrast instead of correcting it are design choices.

## 1. Find the colours and typefaces

READ the user's design language, brand guide or style sheet. IF there is none, ASK the user for their brand colours and typefaces, or RUN [language.md](language.md) first IF they want a design language. DO NOT invent brand colours.

## 2. Decide where it applies

ASK the user whether the theme is for this project or for every project. A theme for this project is `.better/theme.json` at the project root. A theme for every project is `~/.config/better-ai/theme.json`, or `$XDG_CONFIG_HOME/better-ai/theme.json` WHEN that is set. A project's theme wins over the user's.

## 3. Give every role a colour

READ [../templates/theme.md](../templates/theme.md) and WRITE a draft of the theme in its format. The draft is `.design/theme/.better/theme.json`, which no page reads. GIVE each role the colour of the design language that plays that role, by the role, not by the colour's name. Every role is required. WHEN the design language has no colour for a role, such as the four series colours, PROPOSE one from its palette and LIST it as your proposal in step 5.

## 4. Give the typefaces

GIVE the `sans` and `serif` typefaces the design language uses, each with a regular (400) and a bold (700) file: static TTF, OTF or WOFF files, because show-better measures its labels with them. ASK the user for the files, or DOWNLOAD the static files from the typeface's publisher WHEN its licence allows. IF there are no files for a typeface, LEAVE its role out: it keeps the default typeface.

IN the draft, GIVE the font files' paths in full.

GIVE a typeface's `url` only for a style sheet that the readers of an exported canvas may load, such as the font service the brand already uses. An export links the `url` and never carries a font file.

## 5. Check the draft and show it

RUN `python3 <skill dir>/scripts/better.pyz theme` in `.design/theme`. CHECK that it names the draft. IF it refuses the file, FIX the field it names and RUN it again.

SHOW the user each role with its colour, the colours you proposed in step 3, the typefaces left at the default in step 4, and each pair of colours the check lists under 4.5:1, with where that pair appears on the pages and one alternative. DO NOT change a brand colour to pass: the design language belongs to the user (SKILL.md, step 1). ASK the user to agree, and CHANGE the draft as they say.

## 6. Place the theme

ONCE the user agrees, COPY the draft to the place from step 2. FOR a theme for this project, COPY the font files into `.better/fonts/` and GIVE their paths relative to `.better/`, so the theme works for everyone who works on the project. FOR a theme for every project, GIVE them relative to its folder or in full. THEN DELETE `.design/theme/.better/`. RUN the check again in a folder where that file applies, and CHECK that it names that file: FOR a theme for every project, RUN it in a folder with no `.better/theme.json` above it. TELL the user that a page already served shows the theme once it is served again.
