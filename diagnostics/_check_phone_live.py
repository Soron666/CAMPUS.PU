"""Is the phone read live on the running service?

The bridge writes what it receives to a file.  The live reading reads
that file from the beginning -- so the messages are seen without being
taken away from the collector -- and the groups are read with it, so a
message that carries only an identifier is shown with the name the
student knows the group by.
"""

from __future__ import annotations

import json
import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.integrations import whatsapp_link as link_api
    from campus_pu.util import ensure_ascii_stream

    ensure_ascii_stream()
    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    user = None
    for one in store.list_users():
        user = one
    link = link_api.WhatsAppLink(settings)
    print("the bridge file:", link.message_file, "| there:", link.message_file.exists())

    messages = link.all_messages()
    print("messages read live:", len(messages))
    groups = link.status().group_list
    print("groups:", len(groups))
    for group in groups[:5]:
        print("   -", group.get("name"))

    from campus_pu.integrations import whatsapp as whatsapp_api

    names = whatsapp_api.group_names(groups)
    kept = whatsapp_api.normalise(messages, names)
    print("normalised:", len(kept))
    for message in kept[-4:]:
        print("   *", str(message.get("group") or "")[:44], "|",
              str(message.get("text") or "")[:60])

    # The reading must not take the messages away from the collector.
    fresh = link.new_messages()
    print("the collector still sees:", len(fresh), "message(s)")

    record = store.get_record(user, "whatsapp") or {}
    print("the kept record holds:", len(record.get("messages") or []), "message(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
