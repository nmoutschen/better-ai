"""The check of a quote against the page a verifier read, shared by the skills whose verifiers check quotes.

A verifier saves the text it read to a file and passes it to `set` with `--raw <file>`. `check_read` refuses unless
each passage of the span the verifier copied occurs in that file, and the quote occurs in one passage, and it returns the
file's `sha256` for the record to keep. `check_quoted` checks a quote alone, for `add --raw`. Neither makes a network
call or reads another file.
"""

from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from pathlib import Path

from . import paths, records

CURRENCIES = "$\u00a2-\u00a5\u20a0-\u20cf\u0e3f\u17db"  # inside [...], with two ranges
COMPARISONS = "<>=\u2264\u2265\u2260\u2248\u00b1\u2213\u226a\u226b"
MINUS = "\u2212"
# A minus is a dash written onto a number, after a space or an opening mark: not the dash of "10-20", "COVID-19" or
# "kg-1". Markdown's emphasis can stand before it.
_MINUS = re.compile(
    rf"(^|[\s(\[{{|/~,;:\"'\u2018\u201c{COMPARISONS}])[*_]*[-\u2010\u2013{MINUS}]([{CURRENCIES}]?)[.,]?(?=\d)"
)
# LaTeX: the "$" of "$p < 0.05$" and "$95\%$" is no currency. That of "$5 or US$ 6" is.
_MATH = re.compile(r"\$(?!\s|\d[^$\s]*\s)([^$]{1,60})(?<!\s)\$(?!\d)")
# A sign with a space next to its number belongs to it too: "$ 5", "\u20ac 5", "5 \u20ac". Between two numbers, "$", "\u00a3"
# and "\u00a5" belong to the second and any other sign to the first: "10 \u20ac 20 \u20ac".
_TOKEN = re.compile(
    rf"([{COMPARISONS}])|{MINUS}?(?:(?:[$\u00a3\u00a5]|(?<!\d )[{CURRENCIES}]) (?=\d)|[{CURRENCIES}])?[^\W_]+"
    rf"(?:(?<=\d)(?:[{CURRENCIES}]| (?![$\u00a3\u00a5])[{CURRENCIES}])(?!\d))?"
)


def _read(text: str) -> tuple[str, dict[int, str]]:
    """The words of `text` for comparing, and the comparison signs before a word, by the place the word starts at. The
    minus and the currency of a number are part of it, so a quote cannot leave them out, as it cannot cut a word."""
    folded = unicodedata.normalize("NFKC", html.unescape(text)).casefold()
    folded = re.sub(r"\s+", " ", folded).replace(MINUS, "-")
    for written, sign in (
        ("<=", "\u2264"),
        (">=", "\u2265"),
        ("\u2a7d", "\u2264"),
        ("\u2a7e", "\u2265"),
        ("\u2266", "\u2264"),
        ("\u2267", "\u2265"),
        ("!=", "\u2260"),
    ):
        folded = folded.replace(written, sign)
    folded = re.sub(r"<?(?<!-)-+>|<-+(?![\d-])", " ", folded.replace("+/-", "\u00b1"))  # an arrow is no comparison
    folded = _MINUS.sub(rf"\1{MINUS}\2", _MATH.sub(r" \1 ", folded))
    words, signs, place, before = [], {}, 0, ""
    for found in _TOKEN.finditer(folded):
        if found[1]:
            before += found[1]
            continue
        if before:
            signs[place], before = before, ""
        words.append(found[0].replace(" ", ""))
        place += len(words[-1]) + 1
    return " ".join(words), signs


def normalise(text: str) -> str:
    """The words of `text` for telling whether two texts are the same: lower case, one space between them, and no
    punctuation but the minus and the currency of a number. The comparison signs follow, each with its place."""
    words, signs = _read(text)
    return " ".join([words, *(f"{place}{sign}" for place, sign in signs.items())])


# Scripts that put no space between words: Han (with its marks), Hiragana, Katakana, Thai, Lao, Burmese and Khmer.
UNSPACED = re.compile(
    "[\u3005-\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0003ffff"
    "\u3040-\u309f\u30a0-\u30ff\u31f0-\u31ff"
    "\u0e00-\u0e7f\u0e80-\u0eff\u1000-\u109f\ua9e0-\ua9ff\uaa60-\uaa7f\u1780-\u17ff]"
)


def quote_in_span(quote: str, span: str) -> bool:
    """The quote's words occur in the span as whole words, after whitespace and punctuation are normalised, and each
    comparison sign of the quote is the span's too. A sign that only the span has does not count: it can be markup, such
    as the ">" of a tag or of a quoted block, and leaving it out is like leaving out "more than". Where a character on
    either side of an end of the quote is of a script that puts no space between words, no boundary can be seen there,
    and none is asked for."""
    (words, signs), (text, spans) = _read(quote), _read(span)
    if not words:
        return False
    start = text.find(words)
    while start >= 0:
        end = start + len(words)
        whole = _parted(text[start - 1 : start], words[0]) and _parted(words[-1], text[end : end + 1])
        if whole and all(sign in spans.get(start + place, "") for place, sign in signs.items()):
            return True
        start = text.find(words, start + 1)
    return False


def _parted(left: str, right: str) -> bool:
    """Whether a word may end between two neighbouring characters of a normalised text ("" past its ends)."""
    return left in ("", " ") or right in ("", " ") or bool(UNSPACED.match(left) or UNSPACED.match(right))


def _spaced(text: str) -> str:
    """`text` with each run of whitespace as one space: a passage copied on one line matches a page that wraps it."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def raw_text(ctx: records.AddContext | records.SetContext, then: str) -> tuple[str, str]:
    """The text of the file given with `--raw`, and its sha256. `then` says where to save the page when none was
    given. A file inside the unit is refused: the records themselves hold the quote."""
    if ctx.raw is None:
        raise paths.refusal(ctx.unit.label, "this needs the page the verifier read", then)
    ctx.raw_read = True
    path = Path(ctx.raw)
    try:
        if not path.is_file():
            raise OSError("not a file")
        inside = path.resolve().is_relative_to(Path(ctx.unit.path).resolve())
        data = path.read_bytes()
    except OSError as error:
        raise paths.refusal(
            ctx.unit.label, f"cannot read --raw {ctx.raw} ({error})", "give the file you saved the page's text to"
        ) from None
    if inside:
        raise paths.refusal(ctx.unit.label, f"--raw {ctx.raw} is inside {ctx.unit.label}", then)
    return data.decode("utf-8", "replace"), hashlib.sha256(data).hexdigest()


def check_quoted(ctx: records.AddContext, quote: str, then: str) -> None:
    """Refuse unless the quote's words occur in the `--raw` file, compared as `check_read` compares them with the span.
    `then` is as for `raw_text`."""
    text, _ = raw_text(ctx, then)
    if not quote_in_span(quote, text):
        raise paths.refusal(
            ctx.unit.label,
            f"the quote does not occur in {ctx.raw}: {quote[:80]!r}",
            "copy the quote from the saved page exactly, as one passage",
        )


def check_read(
    ctx: records.SetContext,
    passages: list[str],
    quote: object,
    then: str,
    reworded: str = 'set unverified with the reason "reworded"',
) -> str:
    """Refuse unless each passage occurs in the `--raw` file (whitespace aside) and the quote occurs within one
    passage; return the file's sha256. `then` is as for `raw_text`; `reworded` is what a skill's verifier does when
    the page says it in other words."""
    text, digest = raw_text(ctx, then)
    page = _spaced(text)
    for passage in passages:
        if not _spaced(passage) or _spaced(passage) not in page:
            raise paths.refusal(
                ctx.unit.label,
                f"the span does not occur in {ctx.raw}: {passage[:80]!r}",
                "copy the span from the saved page exactly, or set the outcome that says why you could not",
            )
    if not isinstance(quote, str) or not any(quote_in_span(quote, passage) for passage in passages):
        raise paths.refusal(
            ctx.unit.label,
            "the quote does not occur in the span",
            "copy the part of the page that holds the quote, or " + reworded,
        )
    return digest
