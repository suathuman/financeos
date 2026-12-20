"""Design tokens of every FinanceOS surface (ADR-0093): static page, dashboard, docs site and charts.

One source so the three front ends cannot drift: colours, type, chart palette and the embedded fonts.
Fonts: Source Serif 4 (headings) and Source Sans 3 (text, interface, charts), SIL Open Font License 1.1
(`assets/fonts/OFL.txt`); latin and greek subsets, since the pages write alpha, gamma, theta, rho, sigma, phi
and Delta inline. Chart colours are the validated categorical order (dataviz palette; at most three series).
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"

# --- colour -----------------------------------------------------------------------------------------------
PAPER = "#ffffff"  # page and chart surface
GROUND = "#f4f6f9"  # figure panels, sidebar
INK = "#14213d"  # headings and body text
INK_2 = "#4f5f78"  # secondary text, axis labels (WCAG contrast 6.5:1 on PAPER, tested)
LINE = "#dbe2ea"  # rules, panel borders
GRID = "#e8edf3"  # chart grid
ACCENT = "#1f6fc9"  # links, focus (5.0:1 on PAPER; the chart blue is 4.1:1, too low for small text)
CAUTION = "#8a5300"  # exploratory / caveat label text (always with words, never colour alone)
CAUTION_BG = "#fff5e3"

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"  # chart series, fixed order
SERIES = (BLUE, ORANGE, AQUA)
SEQ_BLUE = [[0.0, "#f4f8fd"], [0.25, "#cfe1f7"], [0.5, "#8fbbee"], [0.75, "#4d93e4"], [1.0, "#174f91"]]

# --- type -------------------------------------------------------------------------------------------------
SANS = "Source Sans 3"
SERIF = "Source Serif 4"
SANS_STACK = f"'{SANS}', 'Segoe UI', system-ui, -apple-system, Helvetica, Arial, sans-serif"
SERIF_STACK = f"'{SERIF}', Georgia, 'Times New Roman', serif"
# quoted: a bare family name ending in a digit is invalid CSS and the whole list would be dropped
# the second name is the family the dashboard registers (Streamlit font families carry no spaces)
CHART_FONT = f"'{SANS}', {SANS.replace(' ', '')}, 'Segoe UI', system-ui, Helvetica, Arial, sans-serif"

# unicode ranges of the fontsource subsets (their unicode.json)
LATIN = (
    "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,"
    "U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD"
)
GREEK = "U+0370-0377,U+037A-037F,U+0384-038A,U+038C,U+038E-03A1,U+03A3-03FF"


@dataclass(frozen=True)
class FontFace:
    family: str
    file: str
    style: str
    weight: str
    unicode_range: str

    @property
    def path(self) -> Path:
        return FONT_DIR / self.file


FONT_FACES = (
    FontFace(SERIF, "source-serif-4-latin-wght-normal.woff2", "normal", "200 900", LATIN),
    FontFace(SERIF, "source-serif-4-greek-wght-normal.woff2", "normal", "200 900", GREEK),
    FontFace(SANS, "source-sans-3-latin-wght-normal.woff2", "normal", "200 900", LATIN),
    FontFace(SANS, "source-sans-3-latin-wght-italic.woff2", "italic", "200 900", LATIN),
    FontFace(SANS, "source-sans-3-greek-wght-normal.woff2", "normal", "200 900", GREEK),
)


def font_face_css(url_prefix: str | None = None) -> str:
    """@font-face rules. url_prefix None embeds every file as base64 (self-contained static page); otherwise
    `url_prefix + file` (served copies, e.g. the docs site)."""
    out = []
    for f in FONT_FACES:
        if url_prefix is None:
            src = "data:font/woff2;base64," + base64.b64encode(f.path.read_bytes()).decode("ascii")
        else:
            src = url_prefix + f.file
        out.append(
            f"@font-face{{font-family:'{f.family}';src:url({src}) format('woff2');font-style:{f.style};"
            f"font-weight:{f.weight};font-display:swap;unicode-range:{f.unicode_range}}}"
        )
    return "\n".join(out)


def css_variables() -> str:
    """The colour and type tokens as CSS custom properties."""
    tokens = {
        "paper": PAPER,
        "ground": GROUND,
        "ink": INK,
        "ink2": INK_2,
        "line": LINE,
        "accent": ACCENT,
        "caution": CAUTION,
        "caution-bg": CAUTION_BG,
        "blue": BLUE,
        "orange": ORANGE,
        "aqua": AQUA,
        "sans": SANS_STACK,
        "serif": SERIF_STACK,
    }
    return ":root{" + ";".join(f"--{k}:{v}" for k, v in tokens.items()) + "}"
