"""The tips and the recommendation are written by the model now.

The offers beside the box used to be matched by rules: the line the
student wrote was compared with the words of a command, and the closest
one was offered.  That could not tell the difference between "what is
due" -- which for this student means three assignments waiting in
CSE437 -- and a generic "Assignments" chip.

So the model writes them:

* the **recommendation** under an answer, and the **strip** above the
  composer, are written by the model from the student's own record and
  the line they wrote.  The line is said back to them, so the offer is
  recognisably about their ask;
* the **chips** under the box are written by the model too, from the
  same record.

The rules still answer whenever there is no model or the model's answer
cannot be read.  A suggestion is a nicety, and a nicety that fails must
not take the answer with it.

Usage:
    python diagnostics/_patch_the_offers_are_written_by_the_model.py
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


def main() -> int:
    app = ROOT / "campus_pu" / "api" / "app.py"
    app_js = ROOT / "campus_pu" / "api" / "web" / "app.js"

    # -- the request says whether the strip is live -------------------------
    splice(
        app,
        '''class SuggestRequest(BaseModel):
    """A line the student typed, which may have been meant as a command."""

    text: str = Field(default="", description="What the student wrote.")''',
        '''class SuggestRequest(BaseModel):
    """A line the student typed, which may have been meant as a command."""

    text: str = Field(default="", description="What the student wrote.")
    live: bool = Field(
        default=False,
        description="True when the strip above the composer is asking, and "
        "not the recommendation under an answer.  The strip has to appear "
        "while the student is still reading, so it is given less time.",
    )''',
        "the request says whether the strip is live",
    )

    # -- the recommendation and the strip ------------------------------------
    splice(
        app,
        '''        from .. import suggest as suggest_api

        text = (payload.text or "").strip()
        found = suggest_api.suggest(text)
        return {
            "suggestion": suggest_api.message(text) if found else "",
            "alternatives": [item.to_dict() for item in found],
            "signed_out": accounts.current_user(request) is None,
        }''',
        '''        from .. import suggest as suggest_api
        from .. import tailor

        text = (payload.text or "").strip()
        user = accounts.current_user(request)

        # The model is given the student's own record, so the question
        # it writes is a question for this student and not a question
        # for anybody.
        context = ""
        if user is not None:
            try:
                records = accounts.resolver(user).command_records()
            except Exception:  # noqa: BLE001 - the offer is a nicety, not a service
                records = None
            if records is not None:
                context = tailor.the_context(records)

        model = tailor.the_model(settings)
        # The strip above the composer is asked while the student types,
        # and it is given less time and a shorter line: a fragment of a
        # word is not a question to be tailored.
        if payload.live and len(text) < tailor.LIVE_MINIMUM:
            model = None
        elif payload.live:
            model.timeout = tailor.LIVE_TIMEOUT_SECONDS

        written = tailor.offers(model, text, context)
        if written:
            return {
                "suggestion": tailor.the_message(text, written),
                "alternatives": [offer.to_dict() for offer in written],
                "signed_out": user is None,
            }

        found = suggest_api.suggest(text)
        return {
            "suggestion": suggest_api.message(text) if found else "",
            "alternatives": [item.to_dict() for item in found],
            "signed_out": user is None,
        }''',
        "the model writes the offer",
    )

    # -- and the chips under the box ----------------------------------------
    splice(
        app,
        '''        user = accounts.current_user(request)
        chips: list[dict[str, str]] = []

        if user is not None:
            try:
                records = accounts.resolver(user).command_records()
            except Exception:  # noqa: BLE001 - the chips are a nicety, not a service
                records = None
            if records is not None:''',
        '''        from .. import tailor

        user = accounts.current_user(request)
        chips: list[dict[str, str]] = []

        if user is not None:
            try:
                records = accounts.resolver(user).command_records()
            except Exception:  # noqa: BLE001 - the chips are a nicety, not a service
                records = None
            if records is not None:
                # The model writes the chips as well: they are questions
                # for this student and this week, and a fixed row of
                # chips is a row that stops being read.
                written = tailor.the_chips(
                    tailor.the_model(settings), tailor.the_context(records)
                )
                if written:
                    chips.extend(written)''',
        "the model writes the chips",
    )

    # -- the page says what the model wrote ---------------------------------
    splice(
        app_js,
        '''        var body = addPupaMessage(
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
        });''',
        '''        // The server writes the sentence when the model wrote the
        // offer, and it says the student's own line back to them.
        var said = data.suggestion
          ? data.suggestion
          : "I did not get that as one of my commands, but I think you meant " +
            "**" + alternatives[0].title + "**.";
        var body = addPupaMessage(said);
        var row = elFrom("div", "correction-row");
        alternatives.slice(0, 3).forEach(function (item) {
          var button = elFrom("button", "mini-btn", item.title);
          button.type = "button";
          button.addEventListener("click", function () {
            if (item.name) {
              runCommand(item.name, "");
              return;
            }
            // A question the model wrote is not a command, so it goes
            // into the composer: the student sends it, changes it, or
            // ignores it.
            el.input.value = item.phrase || item.title;
            autoSize();
            el.input.focus();
          });
          row.appendChild(button);
        });''',
        "the page says what the model wrote",
    )

    # -- and the strip knows it is live --------------------------------------
    splice(
        app_js,
        '''    var round = live.round + 1;
    live.round = round;
    fetch("/api/suggest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text })
    })''',
        '''    var round = live.round + 1;
    live.round = round;
    fetch("/api/suggest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text, live: true })
    })''',
        "the strip says that it is live",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
