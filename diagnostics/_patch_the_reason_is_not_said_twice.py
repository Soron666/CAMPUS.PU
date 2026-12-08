"""Two things the first pass of the backend failure got wrong.

They were seen in the running service, with a key Google will not
accept:

* **the reason was said twice.**  The notice at the top of the answer
  carries the reason, and the box of notes about the backend carried it
  again -- the same sentence, twice, under the same heading.  A reply
  that repeats itself reads as a fault in the reply, and the house rule
  for the notes of the student's own record already says it: a note the
  answer already carries is not said again.

* **a key Google will not accept was called a model that could not be
  reached.**  Those are different things, and the student can do
  something about one of them: a key that is wrong or an allowance
  that is spent is fixed in the panel in the top bar, while a network
  that is down is waited for.

So a note that carries the reason the notice already carries is
dropped, and the reason is read closely enough to tell the cases apart.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_JS = ROOT / "campus_pu" / "api" / "web" / "app.js"


def splice(data: bytes, old: str, new: str) -> bytes:
    old_b = old.replace("\n", "\r\n").encode("utf-8")
    new_b = new.replace("\n", "\r\n").encode("utf-8")
    found = data.count(old_b)
    if found != 1:
        raise SystemExit(
            "the piece to replace was found %d times in %s, so nothing was changed"
            % (found, old.splitlines()[0] if old else "")
        )
    return data.replace(old_b, new_b)


HELPERS = '''  // The reason inside a note about the backend, without the words the
  // note puts in front of it.
  function theReasonInTheNote(note) {
    var text = String(note == null ? "" : note).trim();
    var at = text.indexOf(": ");
    return at === -1 ? "" : text.slice(at + 2).trim();
  }

  // Is this note the reason that has already been said?
  //
  // The notice at the top of the answer carries the reason, and a note
  // that carries the same reason under the same heading is the same
  // sentence twice -- and a reply that repeats itself reads as a fault
  // in the reply.  So the note is dropped when the reason in it is the
  // reason that was already said.
  function theReasonIsAlreadySaid(note, error) {
    var reason = theReasonInTheNote(note).toLowerCase();
    var given = String(error == null ? "" : error)
      .replace(/^model backend failure:\\s*/i, "")
      .trim()
      .toLowerCase();
    if (!reason || !given) return false;
    return reason.indexOf(given) >= 0 || given.indexOf(reason) >= 0;
  }

'''


def main() -> None:
    data = APP_JS.read_bytes()

    # 1. The helpers that tell a note the failure already carries.
    data = splice(
        data,
        """  // **What the student can do about a backend that failed.**
""",
        HELPERS + """  // **What the student can do about a backend that failed.**
""",
    )

    # 2. A key that is wrong is not a network that is down.
    data = splice(
        data,
        """    } else if (lower.indexOf("404") !== -1) {
      advice = "The model that was asked for does not exist. A different " +
        "model has to be chosen in Settings, and then the question can be " +
        "asked again.";
    } else {
""",
        """    } else if (lower.indexOf("404") !== -1) {
      advice = "The model that was asked for does not exist. A different " +
        "model has to be chosen in Settings, and then the question can be " +
        "asked again.";
    } else if (lower.indexOf("api key") !== -1 || lower.indexOf("permission") !== -1 ||
               lower.indexOf("401") !== -1 || lower.indexOf("403") !== -1) {
      advice = "Google did not accept the key, so there was no answer to " +
        "give. A key that works has to be pasted into the AI model panel " +
        "in the top bar.";
    } else {
""",
    )

    # 3. The note the failure already carries is not said again.
    data = splice(
        data,
        """      var backendNotes = answer.backend_notes || [];
      if (backendNotes.length) {
""",
        """      var backendNotes = (answer.backend_notes || []).filter(function (note) {
        // The reason the notice above carries is not carried again
        // under the same heading.
        return !failed || !theReasonIsAlreadySaid(note, answer.error);
      });
      if (backendNotes.length) {
""",
    )

    APP_JS.write_bytes(data)
    print("app.js patched")


if __name__ == "__main__":
    main()
