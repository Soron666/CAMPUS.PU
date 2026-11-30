"""The files that arrive on WhatsApp, read and remembered.

Three things go in:

  1. **The Cloud API keeps the media.**  A delivery that carries a
     picture or a document used to be dropped on the floor, because the
     parser only kept messages with words in them.  A notice arrives as
     a file as often as it arrives as a sentence.

  2. **The file is downloaded.**  Meta gives a link to the file and the
     assistant follows it.  The bytes are put in the same folder the
     linked phone's files arrive in, so that both doors end in the
     same place.

  3. **The file is read and remembered.**  The refresher reads the
     folder -- with the corpus's own readers, so a picture is read by
     OCR -- and saves the text into the corpus as the student's own
     material.  The files that arrived are also kept in the account's
     record, with an extract of their text, so a question about a file
     is answered from the file before the index has been rebuilt.

The files are spliced, not rewritten: the line endings stay CRLF and
every patch is guarded by its own marker.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
PKG = ROOT / "campus_pu"


def patch(name: str, old: str, new: str, marker: str) -> bool:
    path = PKG / name
    text = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in text
    work = text.replace("\r\n", "\n")
    if marker in work:
        print("  already done:", name, marker)
        return False
    if work.count(old) != 1:
        print("  FAILED:", name, "the anchor was found", work.count(old), "times")
        return False
    work = work.replace(old, new)
    if crlf:
        work = work.replace("\n", "\r\n")
    path.write_bytes(work.encode("utf-8"))
    print("  patched:", name, marker)
    return True


# ----------------------------------------------------------------------
# integrations/whatsapp.py -- the delivery keeps its media
# ----------------------------------------------------------------------

PARSER_OLD = """                for message in value.get("messages", []) or []:
                    text = (message.get("text") or {}).get("body", "")
                    if not text:
                        continue
                    messages.append(
                        {
                            "from": message.get("from", ""),
                            "group": (message.get("context") or {}).get("id", ""),
                            "text": text,
                            "timestamp": message.get("timestamp", ""),
                        }
                    )
        return messages
"""

PARSER_NEW = """                for message in value.get("messages", []) or []:
                    text = (message.get("text") or {}).get("body", "")
                    # A message that carries a file is kept as well.  The
                    # university tells a student a great deal through
                    # files -- the exam notice is a PDF, the marks sheet
                    # is a spreadsheet -- and a delivery that carried
                    # only a file was dropped on the floor.
                    media = _media_of(message)
                    if not text and not media:
                        continue
                    kept = {
                        "from": message.get("from", ""),
                        "group": (message.get("context") or {}).get("id", ""),
                        "text": text,
                        "timestamp": message.get("timestamp", ""),
                    }
                    if media:
                        kept["media"] = media
                    messages.append(kept)
        return messages
"""

MEDIA_HELPER_OLD = """class WhatsAppError(Exception):
    \"\"\"Something went wrong talking to the WhatsApp Cloud API.\"\"\"
"""

MEDIA_HELPER_NEW = """class WhatsAppError(Exception):
    \"\"\"Something went wrong talking to the WhatsApp Cloud API.\"\"\"


def _media_of(message: dict[str, Any]) -> dict[str, Any]:
    \"\"\"The file a message carries, if it carries one.

    Meta names the kind of the attachment and gives it an id; the file
    itself is fetched with :meth:`CloudApi.download_media`.  The
    caption of a picture is the text of the message, so it is kept as
    the text too.
    \"\"\"

    for kind in ("image", "document", "audio", "video", "sticker"):
        part = message.get(kind)
        if not isinstance(part, dict):
            continue
        identifier = str(part.get("id") or "")
        if not identifier:
            continue
        return {
            "id": identifier,
            "kind": kind,
            "filename": str(part.get("filename") or part.get("caption") or ""),
            "mimetype": str(part.get("mimetype") or ""),
            "caption": str(part.get("caption") or ""),
        }
    return {}
"""

DOWNLOAD_OLD = """    # -- receiving ------------------------------------------------------

    @staticmethod
    def verify_webhook(mode: str, token: str, challenge: str, expected: str) -> str:
"""

DOWNLOAD_NEW = """    # -- receiving ------------------------------------------------------

    def download_media(self, media_id: str) -> tuple[bytes, str, str]:
        \"\"\"The file of a message: its bytes, the name it has and its type.

        Meta gives a link to the file and the link is followed.  The name
        comes from the link when there is one, and the type from the
        answer, so a file that arrives as \"IMG-20261129-WA0007.jpg\"
        keeps that name and not a name this module made up.
        \"\"\"

        if not self.access_token:
            raise WhatsAppError(\"WhatsApp is not connected yet\")
        if not str(media_id or \"\").strip():
            raise WhatsAppError(\"there is no file to download\")

        request = urllib.request.Request(
            f\"https://graph.facebook.com/{self.version}/{media_id}\",
            headers={\"Authorization\": f\"Bearer {self.access_token}\"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode(\"utf-8\"))
        except urllib.error.HTTPError as error:
            detail = error.read().decode(\"utf-8\", errors=\"replace\")[:200]
            raise WhatsAppError(f\"WhatsApp answered {error.code}: {detail}\") from error
        except urllib.error.URLError as error:
            raise WhatsAppError(f\"WhatsApp could not be reached: {error.reason}\") from error

        link = str(payload.get(\"url\") or \"\")
        if not link:
            raise WhatsAppError(\"WhatsApp did not give a link to the file\")

        try:
            with urllib.request.urlopen(link, timeout=90) as response:
                data = response.read()
                mime = str(response.headers.get(\"Content-Type\") or \"\")
                disposition = str(response.headers.get(\"Content-Disposition\") or \"\")
        except urllib.error.HTTPError as error:
            raise WhatsAppError(f\"the file could not be fetched: {error.code}\") from error
        except urllib.error.URLError as error:
            raise WhatsAppError(f\"the file could not be fetched: {error.reason}\") from error

        name = \"\"
        match = re.search(r'filename=\"?([^\";]+)\"?', disposition)
        if match:
            name = match.group(1)
        if not name:
            name = link.split(\"/\")[-1].split(\"?\")[0]
        return data, name, mime.split(\";\")[0].strip()

    @staticmethod
    def verify_webhook(mode: str, token: str, challenge: str, expected: str) -> str:
"""

IMPORTS_OLD = """from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
"""

IMPORTS_NEW = """from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
"""

# ----------------------------------------------------------------------
# refresh.py -- read the files, save them, keep them with the record
# ----------------------------------------------------------------------

REFRESH_OLD = """        link = self.whatsapp_link
        if link is None:
            return None
        try:
            messages = link.new_messages()
        except Exception:  # noqa: BLE001 - the phone is optional
            return None
        if not messages:
            return None

        stored = self.store.get_record(user, WHATSAPP_KEY) or {}
"""

REFRESH_NEW = """        link = self.whatsapp_link
        if link is None:
            return None
        try:
            messages = link.new_messages()
        except Exception:  # noqa: BLE001 - the phone is optional
            messages = []
        # The files that came with the messages are read and remembered
        # whichever way they arrived: the ones the linked phone dropped
        # in its folder, and the ones Meta's webhook delivered.
        media = self._remember_media(user)
        if not messages and not media:
            return None

        stored = self.store.get_record(user, WHATSAPP_KEY) or {}
"""

REFRESH_PAYLOAD_OLD = """        return {
            "key": WHATSAPP_KEY,
            "payload": {
                "messages": kept,
                "groups": groups,
                "group_list": self._linked_groups(),
"""

REFRESH_PAYLOAD_NEW = """        # The files that arrived, with an extract of what they say.  The
        # whole text is in the corpus; this is what a question about a
        # file is answered from while the index catches up.
        known_media = {
            str(item.get("name") or ""): item
            for item in (stored.get("media") or [])
            if isinstance(item, dict)
        }
        for item in media:
            known_media[str(item.get("name") or "")] = item
        media_list = list(known_media.values())

        return {
            "key": WHATSAPP_KEY,
            "payload": {
                "messages": kept,
                "groups": groups,
                "group_list": self._linked_groups(),
                "media": media_list,
"""

REFRESH_METHOD_OLD = """    def _linked_groups(self) -> list[dict[str, Any]]:
        \"\"\"The groups the linked phone is in, with their names.\"\"\"
"""

REFRESH_METHOD_NEW = """    def _remember_media(self, user: Any) -> list[dict[str, Any]]:
        \"\"\"The files that arrived, read and remembered.

        A university tells a student a great deal through files: the
        exam notice is a PDF, the marks sheet is a spreadsheet, the
        noticeboard is a photograph of a printed notice.  Each one is
        read -- with the corpus's own readers, so a picture is read by
        OCR -- and saved into the corpus as the student's own material.
        So it can be answered from, cited by name, and taken away again
        like anything else the student supplied.

        The files of the linked phone arrive in its own folder; the
        files Meta's webhook delivers are fetched first and put in the
        same folder, so both doors end in one place.
        \"\"\"

        if self.settings is None:
            return []
        link = self.whatsapp_link
        if link is None:
            return []
        directory = getattr(link, \"media_dir\", None)
        if directory is None:
            return []
        try:
            self._download_pending_media(user, directory)
            from . import media_memory

            return media_memory.remember_arrived(self.settings, directory)
        except Exception:  # noqa: BLE001 - a file that cannot be read is not a failure
            return []

    def _download_pending_media(self, user: Any, directory: Any) -> int:
        \"\"\"Fetch the files that Meta's webhook delivered.

        A delivery that carries a picture or a document gives an id and
        not the file itself.  The file is fetched, put in the folder the
        other files arrive in, and read from there like any other.
        \"\"\"

        stored = self.store.get_record(user, WHATSAPP_KEY) or {}
        messages = list(stored.get(\"messages\") or [])
        if not messages:
            return 0
        pending = []
        for message in messages:
            media = message.get(\"media\")
            if not isinstance(media, dict):
                continue
            identifier = str(media.get(\"id\") or \"\")
            if not identifier or media.get(\"saved\"):
                continue
            pending.append((message, media, identifier))
        if not pending:
            return 0

        credentials = self.store.connector_for(user, \"whatsapp\") or {}
        extra = credentials.get(\"extra\") or {}
        token = str(extra.get(\"access_token\") or \"\")
        number_id = str(extra.get(\"phone_number_id\") or \"\")
        if not token or not number_id:
            return 0

        from .integrations import media as media_api
        from .integrations import whatsapp as whatsapp_api

        folder = Path(directory)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            return 0
        api = whatsapp_api.CloudApi(phone_number_id=number_id, access_token=token)
        fetched = 0
        for message, media, identifier in pending:
            try:
                data, name, mime = api.download_media(identifier)
            except Exception:  # noqa: BLE001 - one file that will not come is not a failure
                continue
            safe = media_api.media_file_name(
                name or media.get(\"filename\") or f\"{identifier}.bin\", mime
            )
            try:
                (folder / safe).write_bytes(data)
            except OSError:
                continue
            media[\"saved\"] = True
            media[\"filename\"] = safe
            media[\"mimetype\"] = mime or media.get(\"mimetype\", \"\")
            fetched += 1
        if fetched:
            self.store.set_record(user, WHATSAPP_KEY, stored)
        return fetched

    def _linked_groups(self) -> list[dict[str, Any]]:
        \"\"\"The groups the linked phone is in, with their names.\"\"\"
"""

# ----------------------------------------------------------------------
# personal.py -- the files are part of the WhatsApp passage
# ----------------------------------------------------------------------

PERSONAL_OLD = """        # The messages are kept, not cached fresh: a group message from
        # yesterday is still yesterday's latest message, and the record
        # is only replaced when something new arrives.  A day's expiry
        # made the assistant forget what the group had said.
        messages = record.get("messages") or []
"""

PERSONAL_NEW = """        # The files that arrived with the messages: the exam notice that
        # is a PDF, the photograph of the noticeboard.  They were read
        # and saved, and their text is here as well -- so a question
        # about a file is answered from the file and not from the
        # group's chatter.
        media = [item for item in (record.get("media") or []) if isinstance(item, dict)]
        if media:
            lines = []
            for item in media:
                name = str(item.get("name") or "")
                if not name:
                    continue
                head = f"File: {name}"
                note = str(item.get("note") or "")
                if note:
                    head += f" -- {note}"
                lines.append(head)
                text = str(item.get("text") or "")
                if text:
                    lines.append(text)
            if lines:
                add(
                    "The files from your groups",
                    "The files from your groups\\n" + "\\n".join(lines),
                    "WhatsApp",
                    "Files from WhatsApp",
                )

        # The messages are kept, not cached fresh: a group message from
        # yesterday is still yesterday's latest message, and the record
        # is only replaced when something new arrives.  A day's expiry
        # made the assistant forget what the group had said.
        messages = record.get("messages") or []
"""


def main() -> int:
    made = 0
    made += patch("integrations/whatsapp.py", IMPORTS_OLD, IMPORTS_NEW, "media-1")
    made += patch("integrations/whatsapp.py", MEDIA_HELPER_OLD, MEDIA_HELPER_NEW, "media-2")
    made += patch("integrations/whatsapp.py", PARSER_OLD, PARSER_NEW, "media-3")
    made += patch("integrations/whatsapp.py", DOWNLOAD_OLD, DOWNLOAD_NEW, "media-4")
    made += patch("refresh.py", REFRESH_OLD, REFRESH_NEW, "media-5")
    made += patch("refresh.py", REFRESH_PAYLOAD_OLD, REFRESH_PAYLOAD_NEW, "media-6")
    made += patch("refresh.py", REFRESH_METHOD_OLD, REFRESH_METHOD_NEW, "media-7")
    made += patch("personal.py", PERSONAL_OLD, PERSONAL_NEW, "media-8")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
