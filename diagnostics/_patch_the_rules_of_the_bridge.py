"""Two more rules, both learned from a picture of the panel.

* The bridge **keeps trying**, and the panel carries the bridge's own
  words about the failure: a network that is down comes back, and a
  sentence that says only "the bridge could not be started" says
  nothing about what to do next.
* A **restart that does not restart** is worse than no restart, because
  it says it worked: the pid file is a hint, and the port is the truth.

The file is CRLF and stays CRLF.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\AGENTS.md"
)

MARKER = "138. **The bridge keeps trying, and the panel says why."

OLD = """    while the conversation is going on.


## Things that are known to be awkward
"""

NEW = """    while the conversation is going on.
138. **The bridge keeps trying, and the panel says why.** A network that
    is down comes back, and a bridge that has given up is a phone that is
    never read again -- the student would have to press the button once
    more to find out that the network had come back. So the attempt is
    made again, and the pause between attempts stops growing at a
    minute. And the bridge's own words about the failure are on the
    card: "the bridge could not be started" says nothing about whether
    to wait, to press the button again, or to look at the network.
139. **A restart that does not restart is worse than no restart.** The
    pid file is a hint -- it is written by whoever started the service
    last and it is stale the moment that service dies by another road --
    and the port is the truth. So the restart asks the port who is on
    it, stops that, and then says which process is serving and when it
    started. A health check that is answered by the service that was
    meant to be replaced is a restart that lies.


## Things that are known to be awkward
"""


def main() -> int:
    raw = TARGET.read_bytes().decode("utf-8")
    if MARKER in raw:
        print("already done")
        return 0
    text = raw.replace("\r\n", "\n")
    if OLD not in text:
        raise SystemExit("the file does not contain what was expected")
    text = text.replace(OLD, NEW, 1)
    # The file is CRLF, and it stays CRLF.
    TARGET.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print("rules 138 and 139 are in AGENTS.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
