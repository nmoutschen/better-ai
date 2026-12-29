"""discover-better: where the words of a piece of evidence occur outside it, and how `redact` takes them out.

A copy is found by its words: the same words in the same order, whatever the case, the whitespace and the punctuation
between them, so it finds each copy `check` warns about and more. The words of a text of one word are matched with
their punctuation, as `check` does, so that "No." does not take each "no" out of the records.

`FREE_TEXT` lists the fields of each record that hold text someone wrote: only those are changed. The words in any other
field, such as a file's path, are found by `elsewhere`, for `redact` to name.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from typing import Any

from ..quotes import quote_in_span

REMOVED = "[removed]"

# The fields that hold free text, by the file or the folder of the record. A field inside a list is one for each entry.
FREE_TEXT: dict[str, tuple[str, ...]] = {
    "discover.json": ("idea", "appetite", "brought"),
    "items.jsonl": ("text", "risks.text", "testable.text", "ambiguity"),
    "changes.jsonl": ("cause.reasoning", "cause.answer.text"),  # and from and to, of the appetite
    "options.jsonl": ("text", "cost", "speed", "upkeep", "undo"),
    "moves.jsonl": ("why", "answer.text"),
    "briefs.jsonl": ("decision", "why", "questions"),
    "decisions.jsonl": ("asked", "default", "answer.text"),
    "tests.jsonl": ("what", "rule", "cost", "reason", "result.text"),
    "conversation.jsonl": ("text", "source", "reason", "value"),
    "evidence": ("words.text", "summary", "span", "page_words", "reason"),
    "sources": ("title", "said_by_role", "origin.given.text"),
}
# Fields that hold an id, a time or a value of a fixed set: a word in one of them is never a person's words.
FIXED = ("type", "at", "by", "id", "kind", "status", "field", "direction", "read", "move", "step", "note", "outcome")
FIXED += ("form", "setting", "about", "runner", "coordinator", "since", "updated_at", "answered_at", "sha256")


def _folded(value: str) -> tuple[str, list[int]]:
    """The value with no case, and for each of its characters the place in `value` it comes from."""
    folded, places = [], []
    for place, character in enumerate(value):
        for part in character.casefold():
            folded.append(part)
            places.append(place)
    return "".join(folded), places


class Words:
    """The texts to find. `rendered` says how a brief writes a text: with it, the words are found as the brief shows
    them, on one line."""

    def __init__(self, texts: Iterable[str], rendered=None):
        self._patterns = []
        for text in dict.fromkeys(t for t in texts if t.strip() and t != REMOVED):
            tokens = re.findall(r"\w+", text.casefold())
            if len(tokens) < 2:
                shown = (rendered(text) if rendered else text).casefold()
                body = r"\s+".join(re.escape(part) for part in shown.split())
            elif rendered:
                # the marks a brief puts before a character, or in place of one, stand between the words
                body = r"(?:&(?:amp|lt|gt);|[^\w\n])+".join(re.escape(t).replace("_", r"\\?_") for t in tokens)
            else:
                body = r"\W+".join(re.escape(t) for t in tokens)
            self._patterns.append(re.compile(rf"(?<!\w){body}(?!\w)"))

    def _spans(self, value: str) -> list[tuple[int, int]]:
        folded, places = _folded(value)
        found = []
        for pattern in self._patterns:
            match = pattern.search(folded)
            while match:
                found.append((places[match.start()], places[match.end() - 1] + 1))
                match = pattern.search(folded, match.start() + 1)  # copies can overlap
        return sorted(found)

    def within(self, value: str) -> bool:
        return bool(self._spans(value))

    def removed_from(self, value: str) -> str:
        """The value with each copy replaced by one mark; copies that overlap are one."""
        out, end = [], 0
        for start, stop in self._spans(value):
            if start >= end:
                out += [value[end:start], REMOVED]
            end = max(end, stop)
        return "".join(out) + value[end:]


def _free(relative: str, record: dict) -> tuple[str, ...]:
    fields = FREE_TEXT.get(relative.split("/", 1)[0], ())
    return (*fields, "from", "to") if relative == "changes.jsonl" and record.get("field") == "appetite" else fields


def _strings(value: Any, at: str = "") -> Iterator[tuple[str, str]]:
    """Each string of a record, with its field as `FREE_TEXT` names it."""
    if isinstance(value, str):
        yield at, value
    elif isinstance(value, dict):
        for name, part in value.items():
            yield from _strings(part, f"{at}.{name}" if at else name)
    elif isinstance(value, list):
        for part in value:
            yield from _strings(part, at)


def without(relative: str, record: dict, words: Words) -> tuple[dict, list[str]]:
    """The record with no copy in its free text, and the fields that changed. Evidence stays what its checks need."""
    free, changed = _free(relative, record), []

    def cleaned(value: Any, at: str) -> Any:
        if isinstance(value, dict):
            return {name: cleaned(part, f"{at}.{name}" if at else name) for name, part in value.items()}
        if isinstance(value, list):
            return [cleaned(part, at) for part in value]
        if at not in free or not isinstance(value, str):
            return value
        new = words.removed_from(value)
        if new != value:
            changed.append(at)
        return new

    new = cleaned(record, "")
    if changed and relative.startswith("evidence/"):
        _keep_valid(new)
    return new, list(dict.fromkeys(changed))


def _keep_valid(evidence: dict) -> None:
    """A quote is at most 600 characters, and occurs in the span its verifier copied: a mark can be longer than the
    word it replaces, and the words can be in the span and only partly in the quote."""
    words = evidence.get("words") or {}
    for holder, name in ((words, "text"), (evidence, "page_words")):
        if len(holder.get(name) or "") > 600:
            holder[name] = REMOVED
    if "span" in evidence and "text" in words and not quote_in_span(words["text"], evidence["span"]):
        evidence["span"] = words["text"]


def elsewhere(relative: str, record: dict, words: Words) -> list[str]:
    """The fields that hold the words and that `without` does not change."""
    free = _free(relative, record)
    found = [
        at
        for at, value in _strings(record)
        if at not in free and at.rsplit(".", 1)[-1] not in FIXED and words.within(value)
    ]
    return list(dict.fromkeys(found))
