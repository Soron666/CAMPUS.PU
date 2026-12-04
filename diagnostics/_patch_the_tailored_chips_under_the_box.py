"""The questions the model wrote go in the row under the box.

The model writes the chips from the student's own record, but they were
being put on the welcome screen -- the one screen the student sees
once.  The row under the box is where the student is looking, and
until now it held only the commands, which are the same for everybody
and always the same.

So the questions the model wrote go there first, before the commands,
and they are the ones that change with the student's week.

Usage:
    python diagnostics/_patch_the_tailored_chips_under_the_box.py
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
    styles = ROOT / "campus_pu" / "api" / "web" / "styles.css"

    splice(
        app_js,
        '''          button.querySelector(".s-title").textContent = chip.title || "";
          button.querySelector(".s-sub").textContent = chip.sub || "";
          el.suggestions.appendChild(button);
        });
      })
      .catch(function () { /* the fixed chips stay */ });
  }''',
        '''          button.querySelector(".s-title").textContent = chip.title || "";
          button.querySelector(".s-sub").textContent = chip.sub || "";
          el.suggestions.appendChild(button);
        });
        showTheTailoredChips(chips);
      })
      .catch(function () { /* the fixed chips stay */ });
  }

  // The questions the model wrote, in the row under the box.
  //
  // That row is where the student is looking, and until now it held
  // only the commands -- the same for everybody, and always the same.
  // The model's questions are about this student's week, so they go
  // first, and the commands follow.
  function showTheTailoredChips(chips) {
    if (!el.paletteChips) return;
    var old = el.paletteChips.querySelectorAll(".tailored-chip");
    for (var i = 0; i < old.length; i++) {
      if (old[i].parentNode) old[i].parentNode.removeChild(old[i]);
    }
    var made = [];
    (chips || []).slice(0, 3).forEach(function (chip) {
      var question = chip.question || "";
      if (!question) return;
      var button = elFrom("button", "palette-chip tailored-chip", escapeHtml(chip.title || question));
      button.type = "button";
      button.title = chip.sub || question;
      button.setAttribute("data-question", question);
      button.addEventListener("click", function () {
        askForNotifications();
        send(question, false);
      });
      made.push(button);
    });
    made.reverse().forEach(function (button) {
      el.paletteChips.insertBefore(button, el.paletteChips.firstChild);
    });
  }''',
        "the row under the box",
    )

    splice(
        styles,
        '''.pupa-item .pupa-link {''',
        '''.palette-chip.tailored-chip {
  border-color: var(--accent);
  color: var(--accent-text);
  font-weight: 600;
}

.pupa-item .pupa-link {''',
        "the tailored chips are drawn apart",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
