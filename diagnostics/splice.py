"""Splice a change into a file, and leave the rest of the file alone.

The web files -- ``index.html``, ``styles.css`` and ``app.js`` -- are
edited by *splicing*: the old block is found, and the new one is put in
its place, and nothing else moves.  That is not a style preference.
Those files are CRLF and have to stay CRLF, and rewriting a five
thousand line file to change four lines produces a diff that nobody can
read.

There used to be fifty-one splice scripts in this folder, one for each
change, and they were the reason ``diagnostics/`` held over six hundred
files.  This module is the one standing tool they were all copies of.
It holds the reading and the writing -- which keep the line endings and
the byte order mark -- and the three ways a block is changed: replaced,
cut out, and swapped.

From the command line::

    python diagnostics/splice.py campus_pu/api/web/app.js \\
        --old old.txt --new new.txt --marker "// the marker"

    python diagnostics/splice.py campus_pu/api/web/index.html --cut \\
        --start start.txt --end end.txt --new block.txt

The anchor files hold the exact text.  One trailing newline is dropped
from each of them, because that is what a text editor adds and nobody
means it.

**Every backslash in a splice is built with ``chr(92)``**, and this
module exports it as ``B``.  The tool that writes the file turns a pair
of backslashes into one, and a lost escape in the reminder form is a
very small bug to find.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

#: A single backslash, built rather than written.
B = chr(92)

ROOT = Path(__file__).resolve().parent.parent


def read(path: Path | str) -> tuple[str, bool, bool]:
    """Read a file as text, and say what it was like.

    The line endings are normalised to a newline, so that an anchor
    written with a newline matches a file that has CRLF on disk.  The
    endings that were found are handed back, so that :func:`write` can
    put them back.

    Returns ``(text, had_a_byte_order_mark, had_crlf)``.
    """

    raw = Path(path).read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig" if bom else "utf-8")
    return text.replace("\r\n", "\n"), bom, b"\r\n" in raw


def write(path: Path | str, text: str, bom: bool = False, crlf: bool = False) -> None:
    """Write text back with the line endings and the mark it had."""

    out = text.replace("\n", "\r\n") if crlf else text
    data = out.encode("utf-8")
    if bom:
        data = b"\xef\xbb\xbf" + data
    Path(path).write_bytes(data)


def replace(text: str, old: str, new: str, label: str = "the block") -> str:
    """Replace ``old`` with ``new``, and only if it is there exactly once.

    A file that has moved is an error rather than a silent double
    insert, so an anchor that is missing -- or that is found twice --
    stops the splice.
    """

    count = text.count(old)
    if count != 1:
        raise SystemExit("could not find %s (found it %d times)" % (label, count))
    return text.replace(old, new, 1)


def swap(text: str, old: str, new: str, label: str = "the block") -> str:
    """Replace the first ``old`` with ``new``, tolerating a change already made.

    If ``old`` is not there but ``new`` is, the change has been made
    before and the text is returned as it is.  If neither is there, the
    anchor has moved and the splice stops.
    """

    if old not in text:
        if new in text:
            return text
        raise SystemExit("could not find " + label)
    return text.replace(old, new, 1)


def cut(text: str, start: str, end: str, replacement: str, label: str = "the block") -> str:
    """Replace everything from ``start`` up to ``end`` with ``replacement``.

    The ``end`` anchor is kept: it is the marker that says where the
    next piece begins.
    """

    first = text.find(start)
    if first < 0:
        raise SystemExit("could not find the start of " + label)
    last = text.find(end, first)
    if last < 0:
        raise SystemExit("could not find the end of " + label)
    return text[:first] + replacement + text[last:]


def patch(
    path: Path | str,
    old: str,
    new: str,
    marker: str | None = None,
    label: str = "the block",
) -> bool:
    """Splice ``old`` into ``new`` in ``path``, once, and loudly.

    When ``marker`` is given and is already in the file, the change has
    been made before: the file is left alone and ``False`` is returned.
    Otherwise the anchor has to be found exactly once, or the splice
    stops with the file untouched.

    Returns whether the file was changed.
    """

    path = Path(path)
    text, bom, crlf = read(path)
    if marker and marker in text:
        return False
    write(path, replace(text, old, new, label), bom, crlf)
    return True


def _block(path: str) -> str:
    """The text of a file holding an anchor, with one trailing newline dropped."""

    text = Path(path).read_bytes().decode("utf-8").replace("\r\n", "\n")
    if text.endswith("\n"):
        text = text[:-1]
    return text


def main(argv: list[str] | None = None) -> int:
    """Splice a change into a file, from the command line."""

    parser = argparse.ArgumentParser(
        description="Splice a change into a file, and leave the rest of it alone.",
    )
    parser.add_argument("target", help="the file to change")
    parser.add_argument("--old", help="a file holding the block to replace")
    parser.add_argument("--new", help="a file holding the block to put in its place")
    parser.add_argument(
        "--cut",
        action="store_true",
        help="replace everything from --start up to --end, instead of one block",
    )
    parser.add_argument("--start", help="a file holding the anchor where the block begins")
    parser.add_argument("--end", help="a file holding the anchor where the block ends")
    parser.add_argument(
        "--marker",
        help="text that is only there once the change has been made",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="say what would happen, and change nothing",
    )
    args = parser.parse_args(argv)

    target = Path(args.target)
    text, bom, crlf = read(target)

    if args.marker and args.marker in text:
        print("%s: already done" % target.name)
        return 0

    try:
        if args.cut:
            changed = cut(
                text,
                _block(args.start),
                _block(args.end),
                _block(args.new),
                "the block",
            )
        else:
            changed = replace(text, _block(args.old), _block(args.new), "the block")
    except SystemExit as stop:
        print(str(stop), file=sys.stderr)
        return 1

    if args.dry_run:
        print(
            "%s: %d characters would change" % (target.name, len(changed) - len(text))
        )
        return 0

    write(target, changed, bom, crlf)
    print("%s: the block is in" % target.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
