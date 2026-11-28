"""Read the states TLC writes with `-dump`: each state is a conjunction of `/\\ name = value` lines, and each value is
in TLA+'s own syntax. Only the values the models here use are read: strings, integers, booleans, records
`[a |-> 1]`, sequences `<<1, 2>>`, sets `{1, 2}` and functions `(1 :> "a" @@ 2 :> "b")`. Anything else raises
ValueError, so a model that starts to use another kind of value fails loudly instead of being read wrong.
"""

from __future__ import annotations

import re

_TOKEN = re.compile(r'\s*(<<|>>|\|->|:>|@@|"(?:[^"\\]|\\.)*"|-?\d+|[A-Za-z_]\w*|[\[\]{}(),=])')


def _tokens(text: str) -> list[str]:
    tokens, at = [], 0
    while at < len(text):
        if text[at:].strip() == "":
            break
        found = _TOKEN.match(text, at)
        if not found:
            raise ValueError(f"cannot read the TLA+ value at {text[at : at + 40]!r}")
        tokens.append(found.group(1))
        at = found.end()
    return tokens


class _Reader:
    def __init__(self, text: str):
        self.tokens, self.at = _tokens(text), 0

    def peek(self) -> str | None:
        return self.tokens[self.at] if self.at < len(self.tokens) else None

    def take(self, expected: str | None = None) -> str:
        token = self.peek()
        if token is None or (expected is not None and token != expected):
            raise ValueError(f"expected {expected!r}, found {token!r}")
        self.at += 1
        return token

    def items(self, close: str, item) -> list:
        found = []
        while self.peek() != close:
            found.append(item())
            if self.peek() == ",":
                self.take(",")
        self.take(close)
        return found

    def value(self):
        token = self.take()
        if token.startswith('"'):
            return token[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        if re.fullmatch(r"-?\d+", token):
            return int(token)
        if token in ("TRUE", "FALSE"):
            return token == "TRUE"
        if token == "<<":
            return self.items(">>", self.value)
        if token == "{":
            return {"set": self.items("}", self.value)}
        if token == "[":
            return dict(self.items("]", self.field))
        if token == "(":
            pairs = {}
            while True:
                key = self.value()
                self.take(":>")
                pairs[key] = self.value()
                if self.peek() != "@@":
                    break
                self.take("@@")
            self.take(")")
            return pairs
        raise ValueError(f"not a TLA+ value the models use: {token!r}")

    def field(self):
        name = self.take()
        self.take("|->")
        return name, self.value()


def value(text: str):
    """One TLA+ value, as Python: str, int, bool, dict (record or function), list (sequence) or {"set": [...]}."""
    reader = _Reader(text)
    found = reader.value()
    if reader.peek() is not None:
        raise ValueError(f"text after the value: {reader.peek()!r}")
    return found


def state(text: str) -> dict:
    """One state, `/\\ x = 1 /\\ y = <<>>`, as {variable: value}."""
    found = {}
    for part in re.split(r"^/\\ ", text.strip(), flags=re.M):
        if not part.strip():
            continue
        name, _, rest = part.partition(" = ")
        found[name.strip()] = value(rest)
    return found


def dump(text: str) -> list[dict]:
    """Every state of a file TLC wrote with `-dump <file>`, in the order TLC wrote them."""
    return [state(block) for block in re.split(r"^State \d+:\s*$", text, flags=re.M) if block.strip()]
