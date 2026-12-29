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

# The signs that change what the words next to them say. They are compared like words; other punctuation is set aside.
COMPARISONS = "<>=≤≥≠≈±∓≪≫≦≧≲≳≮≯"
CURRENCIES = "$¢-¥֏؋߾߿৲৳৻૱௹฿៛₠-⃀﷼"  # inside [...]: ¢-¥ and ₠-⃀ are ranges
MINUS = "−"
WORDS_AND_SIGNS = re.compile(rf"[^\W_]+|[{COMPARISONS}{CURRENCIES}{MINUS}%‰]")
# A sign the words of a quote cannot leave out when the page has it just before a number, or just after one.
SIGN_BEFORE = re.compile(rf"(?!=)[{COMPARISONS}{CURRENCIES}{MINUS}]")  # leaving out "=" changes nothing: n = 40
SIGN_AFTER = re.compile(rf"[{CURRENCIES}%‰±]")


# The brackets of an HTML tag are no comparison signs. Only a tag of a known element, or of a custom one (named with a
# hyphen), with well-formed attributes, and a comment or doctype: a saved page mixes tags with text such as "x<y", which
# an HTML parser would take for a tag too.
ELEMENTS = (
    "a abbr acronym address article aside b bdi bdo big blockquote body br button caption cite code col colgroup data dd "
    "del details dfn dialog div dl dt em figcaption figure font footer form h[1-6] head header hr html i iframe img input "
    "ins kbd label legend li link main mark menu meta nav noscript ol option p picture pre q rp rt ruby s samp script "
    "section select small source span strike strong style sub summary sup svg table tbody td template textarea tfoot th "
    "thead time title tr tt u ul var video wbr"
).split()
ATTRIBUTE = r"""\s+[^\s<>"'=/]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s<>"'=`]+))?"""
TAG = re.compile(
    rf"<!--.*?-->|<!doctype[^<>]*>|</?(?:{'|'.join(ELEMENTS)}|[a-z][a-z0-9]*-[\w-]*)(?:{ATTRIBUTE})*\s*/?>",
    re.IGNORECASE | re.DOTALL,
)
# A tag that follows a hyphen or dash is taken out whole, so "-<b>5</b>" stays a minus five; any other leaves a space.
TAG_AFTER_DASH = re.compile(rf"(?<=[-–−])(?:{TAG.pattern})", TAG.flags)


def normalise(text: str) -> str:
    """The words and signs of `text` for comparing: lower case, one space between them, other punctuation set aside.
    A hyphen or dash written onto the number after it is a minus sign. HTML tags are left out, and its character
    references, such as "&gt;", are read."""
    text = html.unescape(TAG.sub(" ", TAG_AFTER_DASH.sub("", text)))
    folded = unicodedata.normalize("NFKC", text).casefold().replace("\u00ad", "")  # a soft hyphen is no break
    folded = re.sub(r"(?m)^[ \t]*(?:>[ \t]*)+(?=[^\W\d_]|[\"'“‘*\[(#])", "", folded)  # a quoted block's ">"
    folded = re.sub(r"(?m)^[ \t]*={2,}[ \t]*$", "", folded)  # the line under a heading
    folded = folded.replace("<=", "≤").replace(">=", "≥").replace("⩽", "≤").replace("⩾", "≥")
    folded = re.sub(rf"(?<![\w.%)\]])[-–](?=[{CURRENCIES}]?[.,]?\d)", MINUS, folded)  # not "10-20" or "COVID-19"
    return " ".join(WORDS_AND_SIGNS.findall(folded))


# Scripts that put no space between words: Han (with its marks), Hiragana, Katakana, Thai, Lao, Burmese and Khmer.
UNSPACED = re.compile(
    "[\u3005-\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0003ffff"
    "\u3040-\u309f\u30a0-\u30ff\u31f0-\u31ff"
    "\u0e00-\u0e7f\u0e80-\u0eff\u1000-\u109f\ua9e0-\ua9ff\uaa60-\uaa7f\u1780-\u17ff]"
)


def quote_in_span(quote: str, span: str) -> bool:
    """The quote's words occur in the span as whole words, with the same signs, after whitespace and other punctuation
    are normalised. Where the quote starts or ends with a number, the span has no sign next to it that the quote leaves
    out. A word the span breaks over two lines with a hyphen may be whole in the quote."""
    words = normalise(quote)
    if not words:
        return False
    joined = re.sub(r"(?<=[^\W\d_])-[ \t]*\n\s*(?=[^\W\d_])", "", span)
    return any(_occurs(words, normalise(text)) for text in dict.fromkeys((span, joined)))


def _occurs(words: str, text: str) -> bool:
    """Where a character on either side of an end of the quote is of a script that puts no space between words, no
    boundary can be seen there, and none is asked for."""
    first, last = words.split()[0], words.split()[-1]
    start = text.find(words)
    while start >= 0:
        end = start + len(words)
        if _parted(text[start - 1 : start], words[0]) and _parted(words[-1], text[end : end + 1]):
            before, after = text[:start].split()[-1:], text[end:].split()[:1]
            if not (_left_out(first, before, SIGN_BEFORE) or _left_out(last, after, SIGN_AFTER)):
                return True
        start = text.find(words, start + 1)
    return False


def _left_out(end: str, beside: list[str], signs: re.Pattern) -> bool:
    """Whether the span has a sign beside the quote's end, where that end is a number or a sign itself."""
    numeric = any(c.isdecimal() for c in end) or bool(SIGN_BEFORE.fullmatch(end))
    return numeric and bool(beside) and bool(signs.fullmatch(beside[0]))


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
