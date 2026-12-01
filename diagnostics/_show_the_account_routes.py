"""The routes of the account API, and the connectors it knows about."""

from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

text = (ROOT / "campus_pu" / "api" / "accounts.py").read_text(encoding="utf-8")
index = text.find("APIRouter")
print(text[max(0, index - 200):index + 300])
print("--- the routes ---")
for match in re.finditer(r'@router\.(get|post|delete|put)\("([^"]+)"', text):
    print(match.group(1), match.group(2))
