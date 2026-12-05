"""The reason a read failed is said, in the reader's own words.

A student whose SIMS sign-in failed was told "SIMS signed in, but no
record could be read from it" -- about a sign-in that never happened.
The reason was written into a note, and the note was thrown away by
the next reading that took notes: the queue is shared, and a reason
that sits in it belongs to whoever collects it next.

So the reason travels with the reading itself, and the answer says it:
"SIMS did not accept that username and password" is a thing the
student can act on; "SIMS signed in, but no record could be read" is
not.

    C:\\Python314\\python.exe diagnostics\\_patch_the_reason_is_not_thrown_away.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def splice(path: pathlib.Path, old: str, new: str, *, why: str) -> None:
    """Replace ``old`` with ``new``, in the file's own line endings."""

    data = path.read_bytes()
    text = data.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    old_block = old.replace("\n", eol)
    new_block = new.replace("\n", eol)
    if old_block not in text:
        if new_block in text:
            print(f"  already done: {why}")
            return
        raise SystemExit(f"  NOT FOUND in {path.name}: {why}")
    if text.count(old_block) != 1:
        raise SystemExit(f"  ambiguous in {path.name}: {why}")
    path.write_bytes(text.replace(old_block, new_block).encode("utf-8"))
    print(f"  patched: {why}")


def main() -> int:
    personal = ROOT / "campus_pu" / "personal.py"

    splice(
        personal,
        '''        try:
            payload = self.fetch_sims(credentials)
        except Exception as error:  # noqa: BLE001 - reported to the student
            self._notes.append(f"Your SIMS record could not be read: {error}")
            return None
''',
        '''        try:
            payload = self.fetch_sims(credentials)
        except Exception as error:  # noqa: BLE001 - reported to the student
            reason = f"Your SIMS record could not be read: {error}"
            self._notes.append(reason)
            # **The reason travels with the reading.**  It used to sit
            # in the notes, and the notes are shared: the next reading
            # that took them took the reason with them, and the student
            # was told "SIMS signed in, but no record could be read from
            # it" -- about a sign-in that never happened.
            return {"_error": reason}
''',
        why="the reason travels with the reading",
    )

    splice(
        personal,
        '''        try:
            payload = self._live_record("sims")
        except Exception as error:  # noqa: BLE001 - reported to the student
            context.notes.append(f"Your SIMS record could not be read: {error}")
            return
        if not payload:
            payload = self._cached_record("sims", max_age=None) or {}
            if payload:
                context.notes.append(
                    "Your SIMS record could not be read just now, so what "
                    "follows is an older reading of it."
                )
        facts = [sims_api.Fact(**item) for item in payload.get("facts", [])]
        if not facts:
            detail = "; ".join(payload.get("errors") or [])
            menu = "; ".join((payload.get("links") or [])[:12])
            context.notes.append(
                "SIMS signed in, but no record could be read from it."
                + (f" Details: {detail}" if detail else "")
                + (f" Links found on your SIMS page: {menu}" if menu else "")
            )
''',
        '''        try:
            payload = self._live_record("sims")
        except Exception as error:  # noqa: BLE001 - reported to the student
            context.notes.append(f"Your SIMS record could not be read: {error}")
            return
        # **What went wrong is said, in the reader's own words.**  The
        # reason travels with the reading, and the reading is what the
        # answer is written from -- so the answer says "the sign-in
        # failed" when the sign-in failed, and "no attendance page was
        # found" when there was no attendance page.
        reason = ""
        if isinstance(payload, dict) and payload.get("_error"):
            reason = str(payload.get("_error") or "")
            payload = None
        if not payload:
            payload = self._cached_record("sims", max_age=None) or {}
            if payload:
                context.notes.append(
                    "Your SIMS record could not be read just now"
                    + (f" ({reason})" if reason else "")
                    + ", so what follows is an older reading of it."
                )
            elif reason:
                context.notes.append(reason)
                return
        facts = [sims_api.Fact(**item) for item in payload.get("facts", [])]
        if not facts:
            detail = "; ".join(payload.get("errors") or [])
            menu = "; ".join((payload.get("links") or [])[:12])
            context.notes.append(
                (reason or "SIMS signed in, but no record could be read from it.")
                + (f" Details: {detail}" if detail else "")
                + (f" Links found on your SIMS page: {menu}" if menu else "")
            )
''',
        why="the answer says what went wrong",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
