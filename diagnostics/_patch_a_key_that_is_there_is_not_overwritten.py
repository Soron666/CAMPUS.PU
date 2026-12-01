"""A key that is already in the shared place is not overwritten.

The key the student pasted comes with the accounts, and the shared
place already has one -- the one the service is using.  A copy that
starts later must not put an older key in its place, or the service
would start answering with a key that has been spent.
"""

from __future__ import annotations

import pathlib

LLM_SETTINGS = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\campus_pu\llm_settings.py"
)

EDITS: list[tuple[str, str]] = [
    (
        '''    stored = str(data.get("gemini_key", "") or "")
    if not stored:
        return False
    if not target.exists():
        # The old file moves as it is, with the old key beside it --
        # but the key that reads it must be the one in the new place.
        pass
''',
        '''    stored = str(data.get("gemini_key", "") or "")
    if not stored:
        return False
    if saved_key(settings):
        # The shared place already has a key, and it is the one the
        # service is using.  A copy that starts later must not put an
        # older key in its place.
        return False
''',
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]]) -> bool:
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if patch(LLM_SETTINGS, EDITS) else 1)
