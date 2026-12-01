"""Two tests that have to learn the rule the phone now follows.

The phone is read for the account that **owns** it.  A phone is
somebody's own, and the messages in it are theirs -- so a store that is
asked about the phone has to say whose phone it is, and a test that
reads a phone has to say that it owns one.

Neither test is wrong about what it is checking; they were written
before the phone belonged to anybody.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

MEDIA = ROOT / "tests" / "test_media_memory.py"

MEDIA_EDITS = (
    (
        """        class _Store:
            def get_record(self, user, key):
                return records.get(key)

            def set_record(self, user, key, payload):
                records[key] = payload

            def connector_for(self, user, name):
                return None

        self.store = _Store()

        class _Link:
            media_dir = self.media

            def new_messages(self):
                return []

        self.link = _Link()

        class _User:
            id = 1

        self.user = _User()
""",
        """        class _User:
            id = 1

        self.user = _User()
        owner = self.user

        class _Store:
            def get_record(self, user, key):
                return records.get(key)

            def set_record(self, user, key, payload):
                records[key] = payload

            def connector_for(self, user, name):
                return None

            def phone_owner(self):
                # The phone is read for the account that owns it, so the
                # store has to say whose phone this is.
                return owner

        self.store = _Store()

        class _Link:
            media_dir = self.media

            def new_messages(self):
                return []

        self.link = _Link()
""",
    ),
)

PULLS = ROOT / "tests" / "test_live_pulls.py"

PULLS_EDITS = (
    (
        """    def setUp(self):
        self.store = make_store()
        self.user = make_user(self.store)

    def test_a_message_is_shown_with_the_name_of_its_group(self):
""",
        """    def setUp(self):
        self.store = make_store()
        self.user = make_user(self.store)
        # The phone belongs to the account that linked it, and the
        # messages in it are that account's.
        self.store.link_phone(self.user)

    def test_a_message_is_shown_with_the_name_of_its_group(self):
""",
    ),
)


def apply(path: pathlib.Path, edits, label: str) -> bool:
    raw = path.read_bytes().decode("utf-8")
    crlf = b"\r\n" in raw.encode("utf-8")
    text = raw.replace("\r\n", "\n")
    for old, new in edits:
        if old not in text:
            print(f"SKIPPED {label}: something was not found:")
            print("   ", old.strip().splitlines()[0][:100])
            return False
        text = text.replace(old, new, 1)
    data = text.encode("utf-8")
    if crlf:
        data = data.replace(b"\n", b"\r\n")
    path.write_bytes(data)
    print("patched", label)
    return True


def main() -> int:
    apply(MEDIA, MEDIA_EDITS, "test_media_memory.py")
    apply(PULLS, PULLS_EDITS, "test_live_pulls.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
