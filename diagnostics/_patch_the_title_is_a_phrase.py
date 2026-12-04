"""The command's own title is a phrase of the command.

The student asked "What you have missed" -- the title of the command,
and the wording of the chip they pressed -- and the matcher did not
recognise it, so the question went to the model and was answered as a
question about the classes they missed.

A command's title is what the student reads on the button and what the
panel sends as the question, so it is a phrase of the command.

Usage:
    python diagnostics/_patch_the_title_is_a_phrase.py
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
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


def main() -> int:
    commands = ROOT / "campus_pu" / "commands.py"

    splice(
        commands,
        """        phrases=(
            "what have i missed",
            "what have i missed so far",
            "missed",
            "what is missing",
            "what did i not submit",
            "how much have i missed",
        ),""",
        """        phrases=(
            "what have i missed",
            "what have i missed so far",
            # The title of the command is what the student reads on the
            # chip and what the panel sends as the question, so it is a
            # phrase of the command: "What you have missed" is the same
            # request as "what have I missed".
            "what you have missed",
            "what have you missed",
            "missed",
            "what is missing",
            "what did i not submit",
            "how much have i missed",
        ),""",
        "the title is a phrase",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
