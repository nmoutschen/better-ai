"""The scene model: what a show-better component draws, as shapes with bounding boxes.

A component returns a `Scene`: a frame and the shapes inside it. `to_svg` writes the scene as one SVG, and
`problems` runs the geometry checks on the same shapes (the fuzz suite calls it on every kind's scene). Text has no
width in an SVG, so `text_width` estimates it from a table of measured advance widths (`text_widths.py`).

Colours are role names only (`PALETTE`); `to_svg` writes their values in the active theme (page/theme.py): n14n's, the
values of DESIGN.md, unless a brand theme applies. Fonts are `sans` and `serif`, measured and named the same way. All
geometry is in canvas units.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from xml.sax.saxutils import escape, quoteattr

from ..page import theme
from ..page.widths import own_width
from .text_widths import FIRST, WIDTHS

PALETTE = theme.N14N  # the role names a shape may use, with their n14n values
FONTS = theme.FONT_ROLES
MARKS = ("yes", "partly", "no", "unknown")
DIRECTIONS = ("down", "right", "up", "left")

ARROW = 12  # the arrowhead is a fixed-size marker, this many units long
MIN_LAST_RUN = 2 * ARROW  # the last straight run before an arrowhead
TEXT_GAP = 4  # text boxes keep this far apart
FRAME_MARGIN = 6  # shapes keep this far from the frame
ASCENT, DESCENT = 0.8, 0.2  # the text box above and below the baseline, in text sizes
TOUCH = 1.5  # an end this close to a box starts or ends at it
INSET = 1.0  # a line must go this far into a box to cross it
BACKGROUND = ("grid", "axis")  # roles of lines drawn behind the data: never crossings


def _colour(name, what):
    if name is not None and name not in PALETTE:
        raise ValueError(f"{what}: unknown colour {name!r}; allowed: {', '.join(PALETTE)}")


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float


@dataclass
class Text:
    x: float
    y: float  # the baseline
    text: str
    size: float
    weight: int = 400
    font: str = "sans"
    fill: str = "ink"
    anchor: str = "start"
    role: str | None = None
    attrs: dict = field(default_factory=dict)  # extra attributes written as they are, such as data-value

    def __post_init__(self):
        _colour(self.fill, "Text.fill")
        if self.font not in FONTS:
            raise ValueError(f"Text.font: unknown font {self.font!r}; allowed: {', '.join(FONTS)}")
        if self.anchor not in ("start", "middle", "end"):
            raise ValueError(f"Text.anchor: unknown anchor {self.anchor!r}; allowed: start, middle, end")


@dataclass
class Line:
    x1: float
    y1: float
    x2: float
    y2: float
    stroke: str = "ink"
    width: float = 1
    dash: str | None = None
    arrow: bool = False  # an arrowhead at (x2, y2)
    role: str | None = None  # "loop" marks a link that runs back on purpose
    attrs: dict = field(default_factory=dict)

    def __post_init__(self):
        _colour(self.stroke, "Line.stroke")


@dataclass
class Path:
    points: list
    stroke: str = "ink"
    width: float = 1.5
    dash: str | None = None
    arrow: bool = False  # an arrowhead at the last point
    fill: str | None = None
    role: str | None = None  # "loop" marks a link that runs back on purpose
    attrs: dict = field(default_factory=dict)

    def __post_init__(self):
        _colour(self.stroke, "Path.stroke")
        _colour(self.fill, "Path.fill")
        if len(self.points) < 2:
            raise ValueError("Path.points: needs at least two points")


@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float
    fill: str | None = "background"
    stroke: str | None = "border"
    width: float = 1
    dash: str | None = None
    role: str | None = None
    attrs: dict = field(default_factory=dict)

    def __post_init__(self):
        _colour(self.fill, "Rect.fill")
        _colour(self.stroke, "Rect.stroke")


@dataclass
class Circle:
    cx: float
    cy: float
    r: float
    fill: str | None = "series-1"
    stroke: str | None = None
    width: float = 1
    role: str | None = None
    attrs: dict = field(default_factory=dict)

    def __post_init__(self):
        _colour(self.fill, "Circle.fill")
        _colour(self.stroke, "Circle.stroke")


@dataclass
class Mark:
    """The round comparison mark, drawn as shapes and paths, never as a glyph."""

    cx: float
    cy: float
    r: float
    mark: str
    role: str | None = None
    attrs: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.mark not in MARKS:
            raise ValueError(f"Mark.mark: unknown mark {self.mark!r}; allowed: {', '.join(MARKS)}")


@dataclass
class Scene:
    frame: Box
    shapes: list = field(default_factory=list)
    direction: str | None = None  # the layout direction links run in; None: no link check

    def __post_init__(self):
        if self.direction is not None and self.direction not in DIRECTIONS:
            raise ValueError(f"Scene.direction: unknown direction {self.direction!r}; allowed: {', '.join(DIRECTIONS)}")

    def add(self, shape):
        self.shapes.append(shape)
        return shape

    def boxes(self):
        return [(s, shape_box(s)) for s in self.shapes]


# ---------- text widths ----------


def _table(weight, font):
    """The advance widths of the active theme's font, or of n14n's, which text_widths.py holds."""
    return theme.active().widths(font, weight) or WIDTHS[f"{font}{700 if weight >= 550 else 400}"]


def text_width(text, size, weight=400, font="sans"):
    """The estimated advance width of `text` in canvas units; a character the table lacks takes its own width where that
    does not depend on the font, or the average width."""
    table = _table(weight, font)
    average = sum(table) / len(table)
    total = 0.0
    for ch in text:
        i = ord(ch) - FIRST
        own = own_width(ch)
        total += own if own is not None else table[i] if 0 <= i < len(table) else average
    return total * size


def shape_box(shape):
    """The bounding box of a shape; a text's box is its estimated width and its ascent and descent."""
    if isinstance(shape, Text):
        w = text_width(shape.text, shape.size, shape.weight, shape.font)
        x = {"start": shape.x, "middle": shape.x - w / 2, "end": shape.x - w}[shape.anchor]
        return Box(x, shape.y - ASCENT * shape.size, w, (ASCENT + DESCENT) * shape.size)
    if isinstance(shape, Rect):
        return Box(shape.x, shape.y, shape.w, shape.h)
    if isinstance(shape, (Circle, Mark)):
        return Box(shape.cx - shape.r, shape.cy - shape.r, 2 * shape.r, 2 * shape.r)
    pts = _points(shape)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return Box(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


def _points(shape):
    if isinstance(shape, Line):
        return [(shape.x1, shape.y1), (shape.x2, shape.y2)]
    return [tuple(p) for p in shape.points]


# ---------- SVG ----------


def _n(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _c(name):
    return "none" if name is None else theme.active().colours[name]


def _family(font):
    return theme.active().family(font)


def _extra(shape):
    out = ""
    if shape.role:
        out += f" data-role={quoteattr(shape.role)}"
    for key, value in shape.attrs.items():
        out += f" {key}={quoteattr(str(value))}"
    return out


def _stroke(stroke, width, dash):
    out = f' stroke="{_c(stroke)}" stroke-width="{_n(width)}"'
    return out + (f' stroke-dasharray="{dash}"' if dash else "")


def _marker(colour):
    return (
        f'<marker id="sb-arrow-{colour}" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="{ARROW}" '
        f'markerHeight="{ARROW}" markerUnits="userSpaceOnUse" orient="auto">'
        f'<path d="M0 0 L10 5 L0 10 z" fill="{_c(colour)}"/></marker>'
    )


def _mark_svg(m):
    """A round mark: its circle and glyph in one `<g>` that carries the mark's attributes, so that dimming or styling
    the mark (the matrix filter) takes the whole of it."""
    x = _extra(m)
    body = _mark_parts(m)
    return f"<g{x}>{body}</g>" if x else body


def _mark_parts(m):
    cx, cy, r = m.cx, m.cy, m.r
    back, fore = _c("background"), _c("on-primary")
    if m.mark == "unknown":
        return (
            f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}" fill="{back}" stroke="{_c("muted")}" '
            f'stroke-width="1.5" stroke-dasharray="3 2.5"/>'
            f'<text x="{_n(cx)}" y="{_n(cy + 0.38 * r)}" font-family="{_family("sans")}" font-size="{_n(1.1 * r)}" '
            f'font-weight="700" fill="{_c("muted")}" text-anchor="middle">?</text>'
        )
    if m.mark == "yes":
        fill, glyph = (
            "done",
            f'<path d="M{_n(cx - 0.4 * r)} {_n(cy)} l{_n(0.3 * r)} {_n(0.3 * r)} l{_n(0.5 * r)} {_n(-0.6 * r)}" '
            f'fill="none" stroke="{fore}" stroke-width="{_n(0.18 * r)}" stroke-linecap="round" '
            f'stroke-linejoin="round"/>',
        )
    elif m.mark == "no":
        k = 0.35 * r
        fill, glyph = (
            "highlight-text",
            f'<path d="M{_n(cx - k)} {_n(cy - k)} L{_n(cx + k)} {_n(cy + k)} M{_n(cx + k)} {_n(cy - k)} '
            f'L{_n(cx - k)} {_n(cy + k)}" fill="none" stroke="{fore}" stroke-width="{_n(0.16 * r)}" '
            f'stroke-linecap="round"/>',
        )
    else:
        a, b = 0.42 * r, 0.3 * r
        fill, glyph = (
            "border",
            f'<path d="M{_n(cx - a)} {_n(cy)} C{_n(cx - 0.2 * r)} {_n(cy - b)} {_n(cx - 0.05 * r)} {_n(cy - b)} '
            f'{_n(cx)} {_n(cy)} S{_n(cx + 0.2 * r)} {_n(cy + b)} {_n(cx + a)} {_n(cy)}" fill="none" '
            f'stroke="{_c("heading")}" stroke-width="{_n(0.16 * r)}" stroke-linecap="round"/>',
        )
    return f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}" fill="{_c(fill)}"/>' + glyph


def _shape_svg(s):
    x = _extra(s)
    if isinstance(s, Text):
        return (
            f'<text x="{_n(s.x)}" y="{_n(s.y)}" font-family="{_family(s.font)}" font-size="{_n(s.size)}" '
            f'font-weight="{s.weight}" fill="{_c(s.fill)}" text-anchor="{s.anchor}"{x}>{escape(s.text)}</text>'
        )
    if isinstance(s, Rect):
        edge = _stroke(s.stroke, s.width, s.dash) if s.stroke else ' stroke="none"'
        return f'<rect x="{_n(s.x)}" y="{_n(s.y)}" width="{_n(s.w)}" height="{_n(s.h)}" fill="{_c(s.fill)}"{edge}{x}/>'
    if isinstance(s, Circle):
        return (
            f'<circle cx="{_n(s.cx)}" cy="{_n(s.cy)}" r="{_n(s.r)}" fill="{_c(s.fill)}"'
            f"{_stroke(s.stroke, s.width, None) if s.stroke else ''}{x}/>"
        )
    if isinstance(s, Mark):
        return _mark_svg(s)
    head = f' marker-end="url(#sb-arrow-{s.stroke})"' if s.arrow else ""
    if isinstance(s, Line):
        return (
            f'<line x1="{_n(s.x1)}" y1="{_n(s.y1)}" x2="{_n(s.x2)}" y2="{_n(s.y2)}"'
            f"{_stroke(s.stroke, s.width, s.dash)}{head}{x}/>"
        )
    d = " ".join(("M" if i == 0 else "L") + f"{_n(px)} {_n(py)}" for i, (px, py) in enumerate(s.points))
    return f'<path d="{d}" fill="{_c(s.fill)}"{_stroke(s.stroke, s.width, s.dash)}{head}{x}/>'


def to_svg(scene, label, prefix=None):
    """One `<svg>` for the scene: viewBox = frame, role="img", aria-label = label. `prefix`, such as the component's
    id, starts every marker id, so that many scenes inlined in one page never share an id."""
    f = scene.frame
    heads = sorted({s.stroke for s in scene.shapes if isinstance(s, (Line, Path)) and s.arrow})
    defs = f"<defs>{''.join(_marker(c) for c in heads)}</defs>" if heads else ""
    body = "".join(_shape_svg(s) for s in scene.shapes)
    if prefix:
        defs, body = (part.replace("sb-arrow-", f"{prefix}-sb-arrow-") for part in (defs, body))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{_n(f.x)} {_n(f.y)} {_n(f.w)} {_n(f.h)}" role="img" '
        f"aria-label={quoteattr(label)}>{defs}{body}</svg>"
    )


# ---------- geometry checks ----------


def _grown(box, by):
    return Box(box.x - by, box.y - by, box.w + 2 * by, box.h + 2 * by)


class _Grid:
    """A uniform grid over boxes, so each check looks only at the boxes near a shape instead of every box: a full
    comparison matrix holds thousands of shapes. `near` gives the indexes, in order, of the boxes whose cells overlap
    the given box; the caller still tests each one exactly."""

    CELL = 64.0

    def __init__(self, boxes):
        self.cells = {}
        for i, b in enumerate(boxes):
            for key in self._keys(b):
                self.cells.setdefault(key, []).append(i)

    def _keys(self, b):
        c = self.CELL
        x0, x1 = int(b.x // c), int((b.x + max(b.w, 0)) // c)
        y0, y1 = int(b.y // c), int((b.y + max(b.h, 0)) // c)
        return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]

    def near(self, b):
        found = set()
        for key in self._keys(b):
            found.update(self.cells.get(key, ()))
        return sorted(found)


def _distance(cx, cy, p, q):
    """The distance from (cx, cy) to the segment p-q."""
    (x1, y1), (x2, y2) = p, q
    dx, dy = x2 - x1, y2 - y1
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((cx - x1) * dx + (cy - y1) * dy) / length))
    return ((x1 + t * dx - cx) ** 2 + (y1 + t * dy - cy) ** 2) ** 0.5


def _clip(p, q, box):
    """Does the segment p-q meet the closed box? Liang-Barsky."""
    t0, t1 = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for pk, qk in (
        (-dx, p[0] - box.x),
        (dx, box.x + box.w - p[0]),
        (-dy, p[1] - box.y),
        (dy, box.y + box.h - p[1]),
    ):
        if pk == 0:
            if qk < 0:
                return False
        else:
            t = qk / pk
            if pk < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 > t1:
                return False
    return True


def _inside(pt, box, tol=0.0):
    return box.x - tol <= pt[0] <= box.x + box.w + tol and box.y - tol <= pt[1] <= box.y + box.h + tol


def _shrunk(box):
    return Box(box.x + INSET, box.y + INSET, box.w - 2 * INSET, box.h - 2 * INSET)


def _segments(pts):
    return list(zip(pts, pts[1:], strict=False))


def _describe(shape):
    if isinstance(shape, Text):
        return f"text {shape.text!r}"
    name = "box" if isinstance(shape, Rect) else type(shape).__name__.lower()
    return f"{name} at ({_n(shape_box(shape).x)}, {_n(shape_box(shape).y)})"


def _last_run(pts):
    """The length of the straight run that ends at the last point, joining collinear segments."""
    pts = [pts[0]] + [p for a, p in zip(pts, pts[1:], strict=False) if p != a]  # drop repeated points
    if len(pts) < 2:
        return 0.0
    ex, ey = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
    start = pts[-2]
    for a, b in reversed(_segments(pts[:-1])):
        vx, vy = b[0] - a[0], b[1] - a[1]
        if abs(vx * ey - vy * ex) > 1e-6 * (abs(ex) + abs(ey)) * (abs(vx) + abs(vy)) or vx * ex + vy * ey <= 0:
            break
        start = a
    return ((pts[-1][0] - start[0]) ** 2 + (pts[-1][1] - start[1]) ** 2) ** 0.5


def problems(scene):
    """The geometry problems of one scene, each a sentence; empty when the scene is clean.

    Checks: text within 4 units of other text; a line or path through a box or a text it does not start or end at;
    a shape closer than 6 units to the frame; a link (a line or path with an arrowhead) running against the scene's
    direction, unless its role is "loop"; a last straight run before an arrowhead under twice the arrowhead.
    """
    out = []
    boxes = scene.boxes()
    f = scene.frame
    inner = Box(f.x + FRAME_MARGIN, f.y + FRAME_MARGIN, f.w - 2 * FRAME_MARGIN, f.h - 2 * FRAME_MARGIN)
    for shape, b in boxes:
        if isinstance(shape, (Line, Path)) and shape.arrow:
            # The arrowhead spreads half its size either side of the last point.
            ex, ey = _points(shape)[-1]
            h = ARROW / 2
            x0, y0 = min(b.x, ex - h), min(b.y, ey - h)
            b = Box(x0, y0, max(b.x + b.w, ex + h) - x0, max(b.y + b.h, ey + h) - y0)
        if b.x < inner.x or b.y < inner.y or b.x + b.w > inner.x + inner.w or b.y + b.h > inner.y + inner.h:
            out.append(f"{_describe(shape)} is closer than {FRAME_MARGIN} units to the frame or outside it")

    texts = [(s, b) for s, b in boxes if isinstance(s, Text)]
    text_index = _Grid(b for _, b in texts)
    for i, (s1, a) in enumerate(texts):
        for j in text_index.near(_grown(a, TEXT_GAP)):
            if j <= i:
                continue
            s2, b = texts[j]
            gap_x = max(a.x - (b.x + b.w), b.x - (a.x + a.w))
            gap_y = max(a.y - (b.y + b.h), b.y - (a.y + a.h))
            if max(gap_x, gap_y) < TEXT_GAP:
                out.append(f"{_describe(s1)} is within {TEXT_GAP} units of {_describe(s2)}")

    solids = [(s, b) for s, b in boxes if isinstance(s, (Text, Rect, Circle, Mark))]
    solid_index = _Grid(b for _, b in solids)
    for shape, own in boxes:
        if not isinstance(shape, (Line, Path)):
            continue
        pts = _points(shape)
        ends = (pts[0], pts[-1])
        for k in solid_index.near(_grown(own, TOUCH)):
            other, b = solids[k]
            if shape.role in BACKGROUND:
                break
            if any(_inside(e, b, TOUCH) for e in ends):
                continue
            if isinstance(other, (Circle, Mark)):
                # A series' own dot sits on one of its points; otherwise test the real circle, not its square.
                if any(_inside(p, b, TOUCH) for p in pts):
                    continue
                if any(_distance(other.cx, other.cy, p, q) < other.r - INSET for p, q in _segments(pts)):
                    out.append(f"{_describe(shape)} crosses {_describe(other)}")
                    break
                continue
            core = _shrunk(b)
            if core.w <= 0 or core.h <= 0:
                continue
            for p, q in _segments(pts):
                if not _clip(p, q, core):
                    continue
                if isinstance(other, Rect) and _inside(p, b) and _inside(q, b):
                    continue  # inside a container
                out.append(f"{_describe(shape)} crosses {_describe(other)}")
                break

        if not shape.arrow:
            continue
        if scene.direction and shape.role != "loop":
            for (x1, y1), (x2, y2) in _segments(pts):
                dx, dy = {"down": (0, 1), "right": (1, 0), "up": (0, -1), "left": (-1, 0)}[scene.direction]
                if (x2 - x1) * dx + (y2 - y1) * dy < -0.5:
                    out.append(f"{_describe(shape)} runs backward, against the layout direction ({scene.direction})")
                    break
        run = _last_run(pts)
        if run < MIN_LAST_RUN - 1e-6:
            out.append(
                f"{_describe(shape)} has a last straight run of {_n(run)} units before its arrowhead; "
                f"needs at least {MIN_LAST_RUN}"
            )
    return out
