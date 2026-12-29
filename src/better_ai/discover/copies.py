"""discover-better: where the words of a piece of evidence occur outside it, and how `redact` takes them out.

A copy is found by its words: the same words in the same order, whatever the case, the whitespace and the punctuation
between them, so it finds each copy `check` warns about and more. A text of up to `SHORT` words is different:
"no" and "not sure" stand in much text that is no copy. It is a copy only as a whole field or as a quotation, and any
other place that holds it is left and named.

`FREE_TEXT` lists the fields of each record that hold text someone wrote: only those are changed. The words in any other
field, such as a file's path, are found by `elsewhere`, and the ones left in free text by `holding`, for `redact` to
name.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Iterator
from typing import Any

from ..quotes import quote_in_span

REMOVED = "[removed]"
SHORT = 3  # the most words of a text that is a copy only as a whole field or a quotation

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
# The fields that hold what someone said in that record itself, by the file or the folder: other evidence, and the user's
# own answers. The same short text there is no copy. In the log, what the user wrote.
SAID = {
    "evidence": ("words.text", "summary", "span", "page_words"),
    "sources": ("origin.given.text",),
    "decisions.jsonl": ("answer.text",),
    "moves.jsonl": ("answer.text",),
    "changes.jsonl": ("cause.answer.text", "from", "to"),
    "discover.json": ("idea", "appetite", "brought"),
}
_MARKS = " .,;:!?\u2026\"'\u201c\u201d\u201e\u2018\u2019\u00ab\u00bb()[]*_"  # what can stand around a short text


def _folded(value: str) -> tuple[str, list[int]]:
    """The value with no case, and for each of its characters the place in `value` it comes from."""
    folded, places = [], []
    for place, character in enumerate(value):
        for part in character.casefold():
            folded.append(part)
            places.append(place)
    return "".join(folded), places


def composed(text: str) -> str:
    """The text with each accent and its letter as one character."""
    return unicodedata.normalize("NFC", text)


def is_short(text: str) -> bool:
    """Whether a text has at most `SHORT` words. `don't` and `5.00` are one word each. A text with an email address or a
    phone number is never short: it points to one person wherever it stands."""
    if re.search(r"\S@\S", text) or sum(map(str.isdigit, text)) >= 9:
        return False
    return len(re.findall(r"\w+(?:['\u2019.,-]\w+)*", composed(text))) <= SHORT


class Words:
    """The texts to find. `ids` are the evidence they come from. `rendered` says how a brief writes a text: with it,
    the words are found as the brief shows them, on one line."""

    def __init__(self, texts: Iterable[str], ids: Iterable[str] = (), rendered=None):
        self._long, self._quoted, self._short = [], [], []
        shown = rendered or (lambda text: text)
        given = [t for t in texts if t.strip() and t != REMOVED]
        for text in dict.fromkeys(form for t in given for form in (t, composed(t), unicodedata.normalize("NFD", t))):
            tokens = re.findall(r"\w+", text.casefold())
            if len(tokens) < 2:  # its own signs count, as in `C++`
                bare = text.strip().strip(_MARKS) or text.strip()
                body = r"\s+".join(re.escape(part) for part in shown(bare).casefold().split())
            elif rendered:
                # the marks a brief puts before a character, or in place of one, stand between the words
                body = r"(?:&(?:amp|lt|gt);|[^\w\n])+".join(re.escape(t).replace("_", r"\\?_") for t in tokens)
            else:
                body = r"\W+".join(re.escape(t) for t in tokens)
            # an underscore is no part of a word: Markdown puts it around one
            pattern = re.compile(rf"(?<![^\W_]){body}(?![^\W_])")
            if is_short(text):
                self._short.append(pattern)
                self._quoted += self._quotations(body, [re.escape(shown(i).casefold()) for i in ids], bool(rendered))
            else:
                self._long.append(pattern)

    @staticmethod
    def _quotations(body: str, ids: list[str], in_brief: bool) -> list[re.Pattern]:
        """Where a short text is a copy: it is the whole field, it stands in quote marks, or the evidence's id is given for
        it, as in `E-coord-1: No.` and `No (E-coord-1)`."""
        marks, quote = rf"[\s\\{re.escape(_MARKS)}]*", "[\"'\u201c\u201d\u201e\u2018\u2019\u00ab\u00bb]"
        # in a brief, a line that shows one field and nothing else
        whole = rf"(?m:^(?:- |decision: |why: ){marks}({body}){marks}$)" if in_brief else rf"\A{marks}({body}){marks}\Z"
        found = [whole, rf"(?<!\w){quote}({body})(?:\\?[.,;:!?\u2026])*{quote}(?!\w)"]
        for ident in ids:
            found.append(rf"(?<![\w-]){ident}:\s*({body})(?=\\?[.;!?)\]\u2026]|\s*(?:\n|\Z))")
            found.append(rf"(?:\A\s*|[.:;!?]\s+|\\?[(\[])({body})\.?\s*\\?[(\[]{ident}\\?[)\]]")
        return [re.compile(pattern) for pattern in found]

    @staticmethod
    def _found(patterns: list[re.Pattern], value: str) -> list[tuple[int, int]]:
        folded, places = _folded(value)
        found = []
        for pattern in patterns:
            match = pattern.search(folded)
            while match:
                start, stop = match.span(pattern.groups)
                if folded[max(start - 1, 0) : stop + 1] != REMOVED:  # the mark is no copy of the word `removed`
                    found.append((places[start], places[stop - 1] + 1))
                match = pattern.search(folded, match.start() + 1)  # copies can overlap
        return sorted(found)

    def occurs(self, value: str) -> bool:
        """Whether the words are anywhere in the value, also where `removed_from` leaves them."""
        return bool(self._found(self._long + self._short, value))

    def occurs_in_file(self, text: str) -> bool:
        """Whether the words are in a file of any form: as they are, or with JSON's escapes read."""

        def character(escape: re.Match) -> str:
            return chr(int(escape[1], 16)) if escape[1] else " " if escape[2] in "bfnrt" else escape[2]

        read = re.sub(r"\\(?:u([0-9a-fA-F]{4})|(.))", character, text)
        read = read.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
        return any(self.occurs(composed(" ".join(form.split()))) for form in (text, read))

    def removed_from(self, value: str, *, own: bool = False) -> str:
        """The value with each copy replaced by one mark; copies that overlap are one. `own` says that the value is what
        someone said there, such as an answer: the same short text is theirs, and no copy."""
        out, end = [], 0
        for start, stop in self._found(self._long + ([] if own else self._quoted), value):
            if start >= end:
                out += [value[end:start], REMOVED]
            end = max(end, stop)
        return "".join(out) + value[end:]


def _free(relative: str, record: dict) -> tuple[str, ...]:
    fields = FREE_TEXT.get(relative.split("/", 1)[0], ())
    return (*fields, "from", "to") if relative == "changes.jsonl" and record.get("field") == "appetite" else fields


def _said(relative: str, record: dict) -> tuple[str, ...]:
    if relative == "conversation.jsonl":
        return FREE_TEXT[relative] if record.get("by") == "user" or record.get("type") == "accepted" else ()
    return SAID.get(relative.split("/", 1)[0], ())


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
    free, said, changed = _free(relative, record), _said(relative, record), []

    def cleaned(value: Any, at: str) -> Any:
        if isinstance(value, dict):
            return {name: cleaned(part, f"{at}.{name}" if at else name) for name, part in value.items()}
        if isinstance(value, list):
            return [cleaned(part, at) for part in value]
        if at not in free or not isinstance(value, str):
            return value
        new = words.removed_from(value, own=at in said)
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
        if at not in free and at.rsplit(".", 1)[-1] not in FIXED and words.occurs(value)
    ]
    return list(dict.fromkeys(found))


def holding(relative: str, record: dict, words: Words) -> list[str]:
    """The free-text fields that hold the words anywhere, also as a short text inside other text."""
    free = _free(relative, record)
    return list(dict.fromkeys(at for at, value in _strings(record) if at in free and words.occurs(value)))
