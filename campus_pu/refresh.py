"""Keeping a student's own record current.

The assistant reads three things that the student did not type: their
SIMS record, their Google Classroom coursework, and what has been said
in their WhatsApp groups.  All three change without the assistant being
told, so all three have to be re-read on a schedule rather than only
when a question happens to need them.

The problem this module solves is not only freshness.  It is *correct
fetching*.  Each of these three sources had its own way of returning
nothing and having that nothing treated as the answer:

* **SIMS** signs in and then reads a set of pages.  A page that is not
  there is a page that is missing, not an empty record, and the two
  have to be told apart -- otherwise a missing results page is shown as
  a student with no results.
* **Google Classroom** is read course by course, and a course whose
  coursework call fails must not stop the other courses from being
  read.  One failing course is not an empty classroom.
* **WhatsApp** arrives through a webhook, one delivery at a time, and
  each delivery has to be matched to the account it belongs to before
  it can be shown to anybody.

The refresher is the one place that does this.  It runs in the
background while the service is up, and it writes what it reads into
the account's own record store -- the same store the answering path
reads from -- so the two can never disagree about what the student's
record says.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import class_links as class_links_api
from .integrations import facebook as facebook_api
from .integrations import google as google_api
from .integrations import web as web_api
from .integrations import whatsapp as whatsapp_api
from .integrations import zoom as zoom_api
from .util import write_json

#: The record keys the refreshed data is stored under.  They are the
#: keys the answering path reads, so the two cannot drift apart.
SIMS_KEY = "sims"
CLASSROOM_KEY = "classroom"
CALENDAR_KEY = "calendar"
ZOOM_KEY = "zoom"
WHATSAPP_KEY = "whatsapp"
#: The two collectors the capstone paper describes (arXiv:2511.04172,
#: section III-A): the university's own website and its Facebook page.
#: Their records live in the student's profile next to the rest of it.
WEBSITE_KEY = "website"
FACEBOOK_KEY = "facebook"

#: How many WhatsApp messages are kept per account.  A group produces a
#: lot of traffic and the answer needs the recent part of it, not all of
#: it; an unbounded list would grow for as long as the service was up.
#:
#: The number is generous because the phone's **history** comes in one
#: go: the whole conversation of every group, at once, the first time
#: the phone is paired.  Two hundred messages would have kept the last
#: two hundred and thrown the rest of the history away.
#:
#: Six hundred was that number once, and the history of a real phone is
#: more than that: the pair of them brought in eleven hundred and
#: twenty-three messages, and the window threw away the older half --
#: and what it threw away first were the **group** messages, because
#: the private chats are the ones that keep arriving.  So the answer to
#: "what did the group say about this course" was thrown away with
#: them.  The window is now wide enough to hold the history.
WHATSAPP_MESSAGE_LIMIT = 5000

#: Background fallback cadence by source, in seconds. WhatsApp has a direct
#: webhook path plus a cheap local bridge check. The other sources do not
#: currently have a push subscription configured for this local-only app;
#: they are polled more slowly, and a question pulls its named source when
#: the cached read is older than the question-time refresh budget. These
#: are attempt intervals, never guarantees about remote publication or uptime.
SOURCE_INTERVALS: dict[str, float] = {
    "whatsapp": 1.0,
    "sims": 300.0,
    "website": 60.0,
    "classroom": 60.0,
    "calendar": 60.0,
    "zoom": 60.0,
    "facebook": 60.0,
}

#: What kind of update path is actually wired up for each source.
SOURCE_MODES: dict[str, str] = {
    "whatsapp": "webhook + local bridge check",
    "sims": "background poll + question-time refresh",
    "website": "background poll + question-time refresh",
    "classroom": "background poll + question-time refresh",
    "calendar": "background poll + question-time refresh",
    "zoom": "background poll + question-time refresh",
    "facebook": "background poll + question-time refresh",
}

class RefreshError(Exception):
    """One source could not be read.  The others are still worth reading."""


class Refresher:
    """Re-reads a student's connected sources and stores what it finds.

    The refresher is deliberately independent of the HTTP layer: it is
    given a store and a resolver and does its work, and it can be run
    by the background thread, by a request that asks for it, or by a
    test, without any of them being special.
    """

    def __init__(
        self,
        *,
        store_factory: Callable[[], Any],
        resolver_factory: Callable[[Any], Any],
        settings: Any = None,
        whatsapp_link: Any = None,
    ) -> None:
        #: The store is *reached* through a factory rather than handed
        #: over.  The account database is opened lazily, and a service
        #: that has never been asked about an account must not be
        #: holding the database file open -- on Windows that lock is
        #: enough to stop the file being copied or deleted.
        self._store_factory = store_factory
        self.resolver_factory = resolver_factory
        self.settings = settings
        #: The link to the student's phone, when there is one.  It is
        #: optional: the whole of the WhatsApp support works without a
        #: phone being linked.
        self.whatsapp_link = whatsapp_link
        self._lock = threading.Lock()
        #: When each account was last refreshed, so a question that
        #: arrives between refreshes is answered from the record rather
        #: than waited on.
        self._last: dict[int, float] = {}
        #: The last successful read of each source, used for freshness
        #: reporting independently from retry throttling.
        self._last_source: dict[tuple[int, str], float] = {}
        #: The most recent attempt, successful or not, so a remote failure
        #: is not retried on every lightweight account scan.
        self._last_attempt: dict[tuple[int, str], float] = {}
        #: A source can be reached by the phone watcher, a question, and
        #: the background pass at once. One lock per account/source keeps
        #: those readers from launching duplicate requests.
        self._source_locks: dict[tuple[int, str], threading.Lock] = {}
        #: The last report of the background pass, so the interface can
        #: say what the assistant last read and when rather than leaving
        #: the student to guess whether it is working.
        self._last_report: dict[str, Any] = {}
        #: How many background passes have run since the service started.
        #: A count that only ever rises is the cheapest possible proof of
        #: life: a page that asks twice can tell whether the second answer
        #: moved, and a student is never told the assistant is working on
        #: the strength of a number that never changes.',
        self._passes: int = 0

    def _source_due(self, user: Any, name: str, max_wait: float | None = None) -> bool:
        """Whether this source's configured background refresh is due.

        Questions can use a shorter freshness budget than the background
        cadence, so the cached record can be refreshed before an answer.
        """

        key = (getattr(user, "id", 0), name)
        interval = SOURCE_INTERVALS.get(name, 60.0)
        if max_wait is not None:
            interval = min(interval, float(max_wait))
        with self._lock:
            last = self._last_attempt.get(key)
            if last is None:
                last = self._last_source.get(key)
        return last is None or (time.time() - last) >= interval

    def _mark_source(self, user: Any, name: str) -> None:
        """Record a successful read and its attempt time."""

        key = (getattr(user, "id", 0), name)
        now = time.time()
        with self._lock:
            self._last_source[key] = now
            self._last_attempt[key] = now

    def _mark_attempt(self, user: Any, name: str) -> None:
        """Record an attempt even when the source fails or returns no data."""

        key = (getattr(user, "id", 0), name)
        with self._lock:
            self._last_attempt[key] = time.time()

    def _source_lock(self, user: Any, name: str) -> threading.Lock:
        key = (getattr(user, "id", 0), name)
        with self._lock:
            return self._source_locks.setdefault(key, threading.Lock())

    def _owns_linked_phone(self, user: Any) -> bool:
        if self.whatsapp_link is None:
            return False
        owner = self.store.phone_owner()
        return owner is not None and owner.id == getattr(user, "id", None)

    def _read_source(
        self,
        user: Any,
        name: str,
        reader: Callable[[Any, Any], Any],
        resolver: Any,
        timeout: float | None = None,
        max_age: float | None = None,
    ) -> Any:
        """Read and timestamp one source, using a shorter question-time age when set."""

        def read_once(_user: Any, _resolver: Any) -> Any:
            with self._source_lock(user, name):
                # Check again inside the lock: another reader may have
                # completed while this one was waiting for its turn.
                if not self._source_due(user, name, max_wait=max_age):
                    return None
                self._mark_attempt(user, name)
                payload = reader(user, resolver)
                if payload is not None:
                    self.store.set_record(user, payload["key"], payload["payload"])
                    self._mark_source(user, name)
                elif name == "whatsapp" and self._owns_linked_phone(user):
                    # A successful empty poll is still a successful read.
                    self._mark_source(user, name)
                return payload

        if timeout is None:
            return read_once(user, resolver)
        return self._read_within(read_once, user, resolver, timeout)

    def _cached_record_is_stale(self, user: Any, name: str, max_age: float) -> bool:
        """Whether a stored fallback is older than the requested freshness budget."""

        get_record = getattr(self.store, "get_record", None)
        if not callable(get_record):
            return False
        try:
            record = get_record(user, name)
        except Exception:  # noqa: BLE001 - no readable fallback to age-check
            return False
        if not isinstance(record, dict) or not record:
            return False
        try:
            fetched_at = float(record.get("_fetched_at"))
        except (TypeError, ValueError):
            return True
        if fetched_at != fetched_at or fetched_at in (float("inf"), float("-inf")):
            return True
        return time.time() - fetched_at > float(max_age)

    @property
    def store(self) -> Any:
        """The account database, opened on first use."""

        return self._store_factory()

    # -- one account ----------------------------------------------------

    def refresh_phone(self) -> dict[str, Any] | None:
        """The messages that arrived on the linked phone.

        They are read for the account the phone was linked to, and for
        no other account.  This is the fast path: the phone is read
        about once a second while the service is up, because a message
        that arrives in a group chat is a question that is being asked
        now, not in five minutes.
        """

        link = self.whatsapp_link
        if link is None:
            return None
        owner = self.store.phone_owner()
        if owner is None:
            return None
        return self._read_source(
            owner, "whatsapp", self._refresh_whatsapp_link, self.resolver_factory(owner)
        )

    def refresh_user(self, user: Any) -> dict[str, Any]:
        """Re-read every connected source of one account.

        Each source is read independently: one that fails is reported
        and the others are still read.  A student's record is the sum of
        several services, and a failure in one of them says nothing
        about the others.
        """

        report: dict[str, Any] = {"refreshed": [], "errors": {}, "at": time.time()}
        resolver = self.resolver_factory(user)

        for name, reader in (
            ("sims", self._refresh_sims),
            ("classroom", self._refresh_classroom),
            ("calendar", self._refresh_calendar),
            ("zoom", self._refresh_zoom),
            ("website", self._refresh_website),
            ("facebook", self._refresh_facebook),
            ("whatsapp", self._refresh_whatsapp_link),
        ):
            # Each source has its own clock.  A source that was read
            # moments ago -- by a question, or by the last pass -- is
            # skipped: reading SIMS again straight after it was read is
            # a sign-in for nothing.
            try:
                payload = self._read_source(user, name, reader, resolver)
            except Exception as error:  # noqa: BLE001 - one source failing is not a failure of the rest
                report["errors"][name] = str(error)[:200]
                continue
            if payload is not None:
                report["refreshed"].append(name)

        self._last[user.id] = time.time()

        # The corpus may hold a document the index has never seen: a page
        # collected for the first time, or a collection that arrived on a
        # machine whose index was built before it.  A document that is not
        # indexed is a document the assistant cannot cite, so the rebuild
        # is asked for when the index is behind the corpus -- not only
        # when a page happens to change.
        if self.settings is not None:
            try:
                from .knowledge import index_is_stale

                if index_is_stale(self.settings):
                    self._reindex()
            except Exception:  # noqa: BLE001 - the documents are written either way
                pass
        return report

    # -- the sources ----------------------------------------------------

    def refresh_for_question(
        self, user: Any, question: str = "", timeout: float = 25.0
    ) -> dict[str, Any]:
        """Pull the data this question needs, right now, and answer from it.

        The background thread keeps the record current while nobody is
        asking.  It is not enough on its own: a student who asks "what is
        my CGPA" two minutes after their result was entered must not be
        answered from a record that was read a quarter of an hour ago.

        So a question that arrives while the data is older than the
        freshness window triggers a read **before** the answer is
        built, and the answer is made from what came back.

        Three rules keep this from making the assistant slow:

        * **Only what the question needs is pulled.**  A question about
          the student's results does not wait for Google Classroom, and a
          question about the university website does not wait for SIMS.
        * **The pull is bounded.**  A source that does not answer within
          the timeout is given up on, and the answer is built from the
          record already held -- with a warning that it may be stale.
          A slow source must not turn a question into a hang.
        * **A failure is a failure, not an empty record.**  A source that
          fails to answer leaves the record it had, so a question is
          never answered from a record that was wiped by a timeout.
        """

        report: dict[str, Any] = {
            "refreshed": [],
            "errors": {},
            "stale": [],
            "at": time.time(),
        }
        wanted = self._sources_for(question)
        resolver = self.resolver_factory(user)

        readers = {
            "sims": self._refresh_sims,
            "classroom": self._refresh_classroom_for_question,
            "calendar": self._refresh_calendar,
            "zoom": self._refresh_zoom,
            "website": self._refresh_website,
            "facebook": self._refresh_facebook,
            "whatsapp": self._refresh_whatsapp_link,
        }
        freshness_budget = max(1.0, float(timeout))
        stale_candidates = [name for name in wanted if name in readers]
        due = [
            n
            for n in wanted
            if n in readers and self._source_due(user, n, max_wait=freshness_budget)
        ]

        # Nobody named a source: the website is only being checked for new
        # notices.  Read it behind the answer instead of in front of it.
        if due == ["website"] and not self._names_website(question):
            self._read_behind(user, resolver)
            due = []
            stale_candidates = []

        # Separate services are read at the same time, so the wait is the
        # slowest one rather than the sum.  The Google sources share a
        # sign-in, so they still take turns.
        groups: dict[str, list[str]] = {}
        for name in due:
            key = "google" if name in ("classroom", "calendar") else name
            groups.setdefault(key, []).append(name)

        outcomes: dict[str, tuple[Any, Exception | None]] = {}

        def read(names: list[str]) -> None:
            for name in names:
                try:
                    payload = self._read_source(
                        user,
                        name,
                        readers[name],
                        resolver,
                        timeout,
                        max_age=freshness_budget,
                    )
                    outcomes[name] = (payload, None)
                except Exception as error:  # noqa: BLE001 - one source failing is not a failure of the rest
                    outcomes[name] = (None, error)

        jobs = list(groups.values())
        threads = [threading.Thread(target=read, args=(j,), daemon=True) for j in jobs[1:]]
        for thread in threads:
            thread.start()
        if jobs:
            read(jobs[0])
        for thread in threads:
            thread.join()

        for name in due:
            payload, error = outcomes[name]
            if error is not None:
                report["errors"][name] = str(error)[:200]
                report["stale"].append(name)
                continue
            if payload is not None:
                report["refreshed"].append(name)

        for name in stale_candidates:
            if name in report["refreshed"] or name in report["stale"]:
                continue
            if self._cached_record_is_stale(user, name, freshness_budget):
                report["stale"].append(name)

        self._last[user.id] = time.time()
        return report

    def _names_website(self, question: str) -> bool:
        lowered = (question or "").lower()
        return any(w in lowered for w in ("website", "notice", "circular", "page", "site"))

    def _read_behind(self, user: Any, resolver: Any) -> None:
        """Read the website on its own thread, one read per student at a time."""

        key = getattr(user, "id", 0)
        with self._lock:
            busy = self.__dict__.setdefault("_behind", set())
            if key in busy:
                return
            busy.add(key)

        def run() -> None:
            try:
                self._read_source(user, "website", self._refresh_website, resolver)
            except Exception:  # noqa: BLE001 - the copy already held still answers
                pass
            finally:
                with self._lock:
                    busy.discard(key)

        threading.Thread(target=run, name="campus-pu-website", daemon=True).start()

    def _read_within(
        self, reader: Callable[..., Any], user: Any, resolver: Any, timeout: float
    ) -> Any:
        """Run one reader, giving up on it if it takes too long.

        The reader runs on its own thread so that a source which never
        answers cannot hold the question hostage.  A thread still running
        when the timeout passes is left to finish and its result is
        thrown away -- it is a daemon thread, so it cannot keep the
        process alive.
        """

        result: dict[str, Any] = {}

        def run() -> None:
            try:
                result["payload"] = reader(user, resolver)
            except Exception as error:  # noqa: BLE001 - reported by the caller
                result["error"] = error

        worker = threading.Thread(target=run, name="campus-pu-pull", daemon=True)
        worker.start()
        worker.join(timeout=max(1.0, float(timeout)))
        if worker.is_alive():
            raise RefreshError(
                f"the source did not answer within {timeout:.0f} seconds"
            )
        if "error" in result:
            raise result["error"]
        return result.get("payload")

    def _sources_for(self, question: str) -> list[str]:
        """Which sources this question needs.

        The words that name a source are the ones a student uses for it:
        "my result", "my CGPA" and "my course" mean SIMS; "my assignment"
        means Classroom; "the university website" and "notice" mean the
        website; "the group" means WhatsApp.
        """

        lowered = (question or "").lower()
        wanted: list[str] = []

        sims_words = (
            "cgpa", "gpa", "result", "results", "grade", "grades", "mark",
            "marks", "transcript", "credit", "credits", "fee", "fees",
            "schedule", "timetable", "routine", "exam", "examination",
            "course", "courses", "registered", "register", "attendance",
            "class", "classes", "balance", "semester", "account",
            # "due" is not in this list.  "When is my assignment due?" is
            # a question about Classroom, and matching it to SIMS made
            # every question about a deadline wait for a sign-in.
            # The words that do mean the fee are here.
            "outstanding", "arrears", "payment", "owe",
        )
        classroom_words = (
            "assignment", "assignments", "homework", "classroom", "deadline",
            "submission", "quiz", "coursework",
        )
        website_words = (
            "website", "notice", "notices", "circular", "circulars", "page",
            "pages", "site",
        )
        whatsapp_words = ("whatsapp", "group", "group chat", "message", "messages")
        calendar_words = ("meeting", "meetings", "appointment", "calendar", "event")
        zoom_words = ("zoom", "video call", "video meeting")

        def mentions(words: tuple[str, ...]) -> bool:
            return any(word in lowered for word in words)

        if mentions(sims_words):
            wanted.append("sims")
        if mentions(classroom_words):
            wanted.append("classroom")
        if mentions(website_words):
            wanted.append("website")
        if mentions(whatsapp_words):
            wanted.append("whatsapp")
        if mentions(calendar_words):
            wanted.append("calendar")
        if mentions(zoom_words):
            wanted.append("zoom")
        # A question that names no source at all is a question about the
        # documents.  The website is where new notices appear, so it is
        # the one source worth pulling for them.
        if not wanted:
            wanted.append("website")
        return wanted

    def _refresh_whatsapp_link(self, user: Any, resolver: Any) -> dict[str, Any] | None:
        """The messages that arrived on the linked phone.

        The phone is linked by a QR code and the bridge that does the
        linking writes what it receives to a file.  Those messages are
        kept with the account they belong to, in the same record the
        webhook deliveries go into, so the answering path reads one
        place whichever door the messages came through.

        Nothing is stored when nothing arrived.  An empty record would
        be indistinguishable from a student with no messages.
        """

        link = self.whatsapp_link
        if link is None:
            return None
        # The phone belongs to the account that linked it, and to no other
        # account: a phone is somebody's own, and the messages in it are
        # theirs.  Without this the messages went to every account on
        # the machine, which is not a thing a student would want.
        owner = self.store.phone_owner()
        if owner is None or owner.id != getattr(user, "id", None):
            return None
        messages = link.new_messages()
        # The files that came with the messages are read and remembered
        # whichever way they arrived: the ones the linked phone dropped
        # in its folder, and the ones Meta's webhook delivered.
        media = self._remember_media(user)
        if not messages and not media:
            return None

        stored = self.store.get_record(user, WHATSAPP_KEY) or {}
        kept = list(stored.get("messages") or [])
        # The names of the groups, by their identifiers, so that a message
        # which carries only an identifier is written with the name the
        # student knows it by.
        linked_groups = self._linked_groups()
        names = whatsapp_api.group_names(linked_groups)
        # A message is kept once.  The history the phone pushes and the
        # live feed overlap -- a message that arrived while the bridge
        # was running can also be in the history -- and the id is the
        # same in both, so it is what tells them apart.
        seen = {
            str(message.get("id") or "")
            for message in kept
            if str(message.get("id") or "")
        }
        for message in messages:
            identifier = str(message.get("id") or "")
            if identifier and identifier in seen:
                continue
            if identifier:
                seen.add(identifier)
            kept.append(
                {
                    "id": identifier,
                    # The name of the person who sent it, and the
                    # name of the group it was sent in.  An
                    # identifier is never a name: the student
                    # cannot look it up, and it says nothing about
                    # which class the message was about.
                    "from": whatsapp_api.sender_name(message),
                    "group": whatsapp_api.group_name(message, names),
                    "group_id": str(message.get("group_id") or ""),
                    "text": str(message.get("text") or ""),
                    "timestamp": str(message.get("timestamp") or ""),
                    # "history" for a message the phone pushed from its
                    # past, "live" for one that arrived just now.
                    "kind": str(message.get("kind") or ""),
                }
            )
        if len(kept) > WHATSAPP_MESSAGE_LIMIT:
            kept = kept[-WHATSAPP_MESSAGE_LIMIT:]

        # The messages that were kept before may carry only the group's
        # identifier: the phone pushed them before the names were known,
        # and an identifier is not a name.  They are read with the name
        # the student knows the group by.
        for message in kept:
            if isinstance(message, dict):
                message["group"] = whatsapp_api.group_name(message, names)
                message["from"] = whatsapp_api.sender_name(message)

        # The class links inside those messages.  A teacher posts the
        # sheet of a class, or the meeting of a class, and the student
        # wants to be told when it happens and to be able to ask for
        # it afterwards.
        #
        # Every message that is kept is looked at, and not only the new
        # ones: the phone pushes the whole history the first time, and
        # the sheet that was posted last week is in it.
        class_links = []
        for message in kept:
            class_links.extend(class_links_api.links_in(message))
        links = class_links_api.keep(stored.get("class_links") or [], class_links)

        # The groups the phone is in, not only the ones that have said
        # something: a group the student is in and that has been quiet
        # is still one of their groups, and "which groups am I in?" has
        # to answer it.
        groups = []
        for message in kept:
            group = str(message.get("group") or "")
            if group and group not in groups:
                groups.append(group)
        for group in linked_groups:
            name = str(group.get("name") or "")
            if name and name not in groups:
                groups.append(name)

        # The messages the university would want to be searchable: the
        # ones from this university's own groups that name a course of
        # it.  They are written into the corpus as the student's own
        # material, so they are citable, versioned and removable like
        # everything else the student supplies -- and the index is
        # rebuilt when they change, so the assistant learns what the
        # groups said without being asked to.
        self._write_group_messages(user, kept)

        # The files that arrived, with an extract of what they say.  The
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
                # The class links the teachers sent: the sheets, the
                # meetings and the Zoom rooms.  They are kept here so
                # that the assistant can be asked for one, and so that
                # PUPA can say when a new one arrives.
                "class_links": links,
                # When the record was read.  The answering path checks
                # it before it uses the record, and a record without it
                # looks stale for ever -- which is how 118 messages of
                # history sat in the record and the assistant still said
                # that no message had arrived.
                "_fetched_at": time.time(),
            },
        }

    def _remember_media(self, user: Any) -> list[dict[str, Any]]:
        """The files that arrived, read and remembered.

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
        """

        if self.settings is None:
            return []
        link = self.whatsapp_link
        if link is None:
            return []
        directory = getattr(link, "media_dir", None)
        if directory is None:
            return []
        try:
            self._download_pending_media(user, directory)
            from . import media_memory

            types = self._media_types()
            arrived = media_memory.remember_arrived(
                self.settings, directory, types=types
            )
            # The files that were read on an earlier pass are still files
            # that arrived, and the record has to hold them.
            arrived.extend(media_memory.remembered_files(self.settings, directory, types=types))
            return arrived
        except Exception:  # noqa: BLE001 - a file that cannot be read is not a failure
            return []

    def _media_types(self) -> dict[str, str]:
        """What each file that arrived was, by the name it arrived under.

        A file that came on a phone often has no name of its own, and a
        name with no extension says nothing about what the file is.  The
        bridge was told, so the bridge's own record is asked -- the type
        it was given is the type the file is read as.
        """

        link = self.whatsapp_link
        if link is None:
            return {}
        found: dict[str, str] = {}
        try:
            messages = link.all_messages()
        except Exception:  # noqa: BLE001 - the phone is optional
            return {}
        for message in messages or []:
            if not isinstance(message, dict):
                continue
            name = str(message.get("media_name") or "")
            mime = str(message.get("media_type") or "")
            if name and mime:
                found[name] = mime
        return found

    def _download_pending_media(self, user: Any, directory: Any) -> int:
        """Fetch the files that Meta's webhook delivered.

        A delivery that carries a picture or a document gives an id and
        not the file itself.  The file is fetched, put in the folder the
        other files arrive in, and read from there like any other.
        """

        stored = self.store.get_record(user, WHATSAPP_KEY) or {}
        messages = list(stored.get("messages") or [])
        if not messages:
            return 0
        pending = []
        for message in messages:
            media = message.get("media")
            if not isinstance(media, dict):
                continue
            identifier = str(media.get("id") or "")
            if not identifier or media.get("saved"):
                continue
            pending.append((message, media, identifier))
        if not pending:
            return 0

        credentials = self.store.connector_for(user, "whatsapp") or {}
        extra = credentials.get("extra") or {}
        token = str(extra.get("access_token") or "")
        number_id = str(extra.get("phone_number_id") or "")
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
                name or media.get("filename") or f"{identifier}.bin", mime
            )
            try:
                (folder / safe).write_bytes(data)
            except OSError:
                continue
            media["saved"] = True
            media["filename"] = safe
            media["mimetype"] = mime or media.get("mimetype", "")
            fetched += 1
        if fetched:
            self.store.set_record(user, WHATSAPP_KEY, stored)
        return fetched

    def _linked_groups(self) -> list[dict[str, Any]]:
        """The groups the linked phone is in, with their names."""

        link = self.whatsapp_link
        if link is None:
            return []
        try:
            groups = link.status().group_list
        except Exception:  # noqa: BLE001 - the phone is optional
            return []
        return [group for group in groups or [] if isinstance(group, dict)]

    def _write_group_messages(self, user: Any, messages: list[dict[str, Any]]) -> bool:
        """Put the university's own group messages into the corpus.

        Only the messages from a group that is **this university's** and
        that name a **course code** of it are written: a group that is
        somebody else's is not evidence about this student's course, and
        a message that names no course is chatter.

        The document has one fixed name and its contents are replaced
        when they change, so the corpus holds the latest of the group's
        messages and not a new copy of it every minute.  The index is
        rebuilt when the contents changed, which is the last step of the
        ingestion pipeline: records become documents, documents become
        chunks, chunks become embeddings.
        """

        if self.settings is None:
            return False
        try:
            from .knowledge import manual_dir

            university = whatsapp_api.university_groups(messages)
            kept = [
                message
                for message in messages
                if str(message.get("group") or "") in university
                and whatsapp_api.is_university_message(
                    message, group_is_university=True
                )
            ]
            if not kept:
                return False

            lines = ["# WhatsApp groups: this university's courses", ""]
            for message in kept:
                who = whatsapp_api.sender_name(message)
                group = str(message.get("group") or "")
                when = str(message.get("timestamp") or "")
                text = str(message.get("text") or "")
                head = f"**{who}**"
                if group:
                    head += f" in *{group}*"
                if when:
                    head += f" ({when})"
                lines += [f"{head}: {text}", ""]
            lines += [
                "**Provenance:** Supplied by the student from their linked "
                "phone. These are messages from this university's own "
                "groups that name a course of it. They are the student's "
                "own material, not the university's official documents.",
                "",
            ]
            body = "\n".join(lines)

            directory = manual_dir(self.settings) / "documents"
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / "whatsapp-university-groups.md"
            previous = path.read_text(encoding="utf-8") if path.exists() else ""
            if previous == body:
                return False
            path.write_text(body, encoding="utf-8")
            write_json(
                path.with_suffix(path.suffix + ".meta.json"),
                {
                    "title": "WhatsApp groups: this university's courses",
                    "authority": "supplied",
                    "url": "the student's linked phone",
                    "publisher": "Supplied by the student",
                    "notes": (
                        "The messages from this university's own groups that "
                        "name a course of it, as they arrived on the "
                        "student's linked phone."
                    ),
                    "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
                    "kind": "document",
                },
            )
        except Exception:  # noqa: BLE001 - the messages are still in the record
            return False
        self._reindex()
        return True

    def _refresh_sims(self, user: Any, resolver: Any) -> dict[str, Any] | None:
        """Read the SIMS record, if SIMS is connected.

        A read that produced no facts is *not* stored: an empty record
        would be indistinguishable from a student who has no results,
        and the next question would be answered with it.  The failure is
        reported instead, and the next attempt tries again.
        """

        credentials = self.store.connector_for(user, "sims")
        if not credentials or not credentials.get("secret"):
            return None
        payload = resolver.fetch_sims(credentials)
        facts = payload.get("facts") or []
        if not facts:
            detail = "; ".join(payload.get("errors") or [])
            raise RefreshError(
                "SIMS signed in, but no record could be read from it."
                + (f" Details: {detail}" if detail else "")
            )
        payload["_fetched_at"] = time.time()
        return {"key": SIMS_KEY, "payload": payload}

    def _refresh_classroom(self, user: Any, resolver: Any) -> dict[str, Any] | None:
        """Read every OAuth-backed Google Classroom without partial accounts.

        Password-session accounts are read by the browser-backed
        question-time path.  A background pass waits for that path rather
        than replacing a complete joined record with only its OAuth
        accounts.  Coursework and the student's own submission state are
        read separately for each course.
        """

        connections_of = getattr(resolver, "_google_connections", None)
        token_for = getattr(resolver, "_google_access_token", None)
        if not callable(connections_of) or not callable(token_for):
            return None
        connections = connections_of()
        if not connections:
            return None
        tokens = [
            (slot, token_for(slot))
            for slot, _data in connections
        ]
        if any(not token for _slot, token in tokens):
            # Do not write a partial snapshot when a connected account
            # needs the browser-backed session reader.
            return None

        courses: list[dict[str, Any]] = []
        failures: list[str] = []
        for _slot, token in tokens:
            for course in google_api.courses(token):
                course_id = course.get("id", "")
                course_name = course.get("name", "a course")
                entry = {
                    "id": course_id,
                    "name": course.get("name", ""),
                    "section": course.get("section", ""),
                    "teacher": course.get("teacher", ""),
                    "assignments": [],
                    "error": "",
                }
                try:
                    for work in google_api.coursework(token, course_id):
                        entry["assignments"].append(
                            {
                                "title": work.get("title", ""),
                                "due": work.get("due") or "",
                                # The courseWork state is publication state,
                                # not the student submission status.
                                "state": "",
                                "link": work.get("link", ""),
                                "submission_state": "",
                                "assigned": work.get("assigned"),
                                "max_points": work.get("max_points"),
                            }
                        )
                except google_api.GoogleError as error:
                    entry["error"] = str(error)[:160]
                    failures.append(f"{course_name}: {error}")
                try:
                    for submission in google_api.submissions(token, course_id):
                        for work in entry["assignments"]:
                            if work.get("title") != submission.get("title"):
                                continue
                            work["submission_state"] = submission.get("state") or ""
                            if submission.get("assigned") is not None:
                                work["assigned"] = submission["assigned"]
                            break
                except google_api.GoogleError as error:
                    detail = f"the submissions could not be read ({error})"
                    entry["error"] = (entry["error"] + " " if entry["error"] else "") + detail
                    failures.append(f"{course_name}: {detail}")
                courses.append(entry)
        payload = {
            "courses": courses,
            "errors": failures,
            "_fetched_at": time.time(),
        }
        return {"key": CLASSROOM_KEY, "payload": payload}

    def _refresh_classroom_for_question(
        self, user: Any, resolver: Any
    ) -> dict[str, Any] | None:
        """Use a page-backed Classroom read on demand for password sessions."""

        payload = self._refresh_classroom(user, resolver)
        if payload is not None:
            return payload
        fetch = getattr(resolver, "_fetch_classroom_record", None)
        if not callable(fetch):
            return None
        record = fetch()
        if not isinstance(record, dict):
            return None
        return {"key": CLASSROOM_KEY, "payload": record}

    def _refresh_calendar(self, user: Any, resolver: Any) -> dict[str, Any] | None:
        """Read the upcoming calendar events."""

        token = resolver._google_access_token()
        if not token:
            # As with the classroom: the session is read in a browser,
            # and the answering path is where that happens.
            return None
        events = google_api.upcoming_events(token)
        payload = {"events": events, "_fetched_at": time.time()}
        return {"key": CALENDAR_KEY, "payload": payload}

    def _refresh_zoom(self, user: Any, resolver: Any) -> dict[str, Any] | None:
        """Read the upcoming Zoom meetings, if Zoom is connected."""

        credentials = resolver._zoom_credentials()
        if not credentials.configured():
            return None
        meetings = zoom_api.list_meetings(credentials)
        payload = {"meetings": meetings, "_fetched_at": time.time()}
        return {"key": ZOOM_KEY, "payload": payload}

    # -- the website and the Facebook page ------------------------------
    def _refresh_website(self, user: Any, resolver: Any) -> dict[str, Any] | None:
        """Collect the university pages the student watches.

        The SHA-256 of a page's text decides whether anything is written
        again: a page that has not changed produces no new document and
        no new version, and a page that has changed produces both.  The
        record -- the hashes, the timestamps and the earlier versions of
        the text -- is kept in the student's own profile, and the current
        text goes into the corpus where it can be cited.
        """

        credentials = self.store.connector_for(user, "website")
        if not credentials:
            return None
        extra = credentials.get("extra") or {}
        urls = [url for url in (extra.get("urls") or []) if url]
        if not urls:
            urls = list(web_api.DEFAULT_URLS)

        previous = self.store.get_record(user, WEBSITE_KEY) or {}
        pages, changed = web_api.collect(
            urls,
            corpus_dir=self.settings.corpus_dir,
            root=self.settings.root,
            previous=previous,
        )
        for page in pages:
            if page.url in changed:
                page.document = web_api.save_page(
                    page, self.settings.corpus_dir, root=self.settings.root
                )

        payload = web_api.record_payload(pages, previous)
        payload["_fetched_at"] = time.time()
        payload["changed"] = changed
        if changed:
            self._reindex()
        return {"key": WEBSITE_KEY, "payload": payload}

    def _refresh_facebook(self, user: Any, resolver: Any) -> dict[str, Any] | None:
        """Collect the posts of the Facebook page the student watches.

        A post that has already been collected is not written again; a
        post that is new, or one whose text has been edited, becomes a
        document of its own.
        """

        credentials = self.store.connector_for(user, "facebook")
        if not credentials or not credentials.get("secret"):
            return None
        extra = credentials.get("extra") or {}
        page = credentials.get("account") or extra.get("page") or ""
        token = credentials.get("secret") or extra.get("access_token") or ""

        previous = self.store.get_record(user, FACEBOOK_KEY) or {}
        known = previous.get("posts") or {}
        posts = facebook_api.fetch_posts(page, token)

        fresh = 0
        for post in posts:
            if known.get(post.id, {}).get("sha256") == facebook_api.post_hash(post):
                # The same post, unchanged: no new document.
                continue
            post.document = facebook_api.post_document(
                post, corpus_dir=self.settings.corpus_dir, root=self.settings.root
            )
            fresh += 1

        payload = facebook_api.record_payload(posts, previous)
        payload["_fetched_at"] = time.time()
        payload["new_posts"] = fresh
        if fresh:
            self._reindex()
        return {"key": FACEBOOK_KEY, "payload": payload}

    def _reindex(self) -> None:
        """Rebuild the index in the background, after a document changed.

        The rebuild is the last step of the paper's ingestion pipeline:
        records become documents, documents become chunks, chunks become
        embeddings.  It runs in the background because it takes seconds
        and a question must not wait for it.
        """

        if self.settings is None:
            return
        try:
            from .knowledge import schedule_reindex

            schedule_reindex(self.settings)
        except Exception:  # noqa: BLE001 - the documents are written either way
            pass

    # -- WhatsApp --------------------------------------------------------

    def store_whatsapp_message(
        self, user: Any, message: dict[str, Any]
    ) -> bool:
        """Keep one incoming WhatsApp message with its owner's record.

        The message is stored under the account it belongs to, so the
        student who received it is the only one who can be shown it.
        The list is capped, because a group produces a lot of traffic
        and the recent part is what an answer needs.
        """

        if user is None:
            return False
        stored = self.store.get_record(user, WHATSAPP_KEY) or {}
        messages = list(stored.get("messages") or [])
        messages.append(message)
        if len(messages) > WHATSAPP_MESSAGE_LIMIT:
            messages = messages[-WHATSAPP_MESSAGE_LIMIT:]
        self.store.set_record(
            user,
            WHATSAPP_KEY,
            {"messages": messages, "_fetched_at": time.time()},
        )
        # A delivered webhook is an immediate update, not something the
        # next polling pass needs to rediscover.
        self._mark_source(user, "whatsapp")
        return True

    def whatsapp_messages(self, user: Any) -> list[dict[str, Any]]:
        """The WhatsApp messages kept for one account."""

        stored = self.store.get_record(user, WHATSAPP_KEY) or {}
        return list(stored.get("messages") or [])

    # -- the schedule ---------------------------------------------------

    def due(self, user: Any, interval: float) -> bool:
        """Whether this account is due to be refreshed again."""

        with self._lock:
            last = self._last.get(getattr(user, "id", 0))
        if last is None:
            return True
        return (time.time() - last) >= interval

    def snapshot(self) -> dict[str, Any]:
        """What the assistant knows about its own reading, right now.

        This is the difference between an assistant that says it is
        working and one that is.  A student looking at a chat page
        cannot tell a live assistant from a dead one by reading the
        answers -- both look finished -- so the page asks this and shows
        the answer: which sources have been read, when the last one was
        read, and how long ago that was.  A record that was read two
        seconds ago is a record that is current, and the page can say
        so instead of leaving the student to believe it.

        """

        with self._lock:
            sources: dict[str, dict[str, Any]] = {}
            for (user_id, name), read_at in self._last_source.items():
                # The most recent read of a source is the one the student
                # is told about: a source is read the same way for every
                # account, so the newest clock is the honest one.
                seen = sources.get(name)
                if seen is None or read_at > seen["read_at"]:
                    sources[name] = {
                        "read_at": read_at,
                    }
        return {
            "interval": SOURCE_INTERVALS,
            "modes": SOURCE_MODES,
            "sources": sources,
            "last_report": self._last_report,
        }

    def refresh_due_accounts(self, interval: float) -> list[dict[str, Any]]:
        """Refresh every account that has connectors and is due."""

        reports: list[dict[str, Any]] = []
        for user in self.store.list_users():
            if not self.store.connector_names(user):
                continue
            if not self.due(user, interval):
                continue
            try:
                report = self.refresh_user(user)
            except Exception as error:  # noqa: BLE001 - one account failing is not a failure of the rest
                reports.append({"user_id": user.id, "error": str(error)[:200]})
                continue
            reports.append({"user_id": user.id, **report})
        # The last pass is kept with its own time, because the page asks
        # whether the assistant is alive and "it answered three times and
        # the third was two seconds ago" is an answer a student can act on.
        with self._lock:
            self._last_report = {
                "at": time.time(),
                "passes": self._passes + 1,
                "accounts": len(reports),
            }
            self._passes += 1
        return reports


class PhoneWatcher:
    """Keep the linked phone's messages current on a fast local path.

    Remote sources have no push subscription configured in this local app
    and use source-specific polling plus question-time reads. The phone's
    local bridge is different: new messages can arrive at any moment, so
    its own watcher checks frequently, while Cloud API webhook deliveries
    are stored immediately.

    The bridge is watched as well.  It is a child process, and child
    processes die for reasons that have nothing to do with the service:
    the phone went off the network, the machine slept, node was
    updated.  A link that is only alive while somebody is looking at the
    panel is not a link, so the bridge is started again when it is
    found dead -- and the session is on disk, so it comes back without
    anybody scanning anything.
    """

    def __init__(self, refresher: Refresher, interval: float = 1.0) -> None:
        self.refresher = refresher
        self.interval = max(0.25, float(interval))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        #: How many times the bridge has been started again.  It is here
        #: to be looked at: a bridge that keeps dying is a bridge that
        #: needs something said about it.
        self.restarts = 0

    def start(self) -> None:
        """Start the thread.  Starting it twice does nothing."""

        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._run, name="campus-pu-phone", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Ask the thread to finish, and wait for it to finish.

        Waiting matters for the same reason it matters for the other
        thread: the thread reads the account database, and a service
        that closes the database while the thread is still reading it
        would leave the file locked on the machine for good.
        """

        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=5.0)

    def _run(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                self._pass()
            except Exception:  # noqa: BLE001 - the thread must survive a bad pass
                pass
            # Keep the configured interval start-to-start; waiting a full
            # interval after a slow pass would silently make the cadence
            # longer than the setting. If a pass overruns, start the next
            # one immediately, while the stop event remains responsive.
            remaining = max(0.0, self.interval - (time.monotonic() - started))
            self._stop.wait(remaining)

    def _pass(self) -> None:
        """One turn: keep the bridge alive, then read what came in."""

        link = self.refresher.whatsapp_link
        if link is None:
            return
        owner = self.refresher.store.phone_owner()
        if owner is None:
            # No account owns a phone on this machine, so there is
            # nothing to read and no bridge to keep.
            return
        if not link.running:
            # The bridge is not running.  The session is on disk, so it
            # comes back by itself: there is no code to scan and nothing
            # for the student to do.
            link.resume()
            self.restarts += 1
        self.refresher.refresh_phone()


class BackgroundRefresher:
    """Check connected accounts for sources due on their own schedules.

    The account scan is lightweight; each source has a separate background
    cadence, while the linked phone uses its faster local watcher and
    question-time reads refresh named sources when their cache is old.
    Remote services can still be slow, unavailable, or rate-limited.
    """

    def __init__(self, refresher: Refresher, interval: float = 10.0) -> None:
        self.refresher = refresher
        #: This is only the account-scan cadence; per-source remote fetch
        #: intervals are defined separately, and the local phone watcher has
        #: its own faster cadence. Keep a small floor to avoid a busy loop.
        self.interval = max(2.0, float(interval))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the thread.  Starting it twice does nothing."""

        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._run, name="campus-pu-refresh", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Ask the thread to finish, and wait for it to finish.

        Waiting matters: the thread reads the account database, and a
        service that closes the database while the thread is still
        reading it would either fail the read or -- worse -- reopen the
        file it had just closed, leaving it locked on the machine after
        the service has stopped.
        """

        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=5.0)

    def _run(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                self.refresher.refresh_due_accounts(self.interval)
            except Exception:  # noqa: BLE001 - the thread must survive a bad pass
                pass
            # Keep the configured interval start-to-start. A slow pass
            # consumes its own time instead of adding a second full wait.
            # If it overruns, the next pass starts immediately.
            remaining = max(0.0, self.interval - (time.monotonic() - started))
            self._stop.wait(remaining)


def match_webhook_owner(
    store: Any, phone_number_id: str
) -> Any:
    """The account a WhatsApp webhook delivery belongs to."""

    return store.user_for_whatsapp_number(phone_number_id)


def parse_webhook_messages(payload: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """The messages in a webhook delivery, each with its number id.

    The phone number id travels with the message because the delivery
    that carried it is the only thing that says which business number
    -- and therefore which student -- it came from.
    """

    results: list[tuple[str, dict[str, Any]]] = []
    for entry in payload.get("entry", []) or []:
        number_id = str(entry.get("id", "")).strip()
        for change in entry.get("changes", []) or []:
            value = change.get("value") or {}
            for message in value.get("messages", []) or []:
                text = (message.get("text") or {}).get("body", "")
                if not text:
                    continue
                results.append(
                    (
                        number_id,
                        {
                            "from": message.get("from", ""),
                            "group": (message.get("context") or {}).get("id", ""),
                            "text": text,
                            "timestamp": message.get("timestamp", ""),
                        },
                    )
                )
    return results


__all__ = [
    "BackgroundRefresher",
    "CALENDAR_KEY",
    "CLASSROOM_KEY",
    "Refresher",
    "RefreshError",
    "SIMS_KEY",
    "WHATSAPP_KEY",
    "ZOOM_KEY",
    "match_webhook_owner",
    "parse_webhook_messages",
    "whatsapp_api",
]
