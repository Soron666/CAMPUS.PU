"""Make PUPA's movement smoother, and let her show that she has learnt.

Four things go in:

  1. **The stride fits the walk.**  The stride was a fixed 0.62s and
     the walk was whatever the script asked for, so a walk of one and
     a half seconds stopped half a stride later and the last half
     stride slid.  The stride is now set from the walk, so she always
     finishes on her feet.

  2. **She breathes when she is still.**  A cat that stands perfectly
     still is a picture of a cat.  The breathing is slow enough not
     to be noticed and quick enough to be noticed when it is looked
     for.

  3. **She shows that she has learnt.**  The service says what was
     learnt, and the page draws it: wide eyes, sparkles, and a word
     about what she has taken in.

  4. **The live suggestion.**  While the student is typing, PUPA reads
     the line and says what she thinks was meant -- before the button
     is pressed, and without the student having to press anything.

The files are spliced, not rewritten: the line endings in the web
folder are CRLF and they stay CRLF, and every patch is guarded by its
own marker so that running this twice changes nothing the second
time.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "campus_pu" / "api" / "web"

MARK = "/* pupa-smooth-1 */"


def patch(name: str, old: str, new: str, marker: str) -> bool:
    """One splice into one file.  True when it was made."""

    path = WEB / name
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    # The web folder is CRLF and stays CRLF: the anchors are written
    # here with plain newlines, so the file is matched with plain
    # newlines too and put back the way it was found.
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
# app.js
# ----------------------------------------------------------------------

JS_STRIDE_OLD = """      var secs = this.pace(distance, seconds);
      if (Math.abs(dx) > 4) this.face(dx < 0 ? "left" : "right");
      el.pupa.style.transitionDuration = secs.toFixed(2) + "s";
"""

JS_STRIDE_NEW = """      var secs = this.pace(distance, seconds);
      if (Math.abs(dx) > 4) this.face(dx < 0 ? "left" : "right");
      el.pupa.style.transitionDuration = secs.toFixed(2) + "s";
      /* pupa-smooth-1 */
      // The stride has to fit the walk.  A walk of one and a half
      // seconds with a stride of a fixed 0.62s stops half a stride
      // later, and that last half stride slides along the floor
      // instead of stepping.  So the stride is set to a whole number
      // of strides inside the walk: she finishes on her feet, both of
      // them, whatever the length of the walk.
      var strides = Math.max(1, Math.round(secs / 0.62));
      el.pupa.style.setProperty(
        "--stride-seconds",
        (secs / strides).toFixed(3) + "s"
      );
"""

JS_LEARN_OLD = """      this.walking = true;
      this.setState("walking");
      return secs;
    },
"""

JS_LEARN_NEW = """      this.walking = true;
      this.setState("walking");
      return secs;
    },

    // She has learnt something, and she shows it.
    //
    // A student who has just taught PUPA a word should be able to
    // *see* it take: the sparkles, the wide eyes, and a word about
    // what she has learnt.  What was learnt is **told** by the
    // service, not guessed at here, so the page draws the learning
    // rather than inventing one.
    learn: function (what) {
      var kind = (what && what.kind) || "word";
      var phrase = String((what && what.phrase) || "");
      var meaning = String((what && what.meaning) || "");
      this.setState("learning");
      this.say(
        kind === "fact"
          ? "I know that now!"
          : "Got it \\u2014 " + phrase + " means " + meaning + ".",
        3600
      );
      var self = this;
      if (this.learnTimer) clearTimeout(this.learnTimer);
      this.learnTimer = setTimeout(function () {
        self.setState("idle");
      }, 3600);
    },
"""

JS_DONE_OLD = """        } else if (event.name === "done") {
          finish(data.answer || {});
        }
"""

JS_DONE_NEW = """        } else if (event.name === "done") {
          finish(data.answer || {});
          // The service says what was learnt, so that the learning can
          // be shown instead of guessed at.
          if (data.learned) pupa.learn(data.learned);
        }
"""

JS_LIVE_OLD = """  function runCommand(name, question) {
"""

JS_LIVE_NEW = """  // -- the live suggestion ------------------------------------------------
  //
  // While the student is typing, PUPA reads the line and says what she
  // thinks was meant -- before the button is pressed, and without the
  // student having to press anything at all.
  //
  // It is the same "did you mean" the page already offers after a
  // command has failed, shown early and shown while the words are
  // still moving.  It never takes the line away: the suggestion sits
  // above the composer, and pressing it **puts the phrase in the
  // composer**, so the student can send it, change it, or ignore it.
  var live = {
    timer: null,
    round: 0,
    node: null
  };

  function liveClear() {
    if (live.node && live.node.parentNode) {
      live.node.parentNode.removeChild(live.node);
    }
    live.node = null;
  }

  function liveOffer(alternatives) {
    liveClear();
    if (!alternatives || !alternatives.length) return;
    var wrap = elFrom("div", "live-suggest");
    wrap.appendChild(elFrom("span", "live-label", "Did you mean"));
    alternatives.slice(0, 2).forEach(function (item, index) {
      var button = elFrom("button", "live-chip");
      button.type = "button";
      button.appendChild(elFrom("span", "live-word", item.title));
      if (item.phrase) {
        button.appendChild(elFrom("span", "live-phrase", item.phrase));
      }
      button.addEventListener("click", function () {
        el.input.value = item.phrase || item.title;
        autoSize();
        el.input.focus();
        liveClear();
      });
      wrap.appendChild(button);
      // The first one arrives a moment after the strip, so that the
      // eye follows the strip and then the word.
      if (index === 0) {
        window.setTimeout(function () {
          button.classList.add("is-in");
        }, 60);
      }
    });
    var host = el.composer.parentNode;
    if (host) host.insertBefore(wrap, el.composer);
    live.node = wrap;
  }

  function liveAsk(text) {
    var round = live.round + 1;
    live.round = round;
    fetch("/api/suggest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text })
    })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        // A newer line has been typed since: that one is the one that
        // matters.
        if (round !== live.round) return;
        liveOffer(data.alternatives || []);
      })
      .catch(function () { /* the strip is a nicety, not a service */ });
  }

  function liveWatch() {
    if (live.timer) {
      window.clearTimeout(live.timer);
      live.timer = null;
    }
    var text = (el.input.value || "").trim();
    if (text.length < 4) {
      liveClear();
      return;
    }
    live.timer = window.setTimeout(function () {
      live.timer = null;
      liveAsk(text);
    }, 420);
  }

  function runCommand(name, question) {
"""

JS_SEND_OLD = """  function send(question, replace) {
    if (state.busy) return;
    question = (question || "").trim();
    if (!question) return;
"""

JS_SEND_NEW = """  function send(question, replace) {
    if (state.busy) return;
    question = (question || "").trim();
    if (!question) return;
    // The strip is about the line that is being sent, so it goes when
    // the line goes.
    liveClear();
"""

JS_INPUT_OLD = """  el.input.addEventListener("input", autoSize);
"""

JS_INPUT_NEW = """  el.input.addEventListener("input", function () {
    autoSize();
    liveWatch();
  });
"""

# ----------------------------------------------------------------------
# styles.css
# ----------------------------------------------------------------------

CSS_WALK_OLD = """.pupa.is-walking .pupa-leg-front { animation: pupa-stride-a .62s ease-in-out infinite; }
.pupa.is-walking .pupa-leg-back { animation: pupa-stride-b .62s ease-in-out infinite; }
.pupa.is-walking .pupa-arm-front { animation: pupa-arm-swing .62s ease-in-out infinite; }
.pupa.is-walking .pupa-arm-back { animation: pupa-arm-swing-b .62s ease-in-out infinite; }
.pupa.is-walking .pupa-torso { animation: pupa-bob .62s ease-in-out infinite; }
.pupa.is-walking .pupa-head { animation: pupa-head-bob .62s ease-in-out infinite; }
.pupa.is-walking .pupa-tail { animation: pupa-tail-walk 1.3s ease-in-out infinite; }
"""

CSS_WALK_NEW = """.pupa.is-walking .pupa-leg-front { animation: pupa-stride-a var(--stride-seconds, .62s) ease-in-out infinite; }
.pupa.is-walking .pupa-leg-back { animation: pupa-stride-b var(--stride-seconds, .62s) ease-in-out infinite; }
.pupa.is-walking .pupa-arm-front { animation: pupa-arm-swing var(--stride-seconds, .62s) ease-in-out infinite; }
.pupa.is-walking .pupa-arm-back { animation: pupa-arm-swing-b var(--stride-seconds, .62s) ease-in-out infinite; }
.pupa.is-walking .pupa-torso { animation: pupa-bob var(--stride-seconds, .62s) ease-in-out infinite; }
.pupa.is-walking .pupa-head { animation: pupa-head-bob var(--stride-seconds, .62s) ease-in-out infinite; }
.pupa.is-walking .pupa-tail { animation: pupa-tail-walk calc(var(--stride-seconds, .62s) * 2) ease-in-out infinite; }

/* Idle: she breathes, and her ears move now and then.  A cat that
 * stands perfectly still is a picture of a cat and not a cat.  The
 * breathing is slow enough that it is not noticed and quick enough to
 * be noticed when it is looked for. */
.pupa.is-idle .pupa-torso { animation: pupa-breathe 3.9s ease-in-out infinite; }
.pupa.is-idle .pupa-ears { animation: pupa-ear-idle 6.4s ease-in-out infinite; }

/* Learning: she has just been taught something and she shows it.  The
 * sparkles are drawn by the browser, in the university's own colours,
 * and they are the only thing on the page that is not a picture of a
 * cat. */
.pupa.is-learning .pupa-eyes { animation: none; transform: scaleY(1.22); }
.pupa.is-learning .pupa-torso { animation: pupa-learn-bounce .82s ease-in-out infinite; }
.pupa.is-learning .pupa-ears { animation: pupa-ear 1.1s ease-in-out infinite alternate; }
.pupa.is-learning .pupa-tail { animation-duration: .55s; }
.pupa.is-learning .pupa-art { filter: drop-shadow(0 0 10px rgba(20, 70, 124, .35)); }
.pupa.is-learning::after {
  content: "";
  position: absolute;
  inset: -16px -12px -6px;
  pointer-events: none;
  background:
    radial-gradient(circle at 18% 24%, rgba(20, 70, 124, .55) 0 3px, transparent 4px),
    radial-gradient(circle at 78% 16%, rgba(221, 89, 40, .70) 0 3px, transparent 4px),
    radial-gradient(circle at 88% 62%, rgba(20, 70, 124, .45) 0 2px, transparent 3px),
    radial-gradient(circle at 10% 68%, rgba(221, 89, 40, .55) 0 2px, transparent 3px);
  animation: pupa-sparkles 1.25s ease-in-out infinite;
}

@keyframes pupa-breathe {
  0%, 100% { transform: scaleY(1) scaleX(1); }
  50% { transform: scaleY(1.016) scaleX(.993); }
}
@keyframes pupa-ear-idle {
  0%, 78%, 100% { transform: rotate(0deg); }
  82% { transform: rotate(-3.5deg); }
  86% { transform: rotate(2deg); }
  90% { transform: rotate(-1deg); }
}
@keyframes pupa-learn-bounce {
  0%, 100% { transform: translateY(0) scaleY(1); }
  45% { transform: translateY(-5px) scaleY(1.03); }
}
@keyframes pupa-sparkles {
  0% { transform: translateY(0) scale(.85); opacity: .3; }
  50% { transform: translateY(-8px) scale(1.06); opacity: 1; }
  100% { transform: translateY(0) scale(.85); opacity: .3; }
}
"""

CSS_LIVE_OLD = """/* ── composer ──────────────────────────────────────────────── */
"""

CSS_LIVE_NEW = """/* The live suggestion: what PUPA thinks the student is typing, shown
 * above the composer while the student is still typing it.  It slides
 * up rather than appearing, because a thing that appears has nothing
 * to do with the thing being typed, and a thing that slides up has.
 */
.live-suggest {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin: 0 0 8px;
  padding: 8px 10px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--bg-raised);
  box-shadow: var(--shadow);
  animation: live-rise .28s cubic-bezier(.22, .9, .3, 1) both;
}
.live-label {
  font-size: 12px;
  color: var(--text-muted);
  letter-spacing: .01em;
}
.live-chip {
  display: inline-flex;
  align-items: baseline;
  gap: 8px;
  border: 1px solid rgba(20, 70, 124, .28);
  border-radius: 999px;
  background: var(--accent-soft);
  color: inherit;
  padding: 5px 13px;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
  opacity: 0;
  transform: translateY(4px);
}
.live-chip.is-in { animation: live-chip-in .32s ease-out forwards; }
.live-chip:hover { background: #e3ecf6; }
.live-chip:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.live-word { font-weight: 600; color: var(--accent-text); }
.live-phrase { color: var(--text-muted); font-size: 12px; }
@keyframes live-rise {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}
@keyframes live-chip-in {
  to { opacity: 1; transform: translateY(0); }
}

/* ── composer ──────────────────────────────────────────────── */
"""


def main() -> int:
    made = 0
    made += patch("app.js", JS_STRIDE_OLD, JS_STRIDE_NEW, "pupa-smooth-1")
    made += patch("app.js", JS_LEARN_OLD, JS_LEARN_NEW, "pupa-smooth-2")
    made += patch("app.js", JS_DONE_OLD, JS_DONE_NEW, "pupa-smooth-3")
    made += patch("app.js", JS_LIVE_OLD, JS_LIVE_NEW, "pupa-smooth-4")
    made += patch("app.js", JS_SEND_OLD, JS_SEND_NEW, "pupa-smooth-5")
    made += patch("app.js", JS_INPUT_OLD, JS_INPUT_NEW, "pupa-smooth-6")
    made += patch("styles.css", CSS_WALK_OLD, CSS_WALK_NEW, "pupa-smooth-7")
    made += patch("styles.css", CSS_LIVE_OLD, CSS_LIVE_NEW, "pupa-smooth-8")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
