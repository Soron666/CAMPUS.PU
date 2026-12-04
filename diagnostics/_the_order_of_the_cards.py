"""What order the cards are in, and why.

The cards are ordered by the **need** -- the clock -- and not only by
the words.  So the assignment that is waiting for the student is above
the message from last month, and the message that arrived this morning
is above the one from last week.

This asks the live service for the panel and prints the cards with the
two numbers that put them in order.

Usage:
    python diagnostics/_the_order_of_the_cards.py
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

BASE = "http://127.0.0.1:8077"
STUDENT = "241000001@student.presidency.edu.bd"


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db), master_key=pathlib.Path(settings.accounts_key)
    )
    try:
        user = store.get_user_by_email(STUDENT)
        session = store.start_session(user)
    finally:
        store.close()

    request = urllib.request.Request(
        BASE + "/api/pupa/panel", headers={"Cookie": f"campus_pu_session={session}"}
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        data = json.loads(response.read().decode("utf-8", "replace"))

    print("THE CARDS, IN THE ORDER THEY ARE SHOWN")
    print("-" * 74)
    for item in (data.get("important") or [])[:12]:
        print(
            f"need {item.get('need', 0):>3}  score {item.get('score', 0):>3}  "
            f"{str(item.get('when') or '')[:19]:<19}  {str(item.get('title'))[:52]}"
        )
    print()
    print("the raw first card:")
    print(json.dumps((data.get("important") or [{}])[0], ensure_ascii=False)[:500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
