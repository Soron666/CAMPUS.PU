"""The link to the student's own phone, by QR code.

Meta's Cloud API is for businesses.  It cannot read a personal WhatsApp
account, and no other API can either -- so a student whose groups hold
the answers they want has to link their phone the way WhatsApp Web
does: a QR code they scan, and a session that follows.

This module is the Python side of that link.

* It starts and stops **the bridge**: a small Node program
  (``campus_pu/whatsapp_bridge/bridge.js``) that speaks WhatsApp's own
  wire protocol through Baileys.  The bridge is the only thing that
  holds the WhatsApp session.
* It reads the QR code out of the bridge and hands it to the interface,
  which shows it for the student to scan.
* It reads the messages the bridge receives and keeps them with the
  student's own record, where the answering path can reach them.

Everything here is local.  The bridge listens on the loopback
interface only, and it answers only to requests that carry a token
this side keeps to itself.

Two rules the rest of the project depends on:

**Nothing is sent.**  The bridge receives and never sends.  The
assistant's own way of posting to a group is still the share link and
the Cloud API, and linking the phone does not change that.

**The session is a secret.**  The linked session is the student's
WhatsApp identity on this machine.  It is kept encrypted with the
project's master key, and it is never sent to the browser -- the
interface gets a QR code and a status, and nothing else.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .. import secrets as secret_box

#: Where the bridge lives.
BRIDGE_DIR = Path(__file__).resolve().parent.parent / "whatsapp_bridge"
BRIDGE_SCRIPT = BRIDGE_DIR / "bridge.js"

#: The loopback port the bridge is started on.  It is a fixed port so
#: that the student can be told which one it is, and it is not a port
#: anything else on the machine is likely to want.
BRIDGE_PORT = 8787

#: How long to wait for the bridge to answer before giving up on it.
BRIDGE_TIMEOUT = 3.0

#: The states the link can be in, and what each of them means for the
#: interface.
STATES = {
    "not-installed": "The WhatsApp bridge is not installed on this machine.",
    "not-started": "Your phone is not linked yet.",
    "starting": "The WhatsApp bridge is starting.",
    "waiting": "Scan this code in your phone: WhatsApp > Linked devices.",
    "connected": "Your phone is linked.",
    "linked": "Your phone is linked, but the bridge that reads it is not running on this machine.",
    "reconnecting": "The link to your phone is being made again.",
    "logged-out": "Your phone unlinked this device.",
    "stopped": "The WhatsApp bridge has stopped, so your phone is not being read.",
    "error": "The WhatsApp bridge could not be started.",
}


class WhatsAppLinkError(RuntimeError):
    """Something went wrong with the link to the phone."""


@dataclass
class LinkStatus:
    """What the interface shows about the link."""

    state: str = "not-started"
    phone: str = ""
    #: The QR code as a PNG data URL.  It is shown in the interface and
    #: goes nowhere else.
    qr: str = ""
    error: str = ""
    #: True when the bridge is running and the phone is linked.
    linked: bool = False
    #: How many messages the bridge has received since it started.
    messages: int = 0
    #: The groups the messages came from.
    groups: list[str] = field(default_factory=list)
    #: The groups the phone is in, with their names -- the ones that
    #: have not said anything yet are in here too.
    group_list: list[dict[str, Any]] = field(default_factory=list)
    #: What the history sync is doing: "pulling", "complete", "".
    history: str = ""
    #: How many messages the history has delivered.
    history_messages: int = 0
    #: What to tell the student, in words.
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "phone": self.phone,
            "qr": self.qr,
            "error": self.error,
            "linked": self.linked,
            "messages": self.messages,
            "groups": self.groups,
            "group_list": self.group_list,
            "history": self.history,
            "history_messages": self.history_messages,
            "note": self.note or STATES.get(self.state, ""),
        }


class WhatsAppLink:
    """The link to the student's own phone."""

    def __init__(self, settings: Any, *, port: int = BRIDGE_PORT) -> None:
        self.settings = settings
        # The phone lives **with the accounts**, so that a link belongs
        # to the account that made it and follows that account from one
        # copy of CAMPUS.PU to the next -- the same rule the accounts
        # themselves follow.  A copy that is told where it lives keeps
        # its own, because its accounts are its own as well.
        self.root = Path(
            getattr(settings, "phone_dir", None)
            or (Path(getattr(settings, "root", ".")) / "whatsapp")
        )
        #: Where the phone lived before it moved in with the accounts.
        #: What is there is moved, not copied: a student who has already
        #: linked their phone must not have to scan the code again
        #: because the project learned a better place to keep it.
        self.legacy_root = Path(getattr(settings, "root", ".")) / "whatsapp"
        self.session_dir = self.root / "session"
        self.message_file = self.root / "messages.jsonl"
        self.status_file = self.root / "status.json"
        #: The groups the phone is in.  The bridge writes them as the
        #: phone tells it about them, so a group that has not said
        #: anything is in here too -- which a list built from the
        #: messages could never be.
        self.group_file = self.root / "groups.jsonl"
        #: The code to scan, as a picture on disk.  It is written again
        #: every time the code changes, so the file is never a picture
        #: of a code that has expired.
        self.qr_file = self.root / "scan-me.png"
        self.token_file = self.root / "token"
        #: What the bridge itself has to say.  Its output used to be
        #: thrown away, which made a pairing that failed look exactly
        #: like a pairing that had not been attempted: the panel could
        #: say "the link is being made again" and nothing could say why.
        #: The protocol library is chatty about the handshake, and that
        #: is where the answer is when a phone refuses to link.
        self.log_file = self.root / "bridge.log"
        #: The files that arrive on WhatsApp: the exam notice that is a
        #: PDF, the marks sheet that is a spreadsheet, the noticeboard
        #: that is a photograph.  The bridge keeps them here, and the
        #: assistant reads them from here.
        self.media_dir = self.root / "media"
        self.port = port
        self.process: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()
        self._read_at = 0

    # -- the pieces ------------------------------------------------------

    @property
    def installed(self) -> bool:
        """Is the bridge there and ready to run?

        The bridge needs Node and its two packages.  Neither is bundled
        -- they are a few megabytes and they are only needed by the
        student who wants their groups read -- so the interface says
        how to install them rather than failing quietly.
        """

        if not BRIDGE_SCRIPT.exists():
            return False
        if shutil.which("node") is None:
            return False
        return (BRIDGE_DIR / "node_modules" / "@whiskeysockets").is_dir()

    def install_hint(self) -> str:
        """How to install the bridge, in one line."""

        return (
            f"cd \"{BRIDGE_DIR}\" && npm install"
        )

    def _master_key(self) -> bytes | None:
        try:
            return secret_box.load_or_create_master_key(
                Path(self.settings.root) / "data" / "master.key"
            )
        except Exception:  # noqa: BLE001 - the link is optional
            return None

    def token(self) -> str:
        """The token the bridge answers to.

        It is a secret -- it is the only thing standing between a
        stranger on the loopback interface and the student's WhatsApp
        session -- so it is kept encrypted with the master key, and it
        is never sent to the browser.
        """

        master = self._master_key()
        if master is None:
            # Without a master key there is nowhere safe to keep it, so
            # the bridge is not started at all.
            raise WhatsAppLinkError("there is no master key for this installation")
        if self.token_file.exists():
            try:
                stored = self.token_file.read_text(encoding="utf-8").strip()
                if stored:
                    return secret_box.decrypt(stored, master)
            except Exception:  # noqa: BLE001 - a damaged file is replaced
                pass
        token = secret_box.encrypt(os.urandom(24).hex(), master)
        self.root.mkdir(parents=True, exist_ok=True)
        self.token_file.write_text(token, encoding="utf-8")
        return os.urandom(0).hex() or secret_box.decrypt(token, master)

    # -- the bridge ------------------------------------------------------

    def start(self, *, wait_for_code: bool = True) -> LinkStatus:
        """Start the bridge, if it is not already running.

        ``wait_for_code`` is for the first time, when the student has to
        scan something.  When the phone has been linked before there is
        no code to wait for -- the session is on disk and the bridge
        reconnects by itself -- and waiting would hold the service up for
        half a minute every time it starts.
        """

        with self._lock:
            if self.process is not None and self.process.poll() is None:
                return self.status()
            if not self.installed:
                return LinkStatus(
                    state="not-installed",
                    note=(
                        "The WhatsApp bridge is not installed on this machine. "
                        f"Install it with: {self.install_hint()}"
                    ),
                )
            try:
                token = self.token()
            except WhatsAppLinkError as error:
                return LinkStatus(state="error", error=str(error))

            self.move_the_phone()
            self.root.mkdir(parents=True, exist_ok=True)
            self.session_dir.mkdir(parents=True, exist_ok=True)
            environment = dict(os.environ)
            environment.update(
                {
                    "CAMPUS_PU_BRIDGE_PORT": str(self.port),
                    "CAMPUS_PU_BRIDGE_TOKEN": token,
                    "CAMPUS_PU_SESSION_DIR": str(self.session_dir),
                    "CAMPUS_PU_MESSAGE_FILE": str(self.message_file),
                    "CAMPUS_PU_STATUS_FILE": str(self.status_file),
                    "CAMPUS_PU_GROUP_FILE": str(self.group_file),
                    "CAMPUS_PU_QR_FILE": str(self.qr_file),
                    "CAMPUS_PU_MEDIA_FILE": str(self.media_dir),
                }
            )
            if os.environ.get("CAMPUS_PU_BRIDGE_DEBUG") == "1":
                # The whole protocol conversation, for when a phone
                # refuses to link and the only way to find out why is to
                # read the frames.
                environment["CAMPUS_PU_BRIDGE_DEBUG"] = "1"
            try:
                # The bridge's own words go to a file rather than into
                # the void.  A log is not a secret: it holds the
                # protocol library's chatter about the handshake, and
                # it lives beside the session it belongs to.
                self.root.mkdir(parents=True, exist_ok=True)
                log = open(self.log_file, "ab", buffering=0)  # noqa: SIM115 - handed to the child
                self.process = subprocess.Popen(  # noqa: S603 - a fixed script
                    ["node", str(BRIDGE_SCRIPT)],
                    cwd=str(BRIDGE_DIR),
                    env=environment,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=_no_window(),
                )
            except OSError as error:
                return LinkStatus(state="error", error=str(error))
        if not wait_for_code:
            return self.status()
        # The bridge needs a moment to ask for its QR code, and a bridge
        # that is *trying again* needs a moment longer: a session
        # WhatsApp refused is cleared and the pairing starts again, so
        # the code arrives several seconds after the first attempt.  The
        # wait covers that too, because a student who is told "the link
        # is being made again" and then gets no code has been left at a
        # dead end.
        return self._wait_for_code()

    def _wait_for_code(self, timeout: float = 25.0) -> LinkStatus:
        """Wait for the bridge to have a code to show.

        The bridge is the one that knows whether a code is coming, so
        the wait is on its state: a bridge that has a code, or that has
        failed, has said its piece.  A bridge that is *trying again* is
        on its way to one -- it clears the session WhatsApp refused and
        starts the pairing again -- so it is waited for as well.
        """

        started = time.time()
        deadline = started + timeout
        while time.time() < deadline:
            status = self.status()
            if status.state in ("waiting", "connected", "error", "not-installed"):
                return status
            # A bridge that has not come up at all is not going to.  The
            # first moments are still given to it, though: it has to
            # bind the port and write its first status.
            if status.state == "not-started" and time.time() - started > 3.0:
                return status
            time.sleep(0.25)
        return self.status()

    def stop(self) -> LinkStatus:
        """Stop the bridge.  The linked session stays on disk."""

        with self._lock:
            process = self.process
            self.process = None
        if process is not None and process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=8)
            except Exception:  # noqa: BLE001 - it is stopping anyway
                try:
                    process.kill()
                except Exception:  # noqa: BLE001
                    pass
        return LinkStatus(state="not-started")

    @property
    def running(self) -> bool:
        """Is the bridge process alive?

        The bridge is a child process, and a child process dies for
        reasons that have nothing to do with the service: the phone went
        off the network, the machine slept, the node runtime was
        updated.  A link that is only alive while somebody is looking at
        the panel is not a link, so this is asked regularly and the
        bridge is started again when the answer is no.
        """

        process = self.process
        return process is not None and process.poll() is None

    def resume(self) -> LinkStatus:
        """Start the bridge again, without waiting for a code.

        The phone has been linked before, so the session is on disk and
        the bridge reconnects by itself: there is no code to wait for.
        """

        return self.start(wait_for_code=False)

    def session_exists(self) -> bool:
        """Is there a phone linked on this machine?

        The session is the phone's own identity here: it is what the
        bridge reconnects with, so it is what says there is a phone to
        read at all.

        **The link belongs to the phone, not to the bridge.**  A session
        on disk is the phone's identity whether or not the bridge that
        reads it is running right now: the service was restarted, the
        machine slept, the phone went off the network.  Saying "not
        linked" while the session is on disk is what made a phone that
        WhatsApp says is *connected* look unlinked in the panel -- and
        the student was left staring at a code to scan for a phone that
        had already been linked.
        """

        try:
            return self.session_dir.is_dir() and any(self.session_dir.iterdir())
        except OSError:
            return False

    def phone_number(self) -> str:
        """The number of the linked phone, if the bridge has said.

        It is read from the bridge's own status file, because the bridge
        is the one that knows it.  It is the number and nothing else:
        no secret, nothing that could be used to reach the phone.
        """

        return str(self._status_from_file().get("phone") or "")

    def move_the_phone(self) -> None:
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

    def unlink(self) -> LinkStatus:
        """Stop the bridge and forget the phone.

        The session is the student's WhatsApp identity on this machine.
        Unlinking has to take it away, not just stop reading it.
        """

        self.stop()
        for path in (self.session_dir, self.token_file, self.status_file):
            try:
                if path.is_dir():
                    shutil.rmtree(path, ignore_errors=True)
                elif path.exists():
                    path.unlink()
            except OSError:
                pass
        self._read_at = 0
        return LinkStatus(state="not-started")

    def pull_history(self) -> LinkStatus:
        """Ask the phone for its whole history again.

        WhatsApp pushes the conversations of a phone to a device that is
        **newly paired**: the request for the whole history travels with
        the registration of the device, not with an ordinary connection.
        So pulling the history again means pairing again -- the session
        is forgotten and a fresh code is shown, and the student scans it
        once more.

        The messages already read are kept: they are the student's own
        data and they do not become wrong because the phone is being
        asked again.
        """

        self.stop()
        try:
            if self.session_dir.is_dir():
                shutil.rmtree(self.session_dir, ignore_errors=True)
            elif self.session_dir.exists():
                self.session_dir.unlink()
        except OSError:
            pass
        self._read_at = 0
        status = self.start()
        status.note = (
            "Scan the code again with WhatsApp > Linked devices: the phone "
            "pushes the history of your chats when it pairs, and that is "
            "how the groups' earlier conversations come in."
        )
        return status

    # -- what the bridge says -------------------------------------------

    def _ask(self, path: str, timeout: float = BRIDGE_TIMEOUT) -> dict[str, Any]:
        url = f"http://127.0.0.1:{self.port}{path}"
        request = urllib.request.Request(
            url, headers={"X-Campus-Token": self.token()}
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, json.JSONDecodeError, TimeoutError):
            return {}

    def status(self) -> LinkStatus:
        """What the interface shows."""

        if not self.installed:
            # The groups and the messages are in files, and the files do
            # not need the bridge: what the phone said once is still
            # known when the bridge is not there to hear more.
            messages, groups = self._messages()
            return LinkStatus(
                state="not-installed",
                messages=messages,
                groups=groups,
                group_list=self._groups(),
                note=(
                    "The WhatsApp bridge is not installed on this machine. "
                    f"Install it with: {self.install_hint()}"
                ),
            )
        payload = self._ask("/status")
        stopped = False
        if not payload:
            # The bridge is not answering.  It may not be running; the
            # status file says where it got to before it stopped.
            payload = self._status_from_file()
            stopped = True
            if not payload and self.running:
                # It **is** running, but it has not said anything yet.
                # The library it loads is heavy and the first status
                # comes ten seconds or so after the process starts.
                # Saying "not started" then is a lie -- and it is the
                # kind of lie that stops the panel from asking again,
                # so the code would arrive at nobody.
                return LinkStatus(
                    state="starting",
                    group_list=self._groups(),
                    note=(
                        "The bridge is starting. The code appears in a few "
                        "seconds -- the first time can take a little while, "
                        "because the phone's own library is loaded."
                    ),
                )
        state = str(payload.get("status") or "not-started")
        note = ""
        # The bridge says **why** it failed, in its own words: "The link
        # to WhatsApp could not be made: Connection Failure".  A sentence
        # that says only "the bridge could not be started" is a sentence
        # that says nothing, and the student is left with no idea whether
        # to wait, to press the button again, or to look at their
        # network.
        #
        # It is carried by **any** state that is not a healthy one: the
        # bridge keeps trying now, so while it is trying the state is
        # "reconnecting", and the reason was on the card but not on the
        # note -- which said "the link is being made again" without
        # saying why.
        said = str(payload.get("error") or "").strip()
        if said and state != "connected":
            note = (
                said + ". The bridge could not finish connecting to "
                "WhatsApp from this machine, so the code never arrives. "
                "Nothing was changed on your phone and nothing was sent "
                "from it. The bridge keeps trying, so it will reach "
                "WhatsApp again when the network allows -- and when it "
                "does it asks for a code again, and that code is yours "
                "to scan."
            )
        elif state == "error":
            note = STATES.get("error", "")
        if stopped and state == "connected":
            # The file says the phone was linked, and the bridge that
            # linked it is not answering.  The file is a statement about
            # the past: the phone is **not** being read now, and saying
            # "linked" is what a student sees while nothing is arriving.
            state = "stopped"
            note = (
                "The WhatsApp bridge has stopped, so your phone is not being "
                "read at the moment. The messages it already wrote are still "
                "here. Start the bridge again to carry on."
            )
        # **A phone that is linked is linked, whether or not the bridge
        # is running on this machine.**  The session is the phone's own
        # identity on disk: the service was restarted, the machine slept,
        # the phone went off the network -- and the phone is still linked
        # to WhatsApp.  Saying "not linked" while the session is on disk
        # is what made a phone that WhatsApp says is *connected* look
        # unlinked in the panel, and the student was left staring at a
        # code to scan for a phone that had already been linked.  So the
        # session on disk is the link: a state of "connected" that is not
        # being read becomes "linked", and the note says the bridge will
        # read it again the moment it is started.
        if state in ("connected", "stopped", "not-started") and self.session_exists():
            # The session is on disk: the phone has been linked before,
            # and the bridge that reads it is not running right now.  The
            # phone is linked whatever the bridge is doing, so the state
            # says "linked" and the note says the bridge will read it
            # again the moment it is started.
            state = "linked"
            note = (
                "Your phone is linked to WhatsApp, but the bridge that "
                "reads it is not running on this machine right now. "
                "The messages it already wrote are still here. Start "
                "the bridge again and your phone will be read again."
            )
        messages, groups = self._messages()
        return LinkStatus(
            state=state,
            phone=str(payload.get("phone") or ""),
            qr=str(payload.get("qr") or ""),
            error=str(payload.get("error") or ""),
            linked=state in ("connected", "linked"),
            messages=messages,
            groups=groups,
            group_list=self._groups(),
            history=str(payload.get("history") or ""),
            history_messages=int(payload.get("historyMessages") or 0),
            note=note,
        )

    def _groups(self) -> list[dict[str, Any]]:
        """The groups the phone is in, with their names."""

        if not self.group_file.exists():
            return []
        groups: list[dict[str, Any]] = []
        try:
            with self.group_file.open("r", encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        group = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(group, dict) and group.get("id"):
                        groups.append(group)
        except OSError:
            return []
        return groups

    def _status_from_file(self) -> dict[str, Any]:
        try:
            return json.loads(self.status_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    # -- the messages ----------------------------------------------------

    def _messages(self) -> tuple[int, list[str]]:
        """How many messages have arrived, and the groups they came from.

        The count is of the file, not of a counter, so it survives a
        restart of the bridge.
        """

        if not self.message_file.exists():
            return 0, []
        count = 0
        groups: list[str] = []
        try:
            with self.message_file.open("r", encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    count += 1
                    try:
                        message = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    group = str(message.get("group") or "")
                    if group and group not in groups:
                        groups.append(group)
        except OSError:
            return 0, []
        return count, groups

    def all_messages(self) -> list[dict[str, Any]]:
        """Every message the bridge has written, read **without** consuming.

        ``new_messages`` moves the reading position forward, so it is the
        wrong door for a question.  A live read that took the messages
        would take them *away* from the refresher: the next refresh would
        find nothing new and the record would never grow again.

        So the file is read from the beginning and the position is left
        exactly where it was.  The refresher and the answering path can
        then both see the same messages -- one of them keeps them, the
        other only reads them.

        The file is written by the bridge and read here; a line that is
        half-written is skipped rather than guessed at, and a file that
        cannot be read is simply no messages.
        """

        if not self.message_file.exists():
            return []
        messages: list[dict[str, Any]] = []
        try:
            with self.message_file.open("r", encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except json.JSONDecodeError:
                        # A line the bridge is still writing.  It will be
                        # whole on the next read.
                        continue
                    if isinstance(item, dict):
                        messages.append(item)
        except OSError:
            return []
        return messages

    def new_messages(self) -> list[dict[str, Any]]:
        """The messages that have arrived since they were last read.

        The bridge writes them to a file; this reads the part of it
        that is new.  The file is the record of what happened while the
        service was up, and the account's own record is where the
        answers come from.
        """

        if not self.message_file.exists():
            return []
        try:
            size = self.message_file.stat().st_size
        except OSError:
            return []
        if size < self._read_at:
            # The file was replaced -- the bridge was restarted with a
            # new one.  Start again from the beginning of it.
            self._read_at = 0
        if size == self._read_at:
            return []
        messages: list[dict[str, Any]] = []
        try:
            with self.message_file.open("r", encoding="utf-8") as handle:
                handle.seek(self._read_at)
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        messages.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
                self._read_at = handle.tell()
        except OSError:
            return []
        return messages


def _no_window() -> int:
    """The flag that keeps a console window from opening.

    Windows only; every other platform ignores it.
    """

    if os.name != "nt":
        return 0
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def free_port(preferred: int = BRIDGE_PORT) -> int:
    """A loopback port for the bridge.

    The preferred port is used when it is free, and another one when it
    is not -- two CAMPUS.PU installations on one machine must not
    fight over the port.
    """

    for candidate in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind(("127.0.0.1", candidate))
            except OSError:
                continue
            return probe.getsockname()[1]
    return preferred
