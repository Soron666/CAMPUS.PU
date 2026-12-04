"""What you have missed is everything, not only the work.

The student asked for the whole of it: the pending work, the new
notices, the messages in the WhatsApp groups -- "or anything else".

So the answer is not only the three lists of coursework.  It also
carries the sheets and the meetings that arrived in the groups, the
files that came to the phone, and the newest messages themselves --
because "ask me for them and I will list them" is a second question,
and the student asked one.

And "nothing is missing" is only said when there is nothing: when the
classroom could not be read, the answer says so, because "nothing is
missing" and "I could not look" are different sentences.

Usage:
    python diagnostics/_patch_the_missed_answer_is_everything.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


HELPERS = '''def _when(stamp: str) -> str:
    """A time as a student reads it: "04 Dec, 18:54".

    The record keeps the time in UTC, and the service runs on the
    student's own machine, so the time is the student's own time.
    """

    text = str(stamp or "").strip()
    if not text:
        return ""
    try:
        moment = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    if moment.tzinfo is None:
        return moment.strftime("%d %b, %H:%M").lstrip("0")
    return moment.astimezone().strftime("%d %b, %H:%M").lstrip("0")


def _newest_messages(records: Records, limit: int = 5) -> list[str]:
    """The newest messages of the groups, one line each.

    A message in a group is what the student has missed; a message in a
    chat is not (there is no group to have missed it in), so the ones
    without a group are left out.
    """

    messages = [
        message
        for message in records.messages
        if str(message.get("group") or "").strip()
        and str(message.get("text") or "").strip()
    ]
    ordered = sorted(
        messages, key=lambda message: str(message.get("timestamp") or ""), reverse=True
    )
    lines: list[str] = []
    for message in ordered[:limit]:
        group = str(message.get("group") or "").strip()
        who = str(message.get("from") or "a contact").strip()
        stamp = _when(message.get("timestamp"))
        text = " ".join(str(message.get("text") or "").split())
        line = f"- **{group}** -- {who}"
        if stamp:
            line += f" ({stamp})"
        lines.append(f"{line}: {text[:180]}")
    return lines


def _newest_links(records: Records, limit: int = 5) -> list[str]:
    """The sheets and the meetings that arrived, with their addresses.

    The address is in the line itself, so the student can open it from
    the answer: a notification the student cannot act on is a
    notification the student has to go and look for.
    """

    links = [
        link for link in records.class_links if str(link.get("url") or "").strip()
    ]
    ordered = sorted(
        links, key=lambda link: str(link.get("timestamp") or ""), reverse=True
    )
    lines: list[str] = []
    for link in ordered[:limit]:
        kind = str(link.get("kind") or "link").strip()
        address = str(link.get("url") or "").strip()
        group = str(link.get("group") or "").strip()
        stamp = _when(link.get("timestamp"))
        line = f"- **{kind.capitalize()}** -- [open it]({address})"
        if group:
            line += f" -- {group}"
        if stamp:
            line += f" ({stamp})"
        lines.append(line)
    return lines


def _newest_files(records: Records, limit: int = 5) -> list[str]:
    """The files that arrived on the phone, the newest of them last.

    A file that was read is a notice, and the first of its words are
    what it says.  A file that could not be read says so -- it is kept
    as it arrived, and there are no words in it to read.
    """

    files = [item for item in records.media if str(item.get("name") or "").strip()]
    lines: list[str] = []
    for item in files[-limit:]:
        name = str(item.get("name") or "").strip()
        note = str(item.get("note") or "").strip()
        text = " ".join(str(item.get("text") or "").split())
        line = f"- **{name}**"
        if note:
            line += f" -- {note}"
        elif text:
            line += f" -- {text[:160]}"
        lines.append(line)
    return lines


'''


def main() -> int:
    commands = ROOT / "campus_pu" / "commands.py"

    # -- the records carry the files that arrived --------------------------
    splice(
        commands,
        """    groups: list[dict[str, Any]] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)""",
        """    groups: list[dict[str, Any]] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)
    #: The files that arrived on the linked phone.  A file is a notice
    #: as often as it is a picture, and a student who asks what they
    #: have missed has to be told about it.
    media: list[dict[str, Any]] = field(default_factory=list)""",
        "the records carry the files",
    )

    # -- the helpers -------------------------------------------------------
    splice(
        commands,
        """def _missing(records: Records) -> CommandResult:
    today = _today()""",
        HELPERS + """def _missing(records: Records) -> CommandResult:
    \"\"\"Everything the student has missed.

    Not only the work: the messages that have arrived in the groups, the
    sheets and the meetings that came with them, and the files that came
    to the phone.  A student who asks what they have missed wants the
    whole of it -- the work that is late, and the things that were said
    while they were not looking.
    \"\"\"

    today = _today()""",
        "the helpers",
    )

    # -- the answer --------------------------------------------------------
    splice(
        commands,
        '''    if not overdue and not waiting:
        text = "Nothing is missing: every assignment in your classrooms has been turned in or graded."
        unread = _unread_total(records)
        if unread:
            text += (
                f"\\n\\nThere are still {unread} unread message(s) in your "
                f"WhatsApp groups -- ask me for them and I will list them."
            )
        return CommandResult(
            "What you have missed",
            text,
            source="Google Classroom",
        )
    lines = []''',
        '''    messages = _newest_messages(records)
    links = _newest_links(records)
    files = _newest_files(records)

    if not (overdue or quiet or waiting or messages or links or files):
        text = _not_connected(records, "Google Classroom")
        if not text:
            text = (
                "Nothing is missing: every assignment in your classrooms has "
                "been turned in or graded, and nothing has arrived in your "
                "groups that you have not seen."
            )
        return CommandResult(
            "What you have missed",
            text,
            source="Google Classroom and WhatsApp",
        )
    lines = []''',
        "nothing is only said when there is nothing",
    )

    splice(
        commands,
        '''    if waiting:
        lines.append("**Still to turn in:**")
        lines.append("")
        for work in waiting:
            lines.append(
                f"- {work.get('title', '')} -- {work.get('course', '')}, "
                f"due {_nice_date(work.get('due', ''))}"
            )
    unread = _unread_total(records)
    if unread:
        lines.append("")
        lines.append(
            f"And {unread} message(s) in your WhatsApp groups are unread -- "
            f"ask me for the messages and I will list them."
        )
    return CommandResult(
        "What you have missed",
        "\\n".join(lines).strip(),
        source="Google Classroom",
    )''',
        '''    if waiting:
        lines.append("**Still to turn in:**")
        lines.append("")
        for work in waiting:
            lines.append(
                f"- {work.get('title', '')} -- {work.get('course', '')}, "
                f"due {_nice_date(work.get('due', ''))}"
            )
    if links:
        lines.append("")
        lines.append("**Sheets and meetings that arrived in your groups:**")
        lines.append("")
        lines.extend(links)
    if files:
        lines.append("")
        lines.append("**Files that arrived on your phone:**")
        lines.append("")
        lines.extend(files)
    if messages:
        lines.append("")
        lines.append("**The newest messages in your groups:**")
        lines.append("")
        lines.extend(messages)
    unread = _unread_total(records)
    if unread:
        lines.append("")
        lines.append(
            f"{unread} message(s) in your WhatsApp groups are still unread."
        )
    return CommandResult(
        "What you have missed",
        "\\n".join(lines).strip(),
        source="Google Classroom and WhatsApp",
    )''',
        "the answer carries everything",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
