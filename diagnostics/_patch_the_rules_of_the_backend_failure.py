"""Write the rule for a failure of the backend that is said.

The rule lives in ``AGENTS.md`` with the others, and the file is CRLF,
so it is patched with the bytes.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "AGENTS.md"

OLD = """    sidebar when the answer that was on its way finally arrives.
## Things that are known to be awkward
"""

NEW = """    sidebar when the answer that was on its way finally arrives.
199. **A failure of the backend is said, not filed under "check the
    sources".**  The answer carries the reason it could not be made --
    `error` and `failed` -- and the interface read **neither** of them,
    so a backend that was down, an allowance that had run out and a
    model Google had retired all came to the student as an empty bubble
    labelled "answered".  And every warning was shown under the heading
    "Check the sources", so a spent allowance read like a fault in the
    corpus -- and the student was sent to look at documents that were
    never the problem.  So the backend keeps its own notes apart from
    the warnings about the sources (`backend_notes`), the interface
    says them under their own heading, and what can be **done** about
    the failure is said above the reason: a key that is wrong or an
    allowance that is spent is fixed in the panel in the top bar, a
    network that is down is waited for, and a model that has been
    retired is changed in Settings.  A reason that is already said is
    not said again -- the same sentence twice, under the same heading,
    reads as a fault in the reply -- and an answer that was not made is
    never labelled one.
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
    raise SystemExit("the place for the rule was not found")


if __name__ == "__main__":
    main()
