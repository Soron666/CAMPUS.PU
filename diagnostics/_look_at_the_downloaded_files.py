"""What are the files that came down from the phone?

The bridge keeps the files that arrive with the messages.  This prints
what each one is -- its first bytes, so that a PDF is told from a
picture -- and what the media reader makes of it, so that a file the
reader cannot read is seen rather than guessed at.

Usage:
    python diagnostics/_look_at_the_downloaded_files.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

MEDIA = pathlib.Path(
    r"C:\Users\Rasel-HR\AppData\Local\CAMPUS.PU\phone\media"
)


def main() -> int:
    from campus_pu.integrations import media as media_api

    if not MEDIA.exists():
        print("there is no media folder")
        return 1
    files = sorted(MEDIA.iterdir())
    print(f"files: {len(files)}")
    for path in files:
        head = path.read_bytes()[:8]
        print("=" * 60)
        print(path.name, path.stat().st_size, "bytes")
        print("  first bytes:", head)
        kind = media_api.media_kind(path.name)
        print("  the reader thinks:", kind)
        try:
            document = media_api.read_media(path, max_chars=400)
        except Exception as error:  # noqa: BLE001 - reported, not raised
            print("  the reader could not read it:", error)
            continue
        print("  the reader says:", getattr(document, "text", "")[:300].replace("\n", " "))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
