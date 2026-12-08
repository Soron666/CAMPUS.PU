"""Which facts does the fake SIMS's attendance page give?

The end-to-end test says "read, N records", and the number has to be
right: a test that says four when it is three is a test that has been
written to fit the answer rather than to describe it.

So the facts are printed, and the test is written against what the
reader really reads.
"""

from __future__ import annotations

import http.server
import sys
import threading
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from campus_pu.integrations.sims import SimsSession  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tests.test_the_sims_attendance_is_answered import (  # noqa: E402
    TOKEN,
    FakeSims,
)


def main() -> None:
    server = http.server.HTTPServer(("127.0.0.1", 0), FakeSims)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        session = SimsSession(
            username="241000001",
            base_url="http://127.0.0.1:%d" % server.server_port,
        )
        session.login("the-sims-password")
        facts = session.read()
        print("the facts:")
        for fact in facts:
            print("  [%s] %s" % (fact.section, fact.label))
        print("the count:", len(facts))
        print("the page errors:", session.page_errors())
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
