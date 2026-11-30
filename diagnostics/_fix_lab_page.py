"""Fix the laboratory page after the rename.

The page was written before the cat was renamed, and one class name was
missed: the button itself.
"""

from __future__ import annotations

from pathlib import Path

path = Path(__file__).resolve().parent / "cat.html"
text = path.read_text(encoding="utf-8")
text = text.replace('class="megha ', 'class="pupa ')
path.write_text(text, encoding="utf-8")
print("remaining 'megha' in the page:", text.count("megha"))
