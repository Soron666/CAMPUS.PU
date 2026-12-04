"""One listener, not two.

The patch that added the refresh ran twice -- the second run found the
text of the first run still in the file, because the new text holds the
old text inside it -- and so the listener was written twice.  Two
listeners do the same work twice, and the second one opens the panel
again for no reason.

So one of them goes out of the tree.

Usage:
    python diagnostics/_patch_the_listener_is_written_once.py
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


LISTENER = '''  // When the student comes back to the tab, the cards are asked for
  // again: the ones they left behind are not the ones that are there
  // now.
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) return;
    if (!el.drawer || !el.drawer.classList.contains("open")) return;
    if (el.drawerTitle.textContent !== "What she knows about you") return;
    openPupaPanel();
  });
'''


def main() -> int:
    app_js = ROOT / "campus_pu" / "api" / "web" / "app.js"

    splice(
        app_js,
        LISTENER + "\n" + LISTENER,
        LISTENER,
        "the listener is written once",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
