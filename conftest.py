"""The test suite's own data, kept away from the student's real one.

The accounts live in one place on the machine -- the shared place -- so
a connection a student made once is a connection they keep.  That place
must never be the one the test suite writes to: a test that builds
``Settings()`` without an override gets the shared place by default, and
without this file the suite would write a test account into the real one
and change what a real student sees.

``run_tests.py`` sets the isolation in the environment before it imports
anything, and this file does the same for **pytest**, which loads
``conftest.py`` before it collects a single test.  So the isolation holds
no matter how the suite is run: ``run_tests.py``, ``pytest``, or a test
module imported on its own.

The web search is turned off for the same reason it is turned off in
``run_tests.py``: the suite must not depend on whether a search engine is
up, and a build must not reach out to the internet.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

# The open-web search is off for the test run, whatever the entry point.
os.environ.setdefault("CAMPUS_PU_WEB_SEARCH", "0")

# The student's own files (memory, profile, reminders) are kept away too.
os.environ["CAMPUS_PU_DATA_DIR"] = tempfile.mkdtemp(prefix="campus-pu-test-data-")

# The suite gets its own accounts, in a temporary directory, before any
# settings are built: the default is worked out when the settings are
# first built, so this has to happen before the first import of
# ``campus_pu.config``.  A run that already set the place keeps it.
if not os.environ.get("CAMPUS_PU_ACCOUNTS_DIR"):
    os.environ["CAMPUS_PU_ACCOUNTS_DIR"] = str(
        Path(tempfile.mkdtemp(prefix="campus-pu-test-accounts-"))
    )
