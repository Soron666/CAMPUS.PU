"""PUPA's panel: what she knows about you, and what she does about it.

Four changes to the page, all of them about the same thing -- the
assistant is not a search box with a mascot next to it, it is something
that knows the student.

1. **A panel for PUPA.**  What she has been told about the student, the
   reminders that are waiting, what is worth attention right now, and
   the conversations she has kept.  One call, so the panel and the page
   cannot disagree about any of it.

2. **A reminder can be set from the page.**  "What to be reminded of"
   and "when", in the student's own words.  A line with no time in it is
   refused by the server rather than guessed at.

3. **The surprise.**  PUPA does something small on her own now and then:
   a true thing about the student's own data, or a drawing of a cat.
   The server decides when -- once a day -- and the page asks.

4. **The panel's own map is cleaned.**  It carried the same four keys
   four times over, left by an earlier splice.  It worked, because the
   last one wins, but it was four assignments pretending to be one.

The file is spliced rather than rewritten: the web files are CRLF and
must stay that way, and the splices are idempotent so that running this
twice changes nothing the second time.

Every backslash in here is built with ``chr(92)``.  That is not a style
choice: this file is written by a tool that turns a pair of backslashes
into one, and a reminder form that lost its newline escape would be a
very small bug to find.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "campus_pu" / "api" / "web" / "index.html"
CSS = ROOT / "campus_pu" / "api" / "web" / "styles.css"
JS = ROOT / "campus_pu" / "api" / "web" / "app.js"

#: A backslash, built rather than written.
B = chr(92)
#: The newline escape, in JavaScript.
NL = B + "n"


def read(path: Path) -> tuple[str, bool]:
    """The file as text, with the line endings taken out, and its BOM."""

    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig" if bom else "utf-8")
    return text.replace("\r\n", "\n"), bom


def write(path: Path, text: str, bom: bool) -> None:
    """The file back, with the line endings put back."""

    out = text.replace("\n", "\r\n").encode("utf-8")
    if bom:
        out = b"\xef\xbb\xbf" + out
    path.write_bytes(out)


def swap(text: str, old: str, new: str, label: str, done: str = "") -> str:
    """Put the new text in place of the old, once.

    Running it twice changes nothing the second time.  The test for
    "already done" is a **marker** -- a piece of text that exists only
    after the change -- and not the new text itself: when the new text
    contains the old text, the new text is always "already there", and
    the splice would quietly do nothing while the file still carried the
    old text.  That is not a theoretical worry; it is what happened to
    the element map, which was left with four copies of three keys.
    """

    if done and done in text:
        return text
    if old not in text:
        raise SystemExit("could not find " + label)
    return text.replace(old, new, 1)


# ── the page ──────────────────────────────────────────────────────────

html, html_bom = read(HTML)
html = swap(
    html,
    """        <button class="mini-btn primary" id="accountBtn" title="Your account and your connections">Sign in</button>""",
    """        <button class="mini-btn" id="pupaBtn" title="What PUPA knows about you, your reminders and what matters">PUPA</button>
        <button class="mini-btn primary" id="accountBtn" title="Your account and your connections">Sign in</button>""",
    "the account button",
    done='id="pupaBtn"',
)
write(HTML, html, html_bom)


# ── the styles ────────────────────────────────────────────────────────

css, css_bom = read(CSS)

PANEL_CSS = """
/* ── PUPA's panel ────────────────────────────────────────────────────── */

.pupa-panel { display: flex; flex-direction: column; gap: 18px; }

.pupa-block { display: flex; flex-direction: column; gap: 8px; }

.pupa-block-head {
  font-size: 11px; font-weight: 700; letter-spacing: .06em;
  text-transform: uppercase; color: var(--text-muted);
}

.pupa-item {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 12px;
  background: var(--bg-raised);
  font-size: 12.5px; line-height: 1.55;
  color: var(--text-muted);
}

.pupa-item strong { color: var(--text); font-weight: 600; }
.pupa-item .pupa-why { color: var(--text-muted); font-size: 11.5px; }
.pupa-item .pupa-when { color: var(--accent-text); font-weight: 600; font-size: 11.5px; }

.pupa-reminder { display: flex; align-items: flex-start; gap: 10px; }
.pupa-reminder .pupa-reminder-body { flex: 1; min-width: 0; }
.pupa-reminder .mini-btn { flex: none; padding: 4px 9px; font-size: 11px; }

.pupa-empty { color: var(--text-muted); font-size: 12px; line-height: 1.6; }
"""

if ".pupa-panel" not in css:
    css = css.rstrip("\n") + "\n" + PANEL_CSS
write(CSS, css, css_bom)


# ── the page's script ─────────────────────────────────────────────────

js, js_bom = read(JS)

# The map of the elements had the same keys three times over -- three
# assignments pretending to be one -- and the cleanup took "main" with
# them.  "main" is what the walking lanes are measured against, so
# without it PUPA has nowhere to walk to and stands on the text.  The
# map is written out whole, once, with every key in it.
ELEMENT_MAP = """    main: document.querySelector(".main"),
    pupaFloor: document.getElementById("pupaFloor"),
    pupaPointer: document.getElementById("pupaPointer"),
    palette: document.getElementById("palette"),"""

ELEMENT_MAP_OLD_REPEATED = """    pupaFloor: document.getElementById("pupaFloor"),
    pupaPointer: document.getElementById("pupaPointer"),
    main: document.querySelector(".main"),
    pupaFloor: document.getElementById("pupaFloor"),
    pupaPointer: document.getElementById("pupaPointer"),
    pupaFloor: document.getElementById("pupaFloor"),
    pupaPointer: document.getElementById("pupaPointer"),
    main: document.querySelector(".main"),
    palette: document.getElementById("palette"),"""

ELEMENT_MAP_OLD_SINGLE = """    pupaFloor: document.getElementById("pupaFloor"),
    pupaPointer: document.getElementById("pupaPointer"),
    palette: document.getElementById("palette"),"""

if ELEMENT_MAP not in js:
    if ELEMENT_MAP_OLD_REPEATED in js:
        js = js.replace(ELEMENT_MAP_OLD_REPEATED, ELEMENT_MAP, 1)
    elif ELEMENT_MAP_OLD_SINGLE in js:
        js = js.replace(ELEMENT_MAP_OLD_SINGLE, ELEMENT_MAP, 1)
    else:
        raise SystemExit("could not find the map of the elements")

js = swap(
    js,
    """    palette: document.getElementById("palette"),
    paletteChips: document.getElementById("paletteChips")
  };""",
    """    palette: document.getElementById("palette"),
    paletteChips: document.getElementById("paletteChips"),
    pupaBtn: document.getElementById("pupaBtn")
  };""",
    "the end of the element map",
    done='pupaBtn: document.getElementById("pupaBtn")',
)

# The act list gains a surprise.
js = swap(
    js,
    """    { match: /^(lick|groom|clean yourself|wash)\\b/, act: "lick" }
  ];""",
    """    { match: /^(lick|groom|clean yourself|wash)\\b/, act: "lick" },
    { match: /^(surprise|surprise me)\\b/, act: "surprise" }
  ];""",
    "the list of things PUPA can do",
    done='act: "surprise"',
)

js = swap(
    js,
    """    } else if (act === "lick") {
      pupa.lick(3400);
      reply = "A cat has to keep herself tidy.";
      pupa.say("A cat has to keep herself tidy.", 3200);
    } else {""",
    """    } else if (act === "lick") {
      pupa.lick(3400);
      reply = "A cat has to keep herself tidy.";
      pupa.say("A cat has to keep herself tidy.", 3200);
    } else if (act === "surprise") {
      pollSurprise(true);
      reply = "Watch this.";
      pupa.say("Watch this.", 2600);
    } else {""",
    "the branch that handles licking",
    done='reply = "Watch this.";',
)

# The panel, the surprise, and the reminder form.
PANEL_JS = """
  // The surprise.
  //
  // PUPA does something small on her own now and then.  Whatever she
  // brings is either a true thing about the student's own data or a
  // drawing of a cat, so it can never be wrong.  The server decides
  // when: once a day, and never the same surprise twice in a row.
  //
  // The student can ask for one -- "@pupa surprise" -- and that one does
  // not use up the day's.
  function pollSurprise(fresh) {
    if (!fresh && document.hidden) return;
    var url = "/api/pupa/surprise" + (fresh ? "?fresh=1" : "");
    fetch(url, { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (!data.available || !data.surprise) return;
        var found = data.surprise;
        var text = "**" + (found.title || "PUPA") + "** " + found.text;
        if (found.art) text += "@NL@@NL@" + found.art;
        pupa.setState("happy");
        pupa.say(found.text, 8000);
        addPupaMessage(text);
        if (found.art_kind === "gift" || found.art_kind === "confetti") {
          pupa.setState("dancing");
          setTimeout(function () { pupa.setState("idle"); }, 4200);
        }
      })
      .catch(function () { /* the service is not answering; there is nothing to show */ });
  }

  // ── PUPA's panel ─────────────────────────────────────────────
  //
  // What she knows about the student, the reminders that are waiting,
  // what is worth attention right now, and the conversations she has
  // kept.  It is one call, so the panel and the page cannot disagree
  // about any of it.
  function openPupaPanel() {
    if (!state.user) {
      openAccountPanel();
      return;
    }
    openDrawer("PUPA", "What she knows about you");
    var body = elFrom("div", "pupa-panel");
    body.appendChild(elFrom("div", "pupa-empty", "Loading..."));
    el.drawerBody.appendChild(body);
    fetch("/api/pupa/panel", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) { renderPupaPanel(data); })
      .catch(function () {
        el.drawerBody.innerHTML = "";
        el.drawerBody.appendChild(
          elFrom("div", "pupa-empty", "The service is not answering.")
        );
      });
  }

  function renderPupaPanel(data) {
    el.drawerBody.innerHTML = "";
    var body = elFrom("div", "pupa-panel");

    // What she knows about the student.
    var about = elFrom("div", "pupa-block");
    about.appendChild(elFrom("div", "pupa-block-head", "What I know about you"));
    var facts = data.profile || [];
    if (!facts.length) {
      about.appendChild(elFrom("div", "pupa-empty",
        "Nothing yet. Tell me -- \\u201cremember my name is Rasel\\u201d -- and I will keep it."));
    } else {
      facts.forEach(function (fact) {
        var item = elFrom("div", "pupa-item");
        item.appendChild(elFrom("strong", null, escapeHtml(fact.key)));
        item.appendChild(document.createTextNode(" is " + escapeHtml(fact.value)));
        about.appendChild(item);
      });
    }
    body.appendChild(about);

    // The reminders.
    var reminders = elFrom("div", "pupa-block");
    reminders.appendChild(elFrom("div", "pupa-block-head", "Your reminders"));
    var waiting = (data.reminders || []).filter(function (item) { return !item.done; });
    if (!waiting.length) {
      reminders.appendChild(elFrom("div", "pupa-empty",
        "No reminders are waiting. Set one below."));
    } else {
      waiting.forEach(function (reminder) {
        var row = elFrom("div", "pupa-item pupa-reminder");
        var text = elFrom("div", "pupa-reminder-body");
        text.appendChild(elFrom("strong", null, escapeHtml(reminder.text)));
        text.appendChild(elFrom("div", "pupa-when", escapeHtml(momentOf(reminder.at))));
        row.appendChild(text);
        var drop = elFrom("button", "mini-btn", "Forget");
        drop.type = "button";
        drop.addEventListener("click", function () {
          api("/api/reminders/" + encodeURIComponent(reminder.id), { method: "DELETE" })
            .then(function () { openPupaPanel(); })
            .catch(function () { /* the service is not answering */ });
        });
        row.appendChild(drop);
        reminders.appendChild(row);
      });
    }
    reminders.appendChild(reminderForm());
    body.appendChild(reminders);

    // What is worth attention.
    var important = elFrom("div", "pupa-block");
    important.appendChild(elFrom("div", "pupa-block-head", "What matters right now"));
    var items = data.important || [];
    if (!items.length) {
      important.appendChild(elFrom("div", "pupa-empty",
        "Nothing stands out -- no deadline, no exam and no notice in your " +
        "classrooms or your groups."));
    } else {
      items.slice(0, 8).forEach(function (item) {
        var row = elFrom("div", "pupa-item");
        row.appendChild(elFrom("strong", null, escapeHtml(item.title)));
        if (item.why) {
          row.appendChild(elFrom("div", "pupa-why", escapeHtml(item.why)));
        }
        important.appendChild(row);
      });
    }
    body.appendChild(important);

    // The chats she has kept.
    var chats = elFrom("div", "pupa-block");
    chats.appendChild(elFrom("div", "pupa-block-head", "Earlier chats"));
    var kept = data.chats || [];
    if (!kept.length) {
      chats.appendChild(elFrom("div", "pupa-empty", "There are no earlier chats yet."));
    } else {
      kept.slice(0, 8).forEach(function (chat) {
        var row = elFrom("div", "pupa-item");
        row.appendChild(elFrom("strong", null, escapeHtml(chat.title || "(no title)")));
        chats.appendChild(row);
      });
    }
    body.appendChild(chats);

    el.drawerBody.appendChild(body);
  }

  // A moment, as a student reads it.
  function momentOf(stamp) {
    var when = new Date(Number(stamp) * 1000);
    if (isNaN(when.getTime())) return "no time";
    return when.toLocaleString(undefined, {
      day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit"
    });
  }

  // The form that sets a reminder.
  function reminderForm() {
    var form = elFrom("form", "account-form");
    var what = field("Remind me to", "pupaRemindWhat", "text",
      "submit the ENG 105 assignment");
    var when = field("When", "pupaRemindWhen", "text", "tomorrow at 11");
    var message = elFrom("div", "account-message");
    form.appendChild(what.label);
    form.appendChild(what.input);
    form.appendChild(when.label);
    form.appendChild(when.input);
    form.appendChild(message);
    var row = elFrom("div", "correction-row");
    var set = elFrom("button", "mini-btn primary", "Set the reminder");
    set.type = "submit";
    row.appendChild(set);
    form.appendChild(row);
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      message.textContent = "";
      set.disabled = true;
      api("/api/reminders", {
        method: "POST",
        body: { text: what.input.value.trim(), when: when.input.value.trim() }
      })
        .then(function (data) {
          what.input.value = "";
          when.input.value = "";
          if (data && data.detail) message.textContent = data.detail;
          openPupaPanel();
        })
        .catch(function (error) {
          message.textContent = (error && error.detail) || "The reminder could not be set.";
          set.disabled = false;
        });
    });
    return form;
  }
"""

js = swap(
    js,
    """  function pollNotices() {""",
    PANEL_JS.lstrip("\n") + """
  function pollNotices() {""",
    "the notices poll",
    done="function openPupaPanel()",
)

js = swap(
    js,
    """  el.accountBtn.addEventListener("click", openAccountPanel);""",
    """  el.accountBtn.addEventListener("click", openAccountPanel);
  if (el.pupaBtn) el.pupaBtn.addEventListener("click", openPupaPanel);""",
    "the account button's click",
    done="el.pupaBtn.addEventListener",
)

js = swap(
    js,
    """    learn.timers.push(setInterval(pollActivity, 120000));
    setTimeout(pollNotices, 5000);
    setTimeout(pollCorpus, 5000);
    setTimeout(pollActivity, 9000);""",
    """    learn.timers.push(setInterval(pollActivity, 120000));
    learn.timers.push(setInterval(pollSurprise, 1800000));
    setTimeout(pollNotices, 5000);
    setTimeout(pollCorpus, 5000);
    setTimeout(pollActivity, 9000);
    setTimeout(pollSurprise, 12000);""",
    "the timers",
    done="setInterval(pollSurprise",
)

js = js.replace("@NL@", NL)

write(JS, js, js_bom)

print("spliced the page, the styles and the script")
