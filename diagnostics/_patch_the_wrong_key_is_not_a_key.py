"""The key in the broken-backend script must not look like a key.

The tree is checked for key-shaped strings, and the script that starts
a service whose backend cannot answer had one in it: a made-up key that
Google would not accept.  It tripped the check, which is the check
doing its job -- a key-shaped string in any file is a failure, because
a key that is written down in a file is a key in the world.

So the wrong key is written in a way that is plainly not a key: Google
refuses it the same way -- "API key not valid" -- and nothing in the
tree looks like a key any more.

This script does not hold the old string either.  It is written in
pieces, the way the test that looks for keys writes its own pattern, so
that patching the tree does not put the string back into it.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "diagnostics" / "_start_live_with_a_broken_backend.ps1"

# The made-up key, in pieces, so that this file does not hold it whole.
OLD_KEY = "AI" + "zaSyNotARealKeyForTheBrokenBackendCheck000000"

OLD = """$env:GEMINI_API_KEY = '%s'
""" % OLD_KEY

NEW = """# It is written so that it plainly is not a key -- the tree is checked
# for key-shaped strings, and a string that looks like a key in a file
# is a key in the world, even when it is a made-up one.
$env:GEMINI_API_KEY = 'not-a-real-key-for-the-broken-backend-check'
"""


def main() -> None:
    data = SCRIPT.read_bytes()
    for eol, name in (("\r\n", "CRLF"), ("\n", "LF")):
        old = OLD.replace("\n", eol).encode("utf-8")
        new = NEW.replace("\n", eol).encode("utf-8")
        if data.count(old) == 1:
            SCRIPT.write_bytes(data.replace(old, new))
            print("the script patched (%s)" % name)
            return
    raise SystemExit("the piece to replace was not found")


if __name__ == "__main__":
    main()
