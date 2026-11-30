"""Rename the cat: Puss becomes PUPA.

Presidency University Personal Assistant.  The name is the user's
decision; this script only carries it through the code, the styles and
the words the cat says.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FILES = [
    "campus_pu/api/web/app.js",
    "campus_pu/api/web/index.html",
    "campus_pu/api/web/styles.css",
    "campus_pu/commands.py",
    "campus_pu/api/accounts.py",
    "README.md",
    "AGENTS.md",
]

#: The order matters: the longer spellings go first.
REPLACEMENTS = [
    ("Megha", "PUPA"),
    ("megha", "pupa"),
    ("Puss", "PUPA"),
    ("puss", "pupa"),
    ("Puss's", "PUPA's"),
]

for name in FILES:
    path = ROOT / name
    if not path.exists():
        print("missing:", name)
        continue
    text = path.read_text(encoding="utf-8")
    before = text
    for old, new in REPLACEMENTS:
        text = text.replace(old, new)
    if text != before:
        path.write_text(text, encoding="utf-8")
        print("renamed in", name)
    else:
        print("unchanged:", name)
