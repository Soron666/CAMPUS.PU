"""A reply that reads like a reply.

Two things the student saw under every answer, and neither of them
helped:

* **The citation report.**  "1/2 citations point at a passage that
  supports the sentence (100%)" is the inside of the answering layer,
  not an answer: a student cannot act on it, and under every reply it
  read like a fault in the reply.  The numbers stay in the payload, for
  the checks and for the benchmark.

* **The name of a thing, said twice.**  The fallback quotes a passage
  and labels it -- "Your WhatsApp messages" -- and the passage itself
  begins with the same words, so the reply said the name once in the
  label and once in the quote.  A passage that begins with the name of
  the thing it is a passage of does not need it said again.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"
APPJS = ROOT / "campus_pu" / "api" / "web" / "app.js"


ANSWERER_QUOTED_OLD = '''        body = str(getattr(source, "text", "") or "").strip()
        label = getattr(source, "label", "P1")
        title = getattr(source, "title", "") or "your record"
        asked = self._asked_words(
            getattr(prepared, "question", "") or "",
            getattr(prepared, "groups", None),
        )
        return Answer(
            question=prepared.question,
            text=f"{title} [{label}]:\\n\\n{self._excerpt(body, asked, 1200)}",
'''

ANSWERER_QUOTED_NEW = '''        body = str(getattr(source, "text", "") or "").strip()
        label = getattr(source, "label", "P1")
        title = getattr(source, "title", "") or "your record"
        asked = self._asked_words(
            getattr(prepared, "question", "") or "",
            getattr(prepared, "groups", None),
        )
        # The passage often begins with the name of the thing it is a
        # passage of -- "Your WhatsApp messages" is a passage that opens
        # "Your WhatsApp messages (53 from your groups, ...)" -- and the
        # label beside it says the name already.  So the name is not
        # said twice.
        excerpt = self._excerpt(body, asked, 1200)
        if title and excerpt.startswith(title):
            excerpt = excerpt[len(title) :].lstrip(" :-:\\n")
        return Answer(
            question=prepared.question,
            text=f"{title} [{label}]:\\n\\n{excerpt}",
'''


ANSWERER_SUPPLIED_OLD = '''        label = getattr(source, "label", "P1")
        title = getattr(source, "title", "") or "your record"
        quoted = body[:1200]
        return Answer(
            question=prepared.question,
            text=f'Your {title} says [{label}]:\\n\\n{quoted}',
'''

ANSWERER_SUPPLIED_NEW = '''        label = getattr(source, "label", "P1")
        title = getattr(source, "title", "") or "your record"
        quoted = body[:1200]
        # The same rule as the other quotation: a passage that opens
        # with the name of the document does not have it said again.
        if title and quoted.startswith(title):
            quoted = quoted[len(title) :].lstrip(" :-:\\n")
        return Answer(
            question=prepared.question,
            text=f'Your {title} says [{label}]:\\n\\n{quoted}',
'''


APPJS_OLD = '''      } else if (citations.total) {
        var summary = citations.supported + "/" + citations.total +
          " citations point at a passage that supports the sentence (" +
          Math.round((citations.accuracy || 0) * 100) + "%)";
        body.appendChild(elFrom("div", "cite-summary", escapeHtml(summary)));
      }
'''

APPJS_NEW = '''      }
      // The citation report is not shown.  "1/2 citations point at a
      // passage that supports the sentence (100%)" is the inside of the
      // answering layer, not an answer: a student cannot act on it, and
      // under every reply it read like a fault in the reply.  The
      // numbers stay in the payload, for the checks and for the
      // benchmark.
'''


def splice(path: pathlib.Path, pairs: list[tuple[str, str]]) -> bool:
    """Apply the pairs to one file, or write nothing at all to it."""

    raw = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for old, new in pairs:
        if text.count(old) != 1:
            print(f"  {path.name}: the text was not found ({old[:50]!r})")
            return False
        text = text.replace(old, new, 1)
    if crlf:
        text = text.replace("\n", "\r\n")
    path.write_bytes(text.encode("utf-8"))
    print(f"  {path.name}: done")
    return True


def main() -> int:
    if "excerpt[len(title) :]" in ANSWERER.read_bytes().decode("utf-8"):
        print("already done")
        return 0
    print("a reply that reads like a reply:")
    if not splice(
        ANSWERER,
        [
            (ANSWERER_QUOTED_OLD, ANSWERER_QUOTED_NEW),
            (ANSWERER_SUPPLIED_OLD, ANSWERER_SUPPLIED_NEW),
        ],
    ):
        return 1
    if not splice(APPJS, [(APPJS_OLD, APPJS_NEW)]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
