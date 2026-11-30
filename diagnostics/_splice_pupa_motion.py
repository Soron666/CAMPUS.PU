"""Make PUPA slower, give her something to do when she is idle, and
make her point at an answer that is replayed.

Three things the student asked for, in one script because they are
three small changes to the same two files:

1.  She moved too fast.  A cat that hurries across the floor looks
    like a picture being dragged, so her pace is slower and her stride
    is slower with it -- the legs and the ground have to agree, or she
    skates.

2.  She stands still.  A cat that stands still is a picture of a cat,
    so when nothing is happening she throws a die: she strolls, she
    sits down, she cleans a paw, or she lies down and sleeps.

3.  A replayed conversation had nobody showing the student where the
    answer was.  Now she walks over and points at it, the same way
    she does when the answer arrives.

The files are web files: they are CRLF and one of them has a BOM, so
every change goes through this script rather than through an editor.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "campus_pu" / "api" / "web" / "app.js"
CSS = ROOT / "campus_pu" / "api" / "web" / "styles.css"


def read(path: Path) -> tuple[str, bool]:
    """Read a web file as text, and say whether it starts with a BOM."""
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig" if bom else "utf-8")
    return text.replace("\r\n", "\n"), bom


def write(path: Path, text: str, bom: bool) -> None:
    """Write it back with CRLF lines and the same BOM it had."""
    out = text.replace("\n", "\r\n").encode("utf-8")
    if bom:
        out = b"\xef\xbb\xbf" + out
    path.write_bytes(out)


def swap(text: str, old: str, new: str, label: str) -> str:
    """Change one piece of the file, and refuse to guess if it is not
    there.  The script can be run twice, so a change that is already
    in is left alone."""
    if old not in text:
        if new in text:
            return text
        raise SystemExit("could not find " + label)
    return text.replace(old, new, 1)


# ── app.js ───────────────────────────────────────────────────────

js, js_bom = read(JS)

# The pace.  Sixty pixels a second is a walk.  The old pace was a
# hundred and forty, which is a sprint for a cat.
js = swap(
    js,
    """    pace: function (distance, seconds) {
      if (seconds) return Math.max(0.2, seconds);
      return Math.max(0.55, Math.min(2.8, 0.45 + distance / 200));
    },
""",
    """    pace: function (distance, seconds) {
      if (seconds) return Math.max(0.2, seconds);
      return Math.max(1.1, Math.min(5.0, 0.9 + distance / 85));
    },
""",
    "the pace",
)

# What she is doing, and the timers that belong to the moods.  The
# idle roll reads them, so they have to be written down.
js = swap(
    js,
    """    bubbleTimer: null,
    moveTimer: null,
    idleTimer: null,
    lickTimer: null,
""",
    """    bubbleTimer: null,
    moveTimer: null,
    idleTimer: null,
    lickTimer: null,
    sitTimer: null,
    sleepTimer: null,
    moodTimer: null,
    pointTimer: null,
    // What she is doing at this moment, and whether she is on her way
    // somewhere.  Both are read by the idle roll, so that she does
    // not sit down in the middle of a walk.
    state: "idle",
    walking: false,
""",
    "the pupa timers",
)

# setState.  A mood that is only a passing one must not cut short the
# mood that has just started: the cat who was asleep when the answer
# arrived is awake now, and the old timer must not put her back to
# sleep.
js = swap(
    js,
    """    setState: function (name) {
      if (!el.pupa) return;
      this.states.forEach(function (one) {
""",
    """    setState: function (name) {
      if (!el.pupa) return;
      this.state = name;
      if (name !== "sitting" && this.sitTimer) {
        clearTimeout(this.sitTimer);
        this.sitTimer = null;
      }
      if (name !== "licking" && this.lickTimer) {
        clearTimeout(this.lickTimer);
        this.lickTimer = null;
      }
      if (name !== "sleeping" && this.sleepTimer) {
        clearTimeout(this.sleepTimer);
        this.sleepTimer = null;
      }
      if (name !== "happy" && this.moodTimer) {
        clearTimeout(this.moodTimer);
        this.moodTimer = null;
      }
      // A happy cat does not stay happy for ever.  When the moment is
      // over she goes back to being idle, so that she is herself
      // again and the idle roll can start.
      if (name === "happy") {
        var self = this;
        if (this.moodTimer) clearTimeout(this.moodTimer);
        this.moodTimer = setTimeout(function () {
          self.moodTimer = null;
          if (self.state === "happy") self.setState("idle");
        }, 4200);
      }
      this.states.forEach(function (one) {
""",
    "setState",
)

# She is on her way.
js = swap(
    js,
    """      el.pupa.style.transitionDuration = secs.toFixed(2) + "s";
      this.x = x;
      this.y = y;
      this.place();
      this.setState("walking");
      return secs;
""",
    """      el.pupa.style.transitionDuration = secs.toFixed(2) + "s";
      this.x = x;
      this.y = y;
      this.place();
      this.walking = true;
      this.setState("walking");
      return secs;
""",
    "the step",
)

# ... and now she has arrived.
js = swap(
    js,
    """        if (index >= points.length) {
          if (self.moveTimer) clearTimeout(self.moveTimer);
          if (done) {
""",
    """        if (index >= points.length) {
          if (self.moveTimer) clearTimeout(self.moveTimer);
          self.walking = false;
          if (done) {
""",
    "the end of a walk",
)

# A leap is a leap, but a slow one.
js = swap(
    js,
    """      var secs = seconds || Math.max(0.7, Math.min(1.8, 0.5 + distance / 240));
""",
    """      var secs = seconds || Math.max(0.9, Math.min(2.4, 0.7 + distance / 160));
""",
    "the leap",
)

js = swap(
    js,
    """      this.place();
      this.setState("jumping");
      var self = this;
      if (this.moveTimer) clearTimeout(this.moveTimer);
      this.moveTimer = setTimeout(function () { self.setState("idle"); }, secs * 1000);
      return secs;
""",
    """      this.place();
      this.walking = true;
      this.setState("jumping");
      var self = this;
      if (this.moveTimer) clearTimeout(this.moveTimer);
      this.moveTimer = setTimeout(function () {
        self.walking = false;
        self.setState("idle");
      }, secs * 1000);
      return secs;
""",
    "the end of a leap",
)

# The idle roll.  This is the change the student asked for: something
# different every time, and never in the middle of something else.
js = swap(
    js,
    """    // She wanders when nothing else is happening, because a cat that
    // stands still is a picture of a cat.  She walks along her lanes
    // and never leaves them.
    scheduleWalk: function (delay) {
      var self = this;
      if (this.idleTimer) clearTimeout(this.idleTimer);
      this.idleTimer = setTimeout(function () {
        if (self.pointing) {
          // She is busy showing you where the answer is.
        } else if (Math.random() < 0.22) {
          // She sits down for a moment, the way a cat does.
          self.setState("sitting");
          setTimeout(function () { self.setState("idle"); }, 4000 + Math.random() * 4000);
        } else if (Math.random() < 0.12) {
          self.lick(3200);
        } else {
          self.stroll();
        }
        self.scheduleWalk(5200 + Math.random() * 6000);
      }, delay || 5200);
    },
""",
    """    // She wanders when nothing else is happening, because a cat that
    // stands still is a picture of a cat.  What she does next is a
    // throw of the die: most of the time she strolls along her lane,
    // and now and then she sits down, cleans a paw, or lies down and
    // goes to sleep.  The roll is here so that the same cat does not
    // do the same thing twice in a row.
    idleAct: function () {
      var roll = Math.random();
      if (roll < 0.46) { this.stroll(); return "walk"; }
      if (roll < 0.68) { this.sit(5000 + Math.random() * 5000); return "sit"; }
      if (roll < 0.86) { this.lick(3000 + Math.random() * 2500); return "lick"; }
      this.sleep(9000 + Math.random() * 9000);
      return "sleep";
    },

    // Sitting down: the hind legs fold under her and she stays put
    // for a while, looking pleased with herself.
    sit: function (ms) {
      if (!el.pupa) return;
      this.setState("sitting");
      var self = this;
      if (this.sitTimer) clearTimeout(this.sitTimer);
      this.sitTimer = setTimeout(function () { self.setState("idle"); }, ms || 6000);
    },

    // Sleep: she folds down, her eye stays shut and the letters come
    // out over her head.  Something that happens wakes her up; the
    // timer is only there in case nothing does.
    sleep: function (ms) {
      if (!el.pupa) return;
      this.setState("sleeping");
      var self = this;
      if (this.sleepTimer) clearTimeout(this.sleepTimer);
      this.sleepTimer = setTimeout(function () { self.setState("idle"); }, ms || 12000);
    },

    scheduleWalk: function (delay) {
      var self = this;
      if (this.idleTimer) clearTimeout(this.idleTimer);
      this.idleTimer = setTimeout(function () {
        // She only does something of her own accord when she is
        // free: not while she is showing you where the answer is,
        // not in the middle of a walk, and not while she is busy
        // with the student's question.
        var wait = 5200 + Math.random() * 6000;
        if (!self.pointing && !self.walking && self.state === "idle") {
          var act = self.idleAct();
          // A cat that has just gone to sleep stays asleep a while.
          if (act === "sleep") wait = 22000 + Math.random() * 12000;
        }
        self.scheduleWalk(wait);
      }, delay || 5200);
    },
""",
    "the idle roll",
)

# She shows you the answer for a while, and then loses interest in it.
js = swap(
    js,
    """      this.pointing = node;
      var self = this;
      return this.walkTo(targetX, targetY, null, function () {
        self.setState("pointing");
        self.aim();
      });
    },
""",
    """      this.pointing = node;
      var self = this;
      return this.walkTo(targetX, targetY, null, function () {
        self.setState("pointing");
        self.aim();
        // She shows you the answer for a while and then loses
        // interest in it, the way a cat does.
        if (self.pointTimer) clearTimeout(self.pointTimer);
        self.pointTimer = setTimeout(function () {
          self.pointTimer = null;
          self.unpoint();
          if (self.state === "pointing") self.setState("idle");
        }, 11000);
      });
    },
""",
    "the end of pointing",
)

js = swap(
    js,
    """    unpoint: function () {
      this.pointing = null;
      if (el.pupaPointer) el.pupaPointer.classList.remove("on");
    },
""",
    """    unpoint: function () {
      this.pointing = null;
      if (this.pointTimer) {
        clearTimeout(this.pointTimer);
        this.pointTimer = null;
      }
      if (el.pupaPointer) el.pupaPointer.classList.remove("on");
    },
""",
    "unpoint",
)

# "run" is still a run, but you can see it.
js = swap(
    js,
    """        pupa.walkTo(
          runFloor.x0 + Math.random() * Math.max(40, runFloor.x1 - runFloor.x0),
          runFloor.y,
          1.1
        );
""",
    """        pupa.walkTo(
          runFloor.x0 + Math.random() * Math.max(40, runFloor.x1 - runFloor.x0),
          runFloor.y,
          2.0
        );
""",
    "the run act",
)

# She cleans her paw after the answer, but not while she is still
# showing where the answer is.
js = swap(
    js,
    """      setTimeout(function () { pupa.lick(2600); }, 3800);
""",
    """      setTimeout(function () {
        if (pupa.pointing) {
          // She is still showing you where the answer is; she will
          // clean her paw when she has finished pointing.
          setTimeout(function () { pupa.lick(2600); }, 12000);
          return;
        }
        pupa.lick(2600);
      }, 3800);
""",
    "the lick after the answer",
)

# "Ask again" takes the old answer away, so the pointer goes with it.
js = swap(
    js,
    """            bot.wrap.parentNode.removeChild(bot.wrap);
            send(bubble.textContent, true);
            return;
""",
    """            bot.wrap.parentNode.removeChild(bot.wrap);
            // The answer she was showing is gone, so the pointer goes
            // with it.  She will point at the new one when it arrives.
            pupa.unpoint();
            send(bubble.textContent, true);
            return;
""",
    "the ask again button",
)

# A replayed conversation: the student opens an old chat to read it
# again, and she shows them where the answer in it is.
js = swap(
    js,
    """        renderHistory();
        scrollToEnd();
      })
      .catch(function () { /* the conversation is simply not there any more */ });
""",
    """        renderHistory();
        scrollToEnd();
        // This is a replay: the student has opened an old chat to
        // read it again.  PUPA shows them the answer in it, exactly
        // as she does when an answer arrives.
        var answers = el.thread.querySelectorAll(".msg-bot .answer");
        if (answers.length) {
          var lastAnswer = answers[answers.length - 1];
          setTimeout(function () { pupa.pointAt(lastAnswer); }, 300);
        }
      })
      .catch(function () { /* the conversation is simply not there any more */ });
""",
    "the replay of a conversation",
)

# A new chat takes the old answer away too.
js = swap(
    js,
    """  function newChat() {
    state.sessionId = uid();
    state.sources = [];
    state.weak = {};
    el.thread.innerHTML = "";
""",
    """  function newChat() {
    state.sessionId = uid();
    state.sources = [];
    state.weak = {};
    // The answer she was showing is gone, so the pointer goes too.
    pupa.unpoint();
    el.thread.innerHTML = "";
""",
    "a new chat",
)

write(JS, js, js_bom)

# ── styles.css ───────────────────────────────────────────────────

css, css_bom = read(CSS)

# The stride has to match the ground.  The old stride was four tenths
# of a second, which is right for a cat covering a hundred and forty
# pixels a second and far too quick for one covering sixty.
css = swap(
    css,
    """.pupa.is-walking .pupa-leg-front { animation: pupa-stride-a .46s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-leg-back { animation: pupa-stride-b .46s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-arm-front { animation: pupa-arm-swing .46s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-arm-back { animation: pupa-arm-swing-b .46s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-torso { animation: pupa-bob .23s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-head { animation: pupa-head-bob .46s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-tail { animation-duration: .9s; }
""",
    """.pupa.is-walking .pupa-leg-front { animation: pupa-stride-a .62s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-leg-back { animation: pupa-stride-b .62s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-arm-front { animation: pupa-arm-swing .62s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-arm-back { animation: pupa-arm-swing-b .62s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-torso { animation: pupa-bob .31s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-head { animation: pupa-head-bob .62s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-tail { animation-duration: 1.3s; }
""",
    "the walking times",
)

write(CSS, css, css_bom)

print("app.js: the slower cat is in")
print("styles.css: the slower stride is in")
