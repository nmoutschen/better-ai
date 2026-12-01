"""Brand themes: the colours and fonts of every skill's pages and of show-better's drawings.

A theme is one JSON file. A project's `.better/theme.json`, in the nearest folder at or above the working directory that
holds `.better/` or `.git`, wins over the user's own theme: `~/.better/theme.json`, else
`$XDG_CONFIG_HOME/better-ai/theme.json` (`~/.config/better-ai/theme.json` when XDG_CONFIG_HOME is not set). With none of
them, the theme is n14n, the values of page.css and DESIGN.md.

    {"colours": {"background": "#FFFFFF", ... every role in ROLES ...},
     "fonts": {"sans": {"family": "Acme Sans", "regular": "fonts/AcmeSans-Regular.ttf",
                        "bold": "fonts/AcmeSans-Bold.ttf", "url": "https://fonts.example.com/acme.css"}}}

Every colour role is required, as #RRGGBB. `fonts` is optional, and so is each of `sans` and `serif`: a role the theme
leaves out keeps n14n's font. A font gives its family, a regular (400) and a bold (700) file, relative to the theme
file's folder, and optionally `url`, a style sheet that loads the font, which an exported canvas links: an export never
carries a font file. A theme that is not valid is refused, naming the file and the field; nothing is drawn with half
of it. A pair of colours below 4.5:1 is reported (`contrast`), never changed.

A command reads the theme once (`active`): a page already served shows a changed theme when it is served again.
"""

from __future__ import annotations

import html
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..paths import Refused
from . import fonts as _fonts

ROLES = (
    "background",
    "surface",
    "field",
    "primary",
    "on-primary",
    "ink",
    "heading",
    "muted",
    "highlight",
    "highlight-text",
    "done",
    "done-fill",
    "border",
    "rule",
    "error",
    "series-1",
    "series-2",
    "series-3",
    "series-4",
)
N14N = {
    "background": "#FFFCF7",
    "surface": "#F2EDE5",
    "field": "#FFFFFF",
    "primary": "#5C4033",
    "on-primary": "#FFFCF7",
    "ink": "#33302B",
    "heading": "#1C1A17",
    "muted": "#78736B",
    "highlight": "#E8725C",
    "highlight-text": "#AA5141",
    "done": "#66795A",
    "done-fill": "#6B7F5E",
    "border": "#C4B69C",
    "rule": "#DDD6CA",
    "error": "#9A3B2A",
    "series-1": "#5C4033",
    "series-2": "#66795A",
    "series-3": "#C4B69C",
    "series-4": "#F2EDE5",
}
# The colour roles page.css defines as variables; the series are show-better's only.
CSS_ROLES = tuple(r for r in ROLES if not r.startswith("series-"))
FONT_ROLES = ("sans", "serif")
WEIGHTS = (400, 700)
N14N_FAMILIES = {"sans": "Space Grotesk", "serif": "Libre Baskerville"}
FALLBACKS = {"sans": "-apple-system, sans-serif", "serif": "Georgia, serif"}
# What n14n's fonts load from, as Google Fonts asks for each family.
N14N_FAMILY_QUERY = {
    "serif": "family=Libre+Baskerville:ital,wght@0,400;0,700;1,400",
    "sans": "family=Space+Grotesk:wght@400;500;700",
}
GOOGLE = "https://fonts.googleapis.com/css2?{}&display=swap"
FONT_TYPES = {b"wOFF": ("font/woff", "woff"), b"OTTO": ("font/otf", "opentype")}
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
FAMILY = re.compile(r"^[A-Za-z0-9 _-]+$")
# The text and fill pairs DESIGN.md allows, as (text, background): each must reach 4.5:1.
PAIRS = (
    ("ink", "background"),
    ("ink", "surface"),
    ("ink", "field"),
    ("heading", "background"),
    ("heading", "surface"),
    ("heading", "highlight"),
    ("heading", "border"),
    ("muted", "background"),
    ("muted", "field"),
    ("primary", "background"),
    ("primary", "surface"),
    ("primary", "field"),
    ("on-primary", "primary"),
    ("on-primary", "ink"),
    ("highlight-text", "background"),
    ("highlight-text", "surface"),
    ("done", "background"),
    ("on-primary", "done"),
    ("error", "background"),
    ("error", "surface"),
    ("on-primary", "error"),
    ("on-primary", "highlight-text"),
    ("on-primary", "series-1"),
    ("on-primary", "series-2"),
    ("heading", "series-3"),
    ("ink", "series-4"),
)
MINIMUM = 4.5


@dataclass(frozen=True)
class Font:
    family: str
    files: dict[int, Path]  # weight to file
    widths: dict[int, tuple[float, ...]]  # weight to advance widths of printable ASCII, in em
    url: str | None = None


@dataclass(frozen=True)
class Theme:
    path: Path | None  # None: n14n
    colours: dict[str, str]
    fonts: dict[str, Font] = field(default_factory=dict)  # only the roles the theme sets

    def family(self, role: str) -> str:
        """The font stack of a role as an SVG attribute writes it, as show-better's FONTS did for n14n."""
        name = self.fonts[role].family if role in self.fonts else N14N_FAMILIES[role]
        return f"{name}, sans-serif" if role == "sans" else f"{name}, Georgia, serif"

    def css_family(self, role: str) -> str:
        return f"'{self.fonts[role].family}', {FALLBACKS[role]}"

    def widths(self, role: str, weight: int) -> tuple[float, ...] | None:
        """The theme font's advance widths, or None for n14n's font, whose table is show-better's own."""
        font = self.fonts.get(role)
        return font.widths[700 if weight >= 550 else 400] if font else None


def default() -> Theme:
    return Theme(None, dict(N14N))


# ---------------------------------------------------------------- finding and reading the file


def project_root(start: Path) -> Path | None:
    """The nearest folder at or above `start` that holds `.better/` or `.git`."""
    for folder in (start, *start.parents):
        if (folder / ".better").is_dir() or (folder / ".git").exists():
            return folder
    return None


def user_paths(environ: dict[str, str]) -> list[Path]:
    """Where the user's own theme may be, first match wins: ~/.better/theme.json, then the XDG config folder's."""
    home = environ.get("HOME")
    base = environ.get("XDG_CONFIG_HOME") or (str(Path(home) / ".config") if home else None)
    out = [Path(home) / ".better" / "theme.json"] if home else []
    return out + ([Path(base) / "better-ai" / "theme.json"] if base else [])


def locate(cwd: Path, environ: dict[str, str]) -> Path | None:
    """The theme file that applies in `cwd`: the project's, else the user's, else None (n14n)."""
    root = project_root(Path(cwd).resolve())
    if root is not None and (root / ".better" / "theme.json").is_file():
        return root / ".better" / "theme.json"
    return next((path for path in user_paths(environ) if path.is_file()), None)


def _refuse(path: Path, where: str, reason: str) -> Refused:
    return Refused(f"{path}: {where}: {reason}. Fix the theme file, or move it away to use n14n")


def load(path: Path) -> Theme:
    """The theme in `path`, or Refused naming the file and the field."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise _refuse(path, "file", f"cannot be read ({error.strerror or type(error).__name__})") from None
    except (ValueError, UnicodeDecodeError) as error:
        raise _refuse(path, "file", f"is not valid JSON ({error})") from None
    if not isinstance(data, dict):
        raise _refuse(path, "file", "must hold one JSON object")
    for key in data:
        if key not in ("colours", "fonts"):
            raise _refuse(path, key, "is not a theme key; the keys are colours and fonts")
    colours = data.get("colours")
    if not isinstance(colours, dict):
        raise _refuse(path, "colours", "is required: an object with every colour role")
    for key in colours:
        if key not in ROLES:
            raise _refuse(path, f"colours.{key}", "is not a colour role; the roles are " + ", ".join(ROLES))
    for role in ROLES:
        if role not in colours:
            raise _refuse(path, f"colours.{role}", "is missing; a theme gives every colour role")
        value = colours[role]
        if not isinstance(value, str) or not HEX.match(value):
            raise _refuse(path, f"colours.{role}", f"must be a colour written #RRGGBB, not {json.dumps(value)}")
    loaded = {}
    given = data.get("fonts", {})
    if not isinstance(given, dict):
        raise _refuse(path, "fonts", "must be an object with sans, serif or both")
    for role, spec in given.items():
        where = f"fonts.{role}"
        if role not in FONT_ROLES:
            raise _refuse(path, where, "is not a font role; the roles are sans and serif")
        loaded[role] = _font(path, where, spec)
    return Theme(path, {role: colours[role].upper() for role in ROLES}, loaded)


def _font(path: Path, where: str, spec: Any) -> Font:
    if not isinstance(spec, dict):
        raise _refuse(path, where, "must be an object with family, regular, bold and optionally url")
    for key in spec:
        if key not in ("family", "regular", "bold", "url"):
            raise _refuse(path, f"{where}.{key}", "is not a font key; the keys are family, regular, bold and url")
    family = spec.get("family")
    if not isinstance(family, str) or not FAMILY.match(family):
        raise _refuse(path, f"{where}.family", "must be a family name of letters, digits, spaces, - and _")
    url = spec.get("url")
    if url is not None and (not isinstance(url, str) or not url.startswith("https://") or re.search(r"[\s\"'<>]", url)):
        raise _refuse(path, f"{where}.url", "must be an https:// address of a style sheet")
    files, widths = {}, {}
    for weight, key in zip(WEIGHTS, ("regular", "bold"), strict=True):
        name = spec.get(key)
        if not isinstance(name, str) or not name:
            raise _refuse(path, f"{where}.{key}", "is required: the path of the font file, from the theme's folder")
        file = (path.parent / name).resolve()
        if not file.is_file():
            raise _refuse(path, f"{where}.{key}", f"{file} does not exist")
        try:
            widths[weight] = _fonts.advances(file)
        except _fonts.FontError as error:
            raise _refuse(path, f"{where}.{key}", f"{file} {error}") from None
        files[weight] = file
    return Font(family, files, widths, url)


# ---------------------------------------------------------------- the theme of this command

_ACTIVE: list[Theme] = []


def active() -> Theme:
    """The theme that applies where the command runs, read once per command; Refused when it is not valid."""
    if not _ACTIVE:
        path = locate(Path.cwd(), dict(os.environ))
        _ACTIVE.append(load(path) if path else default())
    return _ACTIVE[0]


def set_active(theme: Theme | None) -> None:
    """Use this theme from now on; None reads the file again at the next `active()`."""
    _ACTIVE.clear()
    if theme is not None:
        _ACTIVE.append(theme)


# ---------------------------------------------------------------- what pages get


def font_path(role: str, weight: int) -> str:
    return f"/theme/fonts/{role}-{weight}"


def font_routes(theme: Theme) -> dict[str, tuple[Path, str]]:
    """URL path to (file, content type) for each theme font file the live page loads."""
    out = {}
    for role, font in theme.fonts.items():
        for weight, file in font.files.items():
            out[font_path(role, weight)] = (file, _font_type(file)[0])
    return out


def _font_type(file: Path) -> tuple[str, str]:
    with open(file, "rb") as handle:
        head = handle.read(4)
    return FONT_TYPES.get(head, ("font/ttf", "truetype"))


def css(theme: Theme, served: bool) -> str:
    """The style sheet that follows page.css: every colour role and the fonts. Empty for n14n. `served`: the live
    page, which loads the font files from /theme/fonts/; otherwise a file that opens on its own, which names the fonts
    only."""
    if theme.path is None:
        return ""
    lines = [":root {"]
    lines += [f"  --{role}:{theme.colours[role]};" for role in CSS_ROLES]
    lines += [f"  --{role}:{theme.css_family(role)};" for role in FONT_ROLES if role in theme.fonts]
    lines.append("  --saya:none;")
    lines.append("}")
    if served:
        for role, font in theme.fonts.items():
            for weight, file in font.files.items():
                lines.append(
                    f'@font-face {{ font-family:"{font.family}"; font-weight:{weight}; font-style:normal; '
                    f'src:url("{font_path(role, weight)}") format("{_font_type(file)[1]}"); }}'
                )
    return "\n".join(lines) + "\n"


def font_links(theme: Theme, served: bool) -> list[str]:
    """The style sheets that load the fonts: n14n's Google Fonts for the roles still n14n's, then each theme font's
    url, where the live page does not load its files itself."""
    n14n = [N14N_FAMILY_QUERY[role] for role in ("serif", "sans") if role not in theme.fonts]
    links = [GOOGLE.format("&".join(n14n))] if n14n else []
    if not served:
        links += [font.url for font in theme.fonts.values() if font.url]
    return links


def link_tags(theme: Theme, served: bool, attributes: str = "") -> str:
    return "\n".join(
        f'<link href="{html.escape(url)}" rel="stylesheet"{attributes}>' for url in font_links(theme, served)
    )


# ---------------------------------------------------------------- contrast


def _luminance(value: str) -> float:
    channels = [int(value[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a: str, b: str) -> float:
    light, dark = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def contrast(theme: Theme) -> list[str]:
    """One line per pair of PAIRS below 4.5:1, as `<text> on <background>: 3.2:1, needs 4.5:1`."""
    out = []
    for text, back in PAIRS:
        value = ratio(theme.colours[text], theme.colours[back])
        if value < MINIMUM:
            out.append(f"{text} on {back}: {value:.1f}:1, needs {MINIMUM}:1")
    return out


def report(theme: Theme, err) -> None:
    """Print the contrast lines, each as a warning, with `err`."""
    for line in contrast(theme):
        err(f"warning: theme {theme.path}: {line}")
