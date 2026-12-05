"""The card keeps its account name after a test.

The state that comes back from the test was the state of the read, and
the state of the read does not carry the account -- so the card lost
the one thing it was saying beside everything else: whose record this
is.

    C:\\Python314\\python.exe diagnostics\\_patch_the_card_keeps_the_account.py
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
    api = ROOT / "campus_pu" / "api" / "accounts.py"

    splice(
        api,
        '''        kept = store.connector_for(user, "sims") or {}
        return {"sims": _sims_state(kept.get("extra") or {})}
''',
        '''        kept = store.connector_for(user, "sims") or {}
        state = _sims_state(kept.get("extra") or {})
        # The account goes with it: the card says whose record this is
        # beside everything else it says, and a test that took the
        # account away left the card saying less than it did before.
        state["account"] = kept.get("account", "")
        return {"sims": state}
''',
        why="the card keeps the account after a test",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
