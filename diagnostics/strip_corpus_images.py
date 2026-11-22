"""Strip inline base64 images from the stored corpus pages.

Some university pages carry inline photographs as ``data:`` URIs.  They
are several megabytes each, they contain no text, and no question can
ever retrieve them -- they are only weight in a submission bundle.

The strip is only safe if the extracted text does not change, so this
script checks that on every page *before* writing it, and refuses to
touch a page whose text would move.  ``diagnostics/check_strip_base64.py``
runs the same check without writing anything.

Run:
    python diagnostics/strip_corpus_images.py [--apply]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from campus_pu.config import Settings
from campus_pu.corpus.loaders import load_document

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from seed_corpus import strip_inline_images  # noqa: E402


def main() -> int:
    apply = "--apply" in sys.argv
    corpus = Path(Settings.from_env().corpus_dir)

    touched = 0
    saved = 0
    for path in sorted(corpus.rglob("*.html")):
        raw = path.read_text(encoding="utf-8", errors="replace")
        stripped, count = strip_inline_images(raw)
        if not count:
            continue

        before = load_document(path).text
        temporary = path.with_suffix(".striptest.html")
        temporary.write_text(stripped, encoding="utf-8")
        after = load_document(temporary).text
        temporary.unlink()

        if before != after:
            print(f"  SKIPPED {path.name}: the extracted text would change")
            continue

        touched += 1
        saved += len(raw) - len(stripped)
        if apply:
            path.write_text(stripped, encoding="utf-8")
            print(f"  stripped {path.name} ({count} image(s))")

    verb = "stripped" if apply else "would strip"
    print(f"{verb} {touched} page(s), {saved / 1_048_576:.2f} MB")
    if not apply:
        print("re-run with --apply to write the changes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
