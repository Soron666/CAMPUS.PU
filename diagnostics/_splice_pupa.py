"""Splice the four-legged PUPA into the page.

The cat was redrawn as one SVG picture in profile, on four legs, and
she now walks on lanes of her own: the floor below the conversation and
the margins beside it.  This puts the new markup and the new styles in,
and leaves the rest of the files alone.

Everything is written back with CRLF, which is what these files had.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "campus_pu" / "api" / "web" / "index.html"
CSS = ROOT / "campus_pu" / "api" / "web" / "styles.css"
MARKUP = ROOT / "diagnostics" / "_pupa_markup.html"
STYLE = ROOT / "diagnostics" / "_pupa.css"


def read(path: Path) -> tuple[str, bool]:
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig" if bom else "utf-8")
    return text.replace("\r\n", "\n"), bom


def write(path: Path, text: str, bom: bool) -> None:
    out = text.replace("\n", "\r\n").encode("utf-8")
    if bom:
        out = b"\xef\xbb\xbf" + out
    path.write_bytes(out)


def cut(text: str, start: str, end: str, replacement: str, label: str) -> str:
    """Replace everything from ``start`` up to ``end`` with ``replacement``."""
    first = text.find(start)
    if first < 0:
        raise SystemExit("could not find the start of " + label)
    last = text.find(end, first)
    if last < 0:
        raise SystemExit("could not find the end of " + label)
    return text[:first] + replacement + text[last:]


# ── the markup ──────────────────────────────────────────────────

html, html_bom = read(HTML)
markup = MARKUP.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n") + "\n"
html = cut(
    html,
    "    <!-- ── PUPA ────────────────────────────────────────────── -->",
    "    <!-- ── composer ──────────────────────────────────────────── -->",
    markup + "\n",
    "the mascot markup",
)
write(HTML, html, html_bom)
print("index.html: the four-legged cat and her floor are in")

# ── the styles ──────────────────────────────────────────────────

css, css_bom = read(CSS)
style = STYLE.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n") + "\n"
css = cut(
    css,
    "/* ── PUPA ────────────────────────────────────────────────────────",
    "/* ── the commands ───────────────────────────────────────────── */",
    style + "\n",
    "the mascot styles",
)
# The old file ended with a second reduced-motion rule for the cat;
# the new block has its own, so the old one goes.
css = css.replace(
    """/* A student who has asked for less motion gets a cat that stands
 * still and still says what she has to say. */
@media (prefers-reduced-motion: reduce) {
  .pupa, .pupa * { animation: none !important; }
  .pupa-bubble { transition: opacity .12s linear; }
}
""",
    "",
)
write(CSS, css, css_bom)
print("styles.css: the four-legged cat is in")

print("done")
