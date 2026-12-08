"""A failure of the backend is said, not filed under "check the sources".

There were three faults in one place:

* the answer carried the reason it could not be made -- ``error`` and
  ``failed`` -- and the interface read **neither** of them.  So a
  backend that was down, an allowance that had run out, a model Google
  had retired, all of it came to the student as an empty bubble
  labelled "answered";
* every warning was shown under the heading "Check the sources", so a
  spent allowance read like a fault in the corpus -- and the student
  was sent to check documents that were never the problem;
* the reasons the backend gives are written for whoever is debugging
  it.  The student needs to know whether to wait, to change the
  model, or to come back tomorrow.

So the backend keeps its own notes **apart** from the warnings about
the sources (``backend_notes``), and the interface says them under
their own heading, says what the student can do, and says that there
was no answer at all when there was none.

``answerer.py``, ``app.js`` and ``styles.css`` are all CRLF, so they
are patched with the bytes.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"
APP_JS = ROOT / "campus_pu" / "api" / "web" / "app.js"
STYLES = ROOT / "campus_pu" / "api" / "web" / "styles.css"


def splice(data: bytes, old: str, new: str, every: int = 1) -> bytes:
    """Replace a piece of a file, keeping its line endings.

    ``old`` and ``new`` are written with newlines; they are turned into
    the file's own line ending before they are looked for, so a patch
    never turns a CRLF file into an LF one.  ``every`` says how many
    times the piece is expected to be there.
    """

    old_b = old.replace("\n", "\r\n").encode("utf-8")
    new_b = new.replace("\n", "\r\n").encode("utf-8")
    found = data.count(old_b)
    if found != every:
        raise SystemExit(
            "the piece to replace was found %d times (expected %d) in %s, "
            "so nothing was changed"
            % (found, every, old.splitlines()[0] if old else "")
        )
    return data.replace(old_b, new_b)


# ── the backend ──────────────────────────────────────────────────

def patch_answerer() -> None:
    data = ANSWERER.read_bytes()

    # 1. The answer carries the backend's own notes, apart from the
    #    warnings about the sources.
    data = splice(
        data,
        """    warnings: list[str] = field(default_factory=list)
""",
        """    warnings: list[str] = field(default_factory=list)
    #: Notes that are about the **backend** rather than about the
    #: sources or about the answer: the allowance ran out, the model
    #: was retired, the network was not there.  They are kept apart
    #: from the warnings because they are not a warning about the
    #: answer -- they are the reason the answer is a quotation, or the
    #: reason there is no answer at all.  The interface says them
    #: under their own heading, so that a spent allowance is not read
    #: as "check the sources".
    backend_notes: list[str] = field(default_factory=list)
""",
    )

    # 2. The notes travel with the answer.
    data = splice(
        data,
        """            "warnings": self.warnings,
""",
        """            "warnings": self.warnings,
            "backend_notes": self.backend_notes,
""",
    )

    # 3. The passages of the record, quoted because the model did not
    #    answer: that is a note about the backend, not about the sources.
    data = splice(
        data,
        """                    warnings=[
                        "The model did not answer, so the passages that hold "
                        "the answer are quoted instead."
                    ],
""",
        """                    backend_notes=[
                        "The model did not answer, so the passages that hold "
                        "the answer are quoted instead."
                    ],
""",
    )

    # 4. The same, for one passage.
    data = splice(
        data,
        """            warnings=[warning],
            follow_up=prepared.follow_up,
""",
        """            backend_notes=[warning],
            follow_up=prepared.follow_up,
""",
    )

    # 5. The student's own record, quoted because the backend failed.
    data = splice(
        data,
        """            warnings=[
                note
                or (
                    "The model backend failed, so your own record is quoted "
                    "instead of an answer written from it."
                )
            ]
            + ([f"The model backend failed: {error}"] if error else []),
""",
        """            backend_notes=[
                note
                or (
                    "The model backend failed, so your own record is quoted "
                    "instead of an answer written from it."
                )
            ]
            + ([f"The model backend failed: {error}"] if error else []),
""",
    )

    # 6. The student's own document, quoted because the model did not
    #    answer it.
    data = splice(
        data,
        """        report = verify_citations(text, prepared.source_map)
        warnings = list(warnings or []) + [
            "The model did not answer this question, so the passage "
            "from your own document is quoted instead."
        ]
""",
        """        report = verify_citations(text, prepared.source_map)
        warnings = list(warnings or [])
        backend_notes = [
            "The model did not answer this question, so the passage "
            "from your own document is quoted instead."
        ]
""",
    )

    # 7. The list of notes the backend keeps while it answers.
    data = splice(
        data,
        """        warnings: list[str] = []
        personal = prepared.personal_sufficient
""",
        """        warnings: list[str] = []
        # The notes that are about the backend rather than about the
        # sources.  They are kept apart all the way through, so that
        # the interface can say "the model backend failed" instead of
        # "check the sources".
        backend_notes: list[str] = []
        personal = prepared.personal_sufficient
""",
    )

    # 8. The backend failed, and nothing could be quoted instead.
    data = splice(
        data,
        """            fallback = self._supplied_fallback(prepared)
            if fallback is not None:
                fallback.warnings.append(f"The model backend failed: {error}")
                return fallback

            warnings.append(f"The model backend failed: {error}")
""",
        """            fallback = self._supplied_fallback(prepared)
            if fallback is not None:
                fallback.backend_notes.append(f"The model backend failed: {error}")
                return fallback

            backend_notes.append(f"The model backend failed: {error}")
""",
    )

    # 9. The answers that come out of _finish carry the notes.  There
    #    are two of them with the same indentation -- the one that is
    #    empty because the backend failed, and the one that is a
    #    refusal -- and both carry the same list.
    data = splice(
        data,
        """                warnings=warnings,
                follow_up=prepared.follow_up,
""",
        """                warnings=warnings,
                backend_notes=backend_notes,
                follow_up=prepared.follow_up,
""",
        every=2,
    )

    data = splice(
        data,
        """            warnings=warnings,
            follow_up=prepared.follow_up,
""",
        """            warnings=warnings,
            backend_notes=backend_notes,
            follow_up=prepared.follow_up,
""",
        every=2,
    )

    # 10. The second attempt failed too.
    data = splice(
        data,
        """        if not result.ok:
            answer.warnings.append(
                "The model was asked a second time and the backend failed: "
                f"{result.error}"
            )
            return answer
""",
        """        if not result.ok:
            answer.backend_notes.append(
                "The model was asked a second time and the backend failed: "
                f"{result.error}"
            )
            return answer
""",
    )

    ANSWERER.write_bytes(data)
    print("answerer.py patched")


# ── the interface ────────────────────────────────────────────────

HELPER = '''  // **What the student can do about a backend that failed.**
  //
  // The reason the backend gives is written for whoever is debugging
  // it.  The student needs to know whether to wait, to change the
  // model, or to come back tomorrow -- so the reason is turned into
  // the one thing that can be done, and the raw reason is kept under
  // it for whoever wants the detail.
  function whatToDoAboutTheFailure(reason) {
    var text = (reason || "").trim();
    if (!text) {
      return "The model could not be reached, so there was no answer to give.";
    }
    text = text.replace(/^model backend failure:\\s*/i, "");
    var lower = text.toLowerCase();
    var advice = "";
    if (lower.indexOf("no longer available") !== -1 || lower.indexOf("retired") !== -1) {
      advice = "Google will not let this key use the model any more. " +
        "A different model has to be chosen in Settings, and then the " +
        "question can be asked again.";
    } else if (lower.indexOf("429") !== -1 || lower.indexOf("quota") !== -1 ||
               lower.indexOf("rate limit") !== -1) {
      advice = "The allowance for this key is used up. It will work again " +
        "when the allowance is renewed, so the question can be asked again " +
        "later.";
    } else if (lower.indexOf("404") !== -1) {
      advice = "The model that was asked for does not exist. A different " +
        "model has to be chosen in Settings, and then the question can be " +
        "asked again.";
    } else {
      advice = "The model could not be reached. The question can be asked " +
        "again in a moment.";
    }
    return escapeHtml(advice) +
      '<br><span class="notice-detail">' + escapeHtml(text) + "</span>";
  }

'''


def patch_app_js() -> None:
    data = APP_JS.read_bytes()

    # 1. The helper that says what can be done about a failure.
    data = splice(
        data,
        """  function showStatus(text, kind) {
""",
        HELPER + """  function showStatus(text, kind) {
""",
    )

    # 2. A failure is read, and it is not an answer.
    data = splice(
        data,
        """      var text = answer.answer || "";
      body.innerHTML = renderAnswer(text);
""",
        """      var text = answer.answer || "";

      // **A failure is not an answer.**
      //
      // The backend can fail -- the allowance is spent, the model has
      // been retired, the network is not there -- and then the answer
      // comes back empty with the reason in `error`.  The reason was
      // not read at all, so the student was shown an empty bubble
      // labelled "answered", and an allowance that had run out looked
      // exactly like a question nobody could answer.  So the failure
      // is read here, and it is said.
      var failed = !!(answer.failed || answer.error);

      if (failed) {
        body.innerHTML =
          '<div class="notice notice-warn">' +
          '<span class="notice-label">The model backend failed</span>' +
          whatToDoAboutTheFailure(answer.error) +
          "</div>";
      } else {
        body.innerHTML = renderAnswer(text);
      }
""",
    )

    # 3. Nothing is spoken when there was no answer.
    data = splice(
        data,
        """      state.lastSpeech = answer.speech || text;
      if (voice.speak) speakAnswer(state.lastSpeech);
""",
        """      state.lastSpeech = failed ? "" : (answer.speech || text);
      if (voice.speak && state.lastSpeech) speakAnswer(state.lastSpeech);
""",
    )

    # 4. The notes that are about the backend are said under their own
    #    heading, and the rest keep the heading they had.
    data = splice(
        data,
        """      var warnings = answer.warnings || [];
      if (warnings.length) {
        var w = elFrom("div", "notice notice-warn",
          '<span class="notice-label">Check the sources</span>' +
          warnings.map(escapeHtml).join("<br>"));
        body.appendChild(w);
      }
""",
        """      // **A failure of the backend is not a warning about the
      // sources.**  The notes that are about the backend -- the
      // allowance ran out, the model was retired -- are said under
      // their own heading, and the warnings about the answer keep the
      // heading they had.  Under "Check the sources" a spent
      // allowance read like a fault in the corpus, and the student was
      // sent to look at documents that were never the problem.
      var backendNotes = answer.backend_notes || [];
      if (backendNotes.length) {
        body.appendChild(elFrom("div", "notice notice-warn",
          '<span class="notice-label">The model backend failed</span>' +
          backendNotes.map(escapeHtml).join("<br>")));
      }

      var warnings = answer.warnings || [];
      if (warnings.length) {
        var w = elFrom("div", "notice notice-warn",
          '<span class="notice-label">Check the sources</span>' +
          warnings.map(escapeHtml).join("<br>"));
        body.appendChild(w);
      }
""",
    )

    # 5. The tag says what happened.
    data = splice(
        data,
        """      bot.tag.textContent = answer.refused
        ? (answer.signed_out
            ? "sign in to ask"
            : (answer.personal_question ? "not in your record" : "not in the corpus"))
        : answer.personal ? "answered from your record" : "answered";
""",
        """      bot.tag.textContent = failed
        ? "not answered"
        : (answer.refused
            ? (answer.signed_out
                ? "sign in to ask"
                : (answer.personal_question ? "not in your record" : "not in the corpus"))
            : answer.personal ? "answered from your record" : "answered");
""",
    )

    # 6. PUPA says what happened, too.
    data = splice(
        data,
        """      pupa.say(answer.refused
        ? "I could not find that in the documents."
        : (answer.personal ? "That came from your own record." : "Here it is."), 3600);
""",
        """      pupa.say(failed
        ? "The model could not be reached, so I had nothing to say."
        : (answer.refused
            ? "I could not find that in the documents."
            : (answer.personal ? "That came from your own record." : "Here it is.")), 3600);
""",
    )

    APP_JS.write_bytes(data)
    print("app.js patched")


def patch_styles() -> None:
    data = STYLES.read_bytes()
    data = splice(
        data,
        """.notice-label { font-weight: 700; letter-spacing: .03em; text-transform: uppercase; font-size: 10.5px; opacity: .85; display: block; margin-bottom: 3px; }
""",
        """.notice-label { font-weight: 700; letter-spacing: .03em; text-transform: uppercase; font-size: 10.5px; opacity: .85; display: block; margin-bottom: 3px; }

/* The reason a backend gave, under the one thing that can be done about
   it.  It is for whoever wants the detail, so it is smaller and quieter
   than the advice above it. */
.notice-detail { display: block; margin-top: 6px; font-size: 11px; opacity: .8; word-break: break-word; }
""",
    )
    STYLES.write_bytes(data)
    print("styles.css patched")


if __name__ == "__main__":
    patch_answerer()
    patch_app_js()
    patch_styles()
