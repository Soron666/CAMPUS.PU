"""Move the whole phone, not only its session.

The phone's home moved in with the accounts.  What was in the old place
was moved -- but only the session and the token, and the **messages the
bridge had already written** stayed behind.  So a student who had
already linked their phone saw the panel say "0 messages read" and the
groups they are in disappear, even though the phone had been read for
days.

The session, the token, the messages, the groups and the files that came
with the messages all move.  The status file does not: it is a
statement about the moment, and the bridge writes its own the moment it
starts.  The log stays where it is -- it is a record of what happened,
not part of the link.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu"
    r"\campus_pu\integrations\whatsapp_link.py"
)

MARKER = "#: What the phone carries with it when it moves."

OLD = '''    def _move_the_old_session(self) -> None:
        """Move the session to where the phone lives now.

        The phone moved in with the accounts, so that a link belongs to
        the account that made it and follows that account from one copy
        of CAMPUS.PU to the next.  A student who had already linked
        their phone must not have to scan the code again because of it,
        so what was in the old place is moved -- never copied, and never
        thrown away.
        """

        try:
            if self.legacy_root.resolve() == self.root.resolve():
                return
        except OSError:
            return
        if self.session_dir.exists():
            return  # there is already a session here
        old_session = self.legacy_root / "session"
        if not old_session.exists():
            return
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            shutil.move(str(old_session), str(self.session_dir))
            old_token = self.legacy_root / "token"
            if old_token.exists() and not self.token_file.exists():
                shutil.move(str(old_token), str(self.token_file))
        except OSError:
            pass
'''

NEW = '''    def _move_the_old_session(self) -> None:
        """Move the phone to where it lives now.

        The phone moved in with the accounts, so that a link belongs to
        the account that made it and follows that account from one copy
        of CAMPUS.PU to the next.  A student who had already linked
        their phone must not have to scan the code again because of it,
        so what was in the old place is moved -- never copied, and never
        thrown away.

        The **messages** move with it.  They are the student's own and
        they have already been read: a student whose phone had been
        linked for days saw the panel say "0 messages read" and the
        groups they are in disappear, because the backlog stayed in the
        old folder.  The status file does not move -- it is a statement
        about the moment, and the bridge writes its own the moment it
        starts.
        """

        try:
            if self.legacy_root.resolve() == self.root.resolve():
                return
        except OSError:
            return
        if not self.legacy_root.is_dir():
            return
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        for name in ("session", "token", "messages.jsonl", "groups.jsonl", "media"):
            old = self.legacy_root / name
            new = self.root / name
            if not old.exists() or new.exists():
                # What is already in the new home stays: it is the
                # newer of the two.
                continue
            try:
                shutil.move(str(old), str(new))
            except OSError:
                pass
'''


def main() -> int:
    raw = TARGET.read_bytes().decode("utf-8")
    if MARKER in raw:
        print("already done")
        return 0
    text = raw.replace("\r\n", "\n")
    if OLD not in text:
        raise SystemExit("the file does not contain what was expected")
    text = text.replace(OLD, NEW, 1)
    # The file is LF, and it stays LF.
    TARGET.write_bytes(text.encode("utf-8"))
    print("the whole phone moves now")
    return 0


if __name__ == "__main__":
    sys.exit(main())
