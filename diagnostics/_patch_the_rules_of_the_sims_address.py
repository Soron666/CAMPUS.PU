"""Write the rule for the address of SIMS and for the second end-to-end test.

The rule lives in ``AGENTS.md`` with the others, and the file is CRLF,
so it is patched with the bytes.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "AGENTS.md"

OLD = """    `/corrections` and `PUT /settings/llm` ask for no sign-in, which
    is fine on this machine and is not fine on a LAN.
## Things that are known to be awkward
"""

NEW = """    `/corrections` and `PUT /settings/llm` ask for no sign-in, which
    is fine on this machine and is not fine on a LAN.
201. **The address of SIMS is a setting, not a word in the code.**  It
    was written down in the connector and in the two places that open
    a session, so a deployment that keeps its student record somewhere
    else could not say so -- and the end-to-end test of the sign-in and
    the attendance had no way to exist.  So the address is a setting
    (`CAMPUS_PU_SIMS_BASE_URL`), the default is the university's own,
    and the test points the service at a SIMS of its own making: a real
    HTTP server on a real port that only accepts the sign-in the form
    makes, with a token that has no quote in it, because the reader of
    a hidden field stops at one.  That test walks the whole road -- the
    sign-in, the read, the facts, the question, the answer -- and
    checks that the answer carries the attendance, that the source is
    the student's own record and not the university's documents, and
    that a question which is not about the student is not answered out
    of the record.  The number of records is asserted as the reader
    really makes them, because a test written to fit the answer is not
    a test.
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
