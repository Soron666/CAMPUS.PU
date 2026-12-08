"""Write the rule for the instructions that match the code.

The rule lives in ``AGENTS.md`` with the others, and the file is CRLF,
so it is patched with the bytes.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "AGENTS.md"

OLD = """    reads as a fault in the reply -- and an answer that was not made is
    never labelled one.
## Things that are known to be awkward
"""

NEW = """    reads as a fault in the reply -- and an answer that was not made is
    never labelled one.
200. **The instructions must say what the code does, and the versions
    must be pinned.**  The code is Gemini-only -- there is no local
    model runtime, nothing to pull, and the answers are written by
    Google -- but `requirements.txt` said that everything runs locally,
    that there is no API key and no cloud service in the default path,
    and that the whole system runs offline; the notes called the
    assistant "a local, offline assistant"; and the command that starts
    it called itself that too.  A student who read those would have
    installed it expecting to work with the network off, and the page
    would have been told that a local model was writing the answers.
    So the files say what is true: the corpus, the index, the
    embeddings and the account are on this machine and stay there, and
    the **answers** are written by Google Gemini -- with the offline
    extractive answerer quoting the passages it finds when there is no
    key.  The drift is pinned by a test, because a file that says a
    thing once can say it again by accident.  And
    `requirements.lock` pins every version that is known to work:
    fastembed and playwright move fast enough that a new release can
    break an install that was fine yesterday, so a fresh install gets
    the same thing that works here rather than the newest thing.  The
    service listens on `127.0.0.1` and on nothing else unless it is
    told otherwise, and that is pinned too: `/knowledge/upload`,
    `/corrections` and `PUT /settings/llm` ask for no sign-in, which
    is fine on this machine and is not fine on a LAN.
## Things that are known to be awkward
"""


def main() -> None:
    data = AGENTS.read_bytes()
    for eol, name in (("\r\n", "CRLF"), ("\n", "LF")):
        old = OLD.replace("\n", eol).encode("utf-8")
        new = NEW.replace("\n", eol).encode("utf-8")
        if data.count(old) == 1:
            AGENTS.write_bytes(data.replace(old, new))
            print("AGENTS.md patched (%s)" % name)
            return
        if data.count(new) == 1:
            print("the rule is already there (%s)" % name)
            return
    raise SystemExit("the place for the rule was not found")


if __name__ == "__main__":
    main()
