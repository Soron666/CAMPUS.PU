"""Print the extracted text of a saved page, so it can be read by eye."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campus_pu.corpus.loaders import load_document  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: show_text.py <file.html> [chars]")
        limit = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
        name = sys.argv[1]
    else:
        name = sys.argv[1]
        limit = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
    path = Path(name)
    if not path.exists():
        path = Path("corpus/web") / name
    loaded = load_document(path)
    print(loaded.text[:limit])
    print()
    print(f"[chars: {len(loaded.text):,}  title: {loaded.title}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
