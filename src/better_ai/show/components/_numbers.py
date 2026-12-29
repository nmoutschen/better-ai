"""The one number rule of every kind: the range a kind draws, how a value is written, exact sums and differences, and
round axis ticks.

A value is written with the digits it needs to equal the spec's value: no exponent, no rounding, no thousands
separator, and the true minus sign. Arithmetic runs on the decimals the spec wrote, so 0.1 + 0.2 is written 0.3.
"""

from __future__ import annotations

import math
from decimal import Decimal

from .. import scene as sc
from ..problem import Problem

LIMIT, TINY = 1e15, 1e-12  # the sizes a scale draws; zero is in range too
MINUS = "\u2212"


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and (isinstance(v, int) or math.isfinite(v))


def range_problem(path, v):
    """The Problem of a value no scale draws, or None."""
    if not is_num(v):
        return Problem(path, f"{v!r} is not a finite number", "a number")
    if v and not TINY <= abs(v) < LIMIT:
        return Problem(path, "is too large or too small to draw", f"0, or a size from {TINY:g} to below {LIMIT:g}")
    return None


def in_range(problems, path, value):
    problem = range_problem(path, value)
    if problem:
        problems.append(problem)
    return not problem


def exact(v):
    """The decimal the number was written as."""
    if isinstance(v, Decimal):
        return v
    return Decimal(repr(v)) if isinstance(v, float) else Decimal(v)


def total(values):
    return sum(map(exact, values), Decimal(0))


def difference(before, after):
    return exact(after) - exact(before)


def percentile(sorted_values, p):
    """Linear interpolation between closest ranks."""
    k = (len(sorted_values) - 1) * exact(p)
    i = int(k)
    j = min(i + 1, len(sorted_values) - 1)
    low = exact(sorted_values[i])
    return low + (exact(sorted_values[j]) - low) * (k - i)


def fmt(v):
    """A number as the reader writes it; a string is already written."""
    if isinstance(v, str):
        return v
    d = exact(v)
    if not d:
        return "0"
    s = format(d, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace("-", MINUS)


def signed(v):
    s = fmt(v)
    return s if s.startswith(MINUS) or s == "0" else "+" + s


def nice_ticks(lo, hi, n=4):
    """Round tick values that cover lo..hi, about n steps apart."""
    lo, hi = exact(lo), exact(hi)
    if hi <= lo:
        hi = lo + 1
    # never finer than floats of this size tell apart, so the labels differ
    raw = max((hi - lo) / n, exact(math.ulp(float(max(abs(lo), abs(hi))))) * 4)
    mag = Decimal(1).scaleb(raw.adjusted())
    step = next(exact(s) * mag for s in (1, 2, 2.5, 5, 10) if exact(s) * mag >= raw)
    return [float(k * step) for k in range(math.floor(lo / step), math.ceil(hi / step) + 1)]


def apart(ticks, length, size, weight):
    """Do the tick labels keep clear of each other along `length` units?"""
    widest = max(sc.text_width(fmt(t), size, weight) for t in ticks)
    return len(ticks) == 1 or length / (len(ticks) - 1) >= widest + 12


def fit_ticks(lo, hi, length, size, n=4, weight=400):
    """Ticks over lo..hi whose labels do not crowd each other along `length` units: at most about n steps, and at
    least the two ends."""
    for k in range(n, 0, -1):
        ticks = nice_ticks(lo, hi, k)
        if apart(ticks, length, size, weight):
            return ticks
    return [ticks[0], ticks[-1]]
