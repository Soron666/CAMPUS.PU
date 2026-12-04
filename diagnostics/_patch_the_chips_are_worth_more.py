"""The chips under the box must be worth more than the commands already there.

The model was told the commands, and answered with three of their names
-- "Messages", "What matters", "Classrooms" -- so the row under the box
showed "Classrooms" twice, and the three chips the model wrote were
worth less than the commands they repeated.

So two things are done:

* the model is told that the chips are **not** the commands -- the
  commands are already on the screen -- and that the chips are about
  this student's own work, their own groups and what is waiting for
  them;
* a chip whose label is already in the row is left out, so that nothing
  is said twice.

Usage:
    python diagnostics/_patch_the_chips_are_worth_more.py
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
    tailor = ROOT / "campus_pu" / "tailor.py"
    app_js = ROOT / "campus_pu" / "api" / "web" / "app.js"

    splice(
        tailor,
        '''    prompt = (
        "Here is what is true about this student right now:\\n"
        f"{context}\\n\\n"
        "These are the commands the assistant can run:\\n"
        f"{the_commands()}\\n\\n"
        "Write the questions this student would usefully ask next."
    )''',
        '''    prompt = (
        "Here is what is true about this student right now:\\n"
        f"{context}\\n\\n"
        "These are the commands the assistant can run:\\n"
        f"{the_commands()}\\n\\n"
        "Write the questions this student would usefully ask next.\\n\\n"
        "They are usually NOT one of the commands above: the commands are "
        "already on the screen, and a chip that repeats one is worth "
        "nothing. They are about this student's own work, their own groups "
        "and what is waiting for them."
    )''',
        "the chips are not the commands",
    )

    splice(
        app_js,
        '''    var made = [];
    (chips || []).slice(0, 3).forEach(function (chip) {
      var question = chip.question || "";
      if (!question) return;
      var button = elFrom("button", "palette-chip tailored-chip", escapeHtml(chip.title || question));''',
        '''    // The commands are already in this row, so a chip that repeats one
    // is worth nothing: it says the same thing twice.
    var known = {};
    (state.commands || []).forEach(function (command) {
      known[String(command.button || "").toLowerCase()] = true;
    });
    var made = [];
    (chips || []).slice(0, 5).forEach(function (chip) {
      var question = chip.question || "";
      if (!question) return;
      var label = chip.title || question;
      if (known[String(label).toLowerCase()]) return;
      var button = elFrom("button", "palette-chip tailored-chip", escapeHtml(label));''',
        "a chip that repeats a command is left out",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
