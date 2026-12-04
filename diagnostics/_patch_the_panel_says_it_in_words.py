"""The panel says "show all" in words, and not in markdown.

The panel is plain text: it draws the items itself and does not read
the markdown the chat reads.  So the asterisks were shown as
asterisks.

Usage:
    python diagnostics/_patch_the_panel_says_it_in_words.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


def main() -> int:
    app_js = ROOT / "campus_pu" / "api" / "web" / "app.js"

    splice(
        app_js,
        '''        important.appendChild(elFrom("div", "pupa-empty",
          "...and " + (items.length - 8) + " more. Say **show all** to see " +
          "every one of them."));''',
        '''        important.appendChild(elFrom("div", "pupa-empty",
          "...and " + (items.length - 8) + " more. Say show all to see " +
          "every one of them."));''',
        "the panel says it in words",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
