"""Let the diagnostics ask the cat what she is doing.

The cat is a local variable inside the page's closure, and a picture of
her is easier to take when the picture script can put her into a mood
and take her out of it.  So she is on the window as well, under a name
that says what it is for.
"""

from __future__ import annotations

import pathlib

APP = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web" / "app.js"

MARKER = "window.pupa = pupa;"

OLD = """      }
    }
  };

  // The clothes she wears for the weather."""

NEW = """      }
    }
  };

  // She is on the window as well, so that a picture script can put her
  // into a mood and take her out of it.  Nothing in the page reads it.
  window.pupa = pupa;

  // The clothes she wears for the weather."""


def main() -> int:
    raw = APP.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    if MARKER in text:
        print("already done")
        return 0
    if text.count(OLD) != 1:
        raise SystemExit("the end of the cat could not be found: the file has changed")
    text = text.replace(OLD, NEW, 1)
    APP.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print(f"{APP}: 1 change")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
