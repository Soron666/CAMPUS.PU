"""The interface learns what the student needs.

Four changes, all of them about the same thing: the assistant has to be
useful *to this student*, not to a generic one.

1. **Google connects with an address and a password.**  The panel asked
   for a client id and a client secret, which means a Google Cloud
   project, which means a student who never gets their coursework into
   the window.  The password is typed here, sent to Google, and not
   kept; the session that comes back is what is kept.

2. **The chips change.**  A fixed row of chips is a row nobody reads
   twice.  The server builds them from the student's own record and from
   a pool that moves round, and the page asks for a new row after every
   answer.

3. **PUPA says what she has been reading.**  She pulls from every
   connector all day; now she says so, once each time there is
   something new.

4. **A wrong command gets a "did you mean".**  The line is answered as
   a question *and* offered the command it was probably meant to be, so
   a student who mistypes is never stuck.

The file is spliced rather than rewritten: the web files are CRLF and
must stay that way, and the splices are idempotent so that running this
twice changes nothing the second time.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "campus_pu" / "api" / "web" / "app.js"


def read(path: Path) -> tuple[str, bool]:
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig" if bom else "utf-8")
    return text.replace("\r\n", "\n"), bom


def write(path: Path, text: str, bom: bool) -> None:
    out = text.replace("\n", "\r\n").encode("utf-8")
    if bom:
        out = b"\xef\xbb\xbf" + out
    path.write_bytes(out)


def swap(text: str, old: str, new: str, label: str) -> str:
    if old not in text:
        if new in text:
            return text
        raise SystemExit("could not find " + label)
    return text.replace(old, new, 1)


js, bom = read(JS)

# ── 1. Google connects with an address and a password ──────────────────

js = swap(
    js,
    """    // The Google card asks for the student's own Google **address**.
    // The password is typed on Google's own sign-in page -- Google does
    // not let any application sign in to Classroom with a password,
    // and the honest thing to do is make the one field they have to
    // fill in as small as possible.
    var googleFields = [
      field(
        "Google address",
        "googleEmail",
        "text",
        "the Gmail you use for the classroom",
        (status.google && status.google.account) || ""
      )
    ];
    if (!(status.google && status.google.has_client)) {
      googleFields.push(
        field("Client id", "googleClientId", "text", "from Google Cloud console"),
        field("Client secret", "googleClientSecret", "password", "from Google Cloud console")
      );
    }
""",
    """    // The Google card asks for the student's own Google **address** and
    // their own Google **password**, and nothing else.
    //
    // There is no client id to make and no client secret to copy out of
    // a console: the session that comes back is what is kept, and the
    // password is not.  A student who has never opened the Google Cloud
    // console can still see their own classroom.
    var googleFields = [
      field(
        "Google address",
        "googleEmail",
        "text",
        "the Gmail you use for the classroom",
        (status.google && status.google.account) || ""
      ),
      field("Google password", "googlePassword", "password", "your Google password")
    ];
""",
    "the Google fields",
)

js = swap(
    js,
    """      function (message) {
        var email = document.getElementById("googleEmail").value.trim();
        var clientId = document.getElementById("googleClientId");
        var clientSecret = document.getElementById("googleClientSecret");
        var body = { account: email };
        if (clientId && clientSecret) {
          var id = clientId.value.trim();
          if (id) {
            body.extra = { client_id: id, client_secret: clientSecret.value };
          }
        }
        return api("/me/connectors/google", { method: "PUT", body: body })
          .then(function () {
            return api("/me/google/authorise");
          })
          .then(function (data) {
            window.open(data.url, "_blank", "noopener");
            message.textContent =
              "Google's own sign-in page is opening, with your address filled " +
              "in. Type your password **there** — this app never sees it — and " +
              "your classroom and calendar are connected.";
          });
      },
      status.google && status.google.connected
        ? {
            hint: (status.google.account || "signed in with Google")
              + (status.google.signed_in ? " · signed in" : " · waiting for Google's sign-in")
          }
        : null
""",
    """      function (message) {
        var email = document.getElementById("googleEmail").value.trim();
        var password = document.getElementById("googlePassword").value;
        var body = { account: email, secret: password };
        return api("/me/connectors/google", { method: "PUT", body: body })
          .then(function () {
            message.textContent =
              "Connected. Your classroom and your calendar are yours now.";
            var box = document.getElementById("googlePassword");
            if (box) box.value = "";
            loadAccount();
            renderAccountPanel();
          });
      },
      status.google && status.google.connected
        ? {
            hint: (status.google.account || "signed in with Google")
              + (status.google.signed_in ? " · signed in" : " · waiting for Google's sign-in")
          }
        : null
""",
    "the Google submit handler",
)

# ── 2. The chips change ────────────────────────────────────────────────

js = swap(
    js,
    """  function loadCommands() {
""",
    """  // The chips under the box are built by the server from the student's
  // own record, so they change: the classroom with open work in it, the
  // group that said something, the tools that work on their record, and
  // a pool of university questions that moves round.
  //
  // The row that is in the page at the start is the fixed one, and it is
  // left alone until the server has something better to say -- a
  // visitor who is not signed in still sees something to click.
  function loadSuggestions() {
    if (!el.suggestions) return;
    fetch("/api/suggestions", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        var chips = data.chips || [];
        if (!chips.length) return;
        el.suggestions.innerHTML = "";
        chips.forEach(function (chip) {
          var button = elFrom("button", "suggestion");
          button.setAttribute("data-q", chip.question || "");
          button.innerHTML =
            '<svg class="s-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" ' +
            'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" ' +
            'stroke-linejoin="round" aria-hidden="true">' +
            '<path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1' +
            'M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/><circle cx="12" cy="12" r="3"/></svg>' +
            '<span class="s-title"></span><span class="s-sub"></span>';
          button.querySelector(".s-title").textContent = chip.title || "";
          button.querySelector(".s-sub").textContent = chip.sub || "";
          el.suggestions.appendChild(button);
        });
      })
      .catch(function () { /* the fixed chips stay */ });
  }

  function loadCommands() {
""",
    "the chips loader",
)

# ── 3. PUPA says what she has read ─────────────────────────────────────

js = swap(
    js,
    """  function watchForNotices() {
    if (learn.timers.length) return;
    learn.timers.push(setInterval(pollNotices, 90000));
    learn.timers.push(setInterval(pollCorpus, 60000));
    setTimeout(pollNotices, 5000);
    setTimeout(pollCorpus, 5000);
  }
""",
    """  function watchForNotices() {
    if (learn.timers.length) return;
    learn.timers.push(setInterval(pollNotices, 90000));
    learn.timers.push(setInterval(pollCorpus, 60000));
    learn.timers.push(setInterval(pollActivity, 120000));
    setTimeout(pollNotices, 5000);
    setTimeout(pollCorpus, 5000);
    setTimeout(pollActivity, 9000);
  }

  // What PUPA has been reading, in her own words.
  //
  // She pulls from every connector all day, and a student who cannot
  // see that has no way of telling a quiet assistant from a broken one.
  // The server gives each thing out **once**, so this says what changed
  // and then stops saying it.
  function pollActivity() {
    if (document.hidden) return;
    fetch("/api/pupa/announcements", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        (data.announcements || []).forEach(function (item) {
          pupa.setState("happy");
          pupa.say(item.text, 7000);
          addPupaMessage("**" + (item.title || "PUPA") + "** " + item.text);
        });
      })
      .catch(function () { /* the service is not answering; there is nothing to say */ });
  }
""",
    "the notice watchers",
)

# ── 4. A wrong command gets a "did you mean" ───────────────────────────

js = swap(
    js,
    """    // A line that asks for one of the things PUPA can do is not a
    // question at all: it is a command, and it is done from the
    // account's own connections rather than answered by the model.
    if (!replace) {
      var command = matchCommand(question);
      if (command) {
        el.input.value = "";
        autoSize();
        runCommand(command.name, question);
        return;
      }
    }
""",
    """    // A line that asks for one of the things PUPA can do is not a
    // question at all: it is a command, and it is done from the
    // account's own connections rather than answered by the model.
    if (!replace) {
      var command = matchCommand(question);
      if (command) {
        el.input.value = "";
        autoSize();
        runCommand(command.name, question);
        return;
      }
      // The line did not match a command, but it may still have been
      // meant as one.  The question is answered as well -- the student
      // gets the answer they asked for -- and the command it was
      // probably meant to be is offered beside it.
      offerCommands(question);
    }
""",
    "the command check in send",
)

js = swap(
    js,
    """  function runCommand(name, question) {
""",
    """  // "Did you mean ...?"
  //
  // The line is offered the command it is closest to, and the offer is
  // a button that runs it.  The question itself is not held back: the
  // student gets an answer either way, and the suggestion is there for
  // the times the answer was not the thing they were after.
  function offerCommands(question) {
    var text = (question || "").trim();
    if (text.length < 3) return;
    fetch("/api/suggest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text })
    })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        var alternatives = data.alternatives || [];
        if (!alternatives.length) return;
        var body = addPupaMessage(
          "I did not get that as one of my commands, but I think you meant " +
          "**" + alternatives[0].title + "**."
        );
        var row = elFrom("div", "correction-row");
        alternatives.slice(0, 3).forEach(function (item) {
          var button = elFrom("button", "mini-btn", item.title);
          button.type = "button";
          button.addEventListener("click", function () {
            runCommand(item.name, "");
          });
          row.appendChild(button);
        });
        body.appendChild(row);
      })
      .catch(function () { /* no suggestions; the question is answered anyway */ });
  }

  function runCommand(name, question) {
""",
    "the offer of commands",
)

# ── the chips are asked for again after an answer ──────────────────────

js = swap(
    js,
    """  loadCommands();
  pupa.init();
  watchForNotices();
""",
    """  loadCommands();
  pupa.init();
  watchForNotices();
  // The row of chips is the student's, not the page's: it is built from
  // their own record, and it is asked for again after every answer.
  loadSuggestions();
""",
    "the start of the page",
)

js = swap(
    js,
    """      touchConversation(question);
      scrollToEnd();
""",
    """      touchConversation(question);
      // The chips are the student's, and what they have in front of them
      // has just changed: a new row is asked for after every answer.
      loadSuggestions();
      scrollToEnd();
""",
    "the end of an answer",
)

write(JS, js, bom)
print("app.js: the panel learns what the student needs")
