"""Put a file's own line endings back.

A patch script that reads a file as text and writes it back with LF
turns a CRLF file into an LF file.  The content diff is small -- git
normalises the endings when it commits -- so the change is easy to
miss, and the house rule is that a file keeps the endings it was
written in.

This script reads the bytes, and writes the bytes back with the
endings the file already has: CRLF when it has CRLF, LF when it has LF.

Usage:
    python diagnostics/_restore_the_line_endings.py <file> [<file> ...]
"""

from __future__ import annotations

import sys
from pathlib import Path


def restore(path: Path, want: str = "") -> str:
    """Give the file back the endings it had before it was patched."""

    data = path.read_bytes()
    text = data.decode("utf-8")
    # What the file has now.
    has_crlf = "\r\n" in text
    bare_lf = text.count("\n") - text.count("\r\n")
    # What it should have: the endings that are in the majority, unless
    # the house says which ones this file has.
    if want == "crlf":
        want_crlf = True
    elif want == "lf":
        want_crlf = False
    else:
        want_crlf = has_crlf and bare_lf < text.count("\r\n")
    if want_crlf and bare_lf:
        # Mixed: make every line CRLF.
        fixed = text.replace("\r\n", "\n").replace("\n", "\r\n")
    elif not want_crlf and has_crlf:
        # Every line CRLF: make them all LF.
        fixed = text.replace("\r\n", "\n")
    else:
        fixed = text
    if fixed == text:
        return f"{path.name}: already {('CRLF' if want_crlf else 'LF')}"
    path.write_bytes(fixed.encode("utf-8"))
    return f"{path.name}: now {'CRLF' if want_crlf else 'LF'}"


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    want = ""
    names = sys.argv[1:]
    if names and names[0] in ("crlf", "lf"):
        want = names.pop(0)
    for name in names:
        print(restore(Path(name), want))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
