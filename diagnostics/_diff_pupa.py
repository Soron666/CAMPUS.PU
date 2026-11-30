"""Compare the PUPA block in styles.css with the CSS kept in diagnostics.

The diagnostics copy is the source of truth for the new four-legged cat;
this says whether the live stylesheet has already been given it.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STYLES = ROOT / "campus_pu" / "api" / "web" / "styles.css"
DIAG = ROOT / "diagnostics" / "_pupa.css"

MARK_A = "/* \u2500\u2500 PUPA"
MARK_B = "/* \u2500\u2500 the commands \u2500"

text = STYLES.read_bytes().decode("utf-8")
diag = DIAG.read_bytes().decode("utf-8")

start = text.index(MARK_A)
end = text.index(MARK_B)
block = text[start:end].strip()

print("styles block chars:", len(block))
print("diag css chars   :", len(diag.strip()))
print("identical        :", block == diag.strip())

# Which parts of the new cat are already in the stylesheet?
marks = [
    "pupa-step-a",
    "pupa-leg-near-hind",
    "pupa-leg-far-front",
    "pupa-point",
    "pupa-hold-calculator",
    "cat-coat",
    "width: 132px",
    "height: 90px",
]
for m in marks:
    print("  styles has %-24s %s" % (m, m in block))
print("---")
for m in marks:
    print("  diag   has %-24s %s" % (m, m in diag))
