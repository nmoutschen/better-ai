"""The canvas: placement, link routing, moves and boxes, the page data, the export. T9 replaces this stub."""

from __future__ import annotations


def page_data(spec: dict, events: list[dict]) -> dict:
    """The data the page draws (`/data`): the placed components as SVG with their text, the groups, the links and the
    boxes. `spec` is a checked spec without nulls, `events` the lines of the log."""
    raise NotImplementedError("canvas.page_data is T9's")


def standalone(spec: dict, events: list[dict]) -> str:
    """The canvas alone as one html file with its styles, script and data inline, read-only."""
    raise NotImplementedError("canvas.standalone is T9's")
