"""Census of class tokens in the saved web corpus.

The nav-menu noise that leaks into answers comes from containers the HTML
loader does not know about (the tag is a plain ``div``, not ``nav``).  This
script lists every class token that *looks* like furniture, with the tag it
sits on and a sample of the text inside it, so the skip rule can be written
from evidence instead of from a guess.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path

INTEREST = re.compile(
    r"(^|[-_])(nav|navbar|navigation|menu|submenu|breadcrumb|breadcrumbs|"
    r"pagination|pager|tabs?|footer|sidebar|header|menu)([-_]|$)",
    re.IGNORECASE,
)

TAG_RE = re.compile(r"<([a-zA-Z0-9]+)([^>]*)>")
CLASS_RE = re.compile(r"""class\s*=\s*["']([^"']*)["']""", re.IGNORECASE)
TEXT_RE = re.compile(r"<[^>]+>")


class Census(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, str, list[str]]] = []
        self.found: dict[str, dict] = {}

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = attr.get("class") or ""
        tokens = classes.split()
        self.stack.append((tag, classes, tokens))

    def handle_endtag(self, tag):
        if self.stack:
            self.stack.pop()

    def handle_data(self, data):
        text = data.strip()
        if not text or not self.stack:
            return
        tag, _classes, tokens = self.stack[-1]
        for token in tokens:
            if not INTEREST.search(token):
                continue
            key = f"{tag}.{token}"
            rec = self.found.setdefault(
                key, {"tag": tag, "token": token, "texts": [], "files": set(), "count": 0}
            )
            rec["count"] += 1
            if len(rec["texts"]) < 6:
                rec["texts"].append(text[:110])

    def close_all(self):
        while self.stack:
            self.stack.pop()


def main() -> int:
    root = Path("corpus/web")
    files = sorted(root.glob("*.html"))
    if not files:
        print("no html files under corpus/web")
        return 1

    all_found: dict[str, dict] = {}
    for path in files:
        src = path.read_text(encoding="utf-8", errors="replace")
        parser = Census()
        try:
            parser.feed(src)
            parser.close()
        except Exception:
            continue
        for key, rec in parser.found.items():
            agg = all_found.setdefault(key, {**rec, "files": set()})
            agg["count"] += rec["count"]
            agg["files"].add(path.name)
            for t in rec["texts"]:
                if t not in agg["texts"] and len(agg["texts"]) < 8:
                    agg["texts"].append(t)

    print(f"{len(files)} html files scanned\n")
    for key in sorted(all_found, key=lambda k: -all_found[k]["count"]):
        rec = all_found[key]
        print(f"--- {key}  (x{rec['count']}, {len(rec['files'])} files)")
        for t in rec["texts"][:6]:
            print(f"      {t}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
