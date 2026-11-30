"""PUPA gets more of herself.

Four things, and all four of them are about how she behaves rather than
about how she looks:

* **new clothes for the weather** -- a knitted sweater for the cold, a
  raincoat for the monsoon, a scarf for both, and a nightcap for the
  small hours.  She wears what the day is, the way she wears what the
  question is.
* **new moods** -- curious, sleepy, proud, surprised, playful.  A cat
  has more than one face, and the face is what the eyes and the ears
  and the head are doing.
* **new animations** -- a stretch, a wiggle, a startle.
* **and the one that matters most: she behaves like a cat when she is
  picked up.**  She does not stand there being dragged.  She hangs
  from the hand, the legs let go of the floor, the tail hangs and
  flicks, the ears go back, she wriggles, and she swings a little when
  the hand moves.  And when she is put down she shakes herself off,
  the way a cat does.

The files are CRLF and stay CRLF.
"""

from __future__ import annotations

import pathlib

WEB = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"
HTML = WEB / "index.html"
CSS = WEB / "styles.css"
APP = WEB / "app.js"


def patch(path: pathlib.Path, old: str, new: str, marker: str, name: str) -> bool:
    """Make one change, once."""

    text = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in text
    work = text.replace("\r\n", "\n")
    if marker in work:
        print("  already done:", name)
        return False
    if work.count(old) != 1:
        raise SystemExit(f"the {name} could not be found: the file has changed")
    work = work.replace(old, new, 1)
    if crlf:
        work = work.replace("\n", "\r\n")
    path.write_bytes(work.encode("utf-8"))
    print("  patched:", name)
    return True


# ── index.html: the new clothes ────────────────────────────────────────

CLOTH_OLD = """                <g class="pupa-cloth pupa-cloth-welcome">
                  <path class="cat-bow-left" d="M50 45 L42 40.5 L42 49.5 Z" />
                  <path class="cat-bow-right" d="M50 45 L58 40.5 L58 49.5 Z" />
                  <circle class="cat-bow-knot" cx="50" cy="45" r="2.1" />
                </g>
"""

CLOTH_NEW = """                <g class="pupa-cloth pupa-cloth-welcome">
                  <path class="cat-bow-left" d="M50 45 L42 40.5 L42 49.5 Z" />
                  <path class="cat-bow-right" d="M50 45 L58 40.5 L58 49.5 Z" />
                  <circle class="cat-bow-knot" cx="50" cy="45" r="2.1" />
                </g>

                <!-- The clothes she wears for the weather.  A cat that is
                     cold knits; a cat that is in the monsoon wears a
                     raincoat; and the scarf is for both, because
                     Dhaka is cold in December and wet in June. -->
                <g class="pupa-cloth pupa-cloth-sweater">
                  <path class="cat-sweater" d="M36.5 44 Q50 39 63.5 44 Q68.5 66 64 92.5 Q50 97.5 36 92.5 Q31.5 66 36.5 44 Z" />
                  <path class="cat-sweater-rib" d="M37 43 Q50 52 63 43 L63.5 49 Q50 58 36.5 49 Z" />
                  <path class="cat-sweater-knit" d="M42 58 L42 88 M50 56 L50 89 M58 58 L58 88" />
                  <path class="cat-sweater-knit" d="M39 68 L61 68 M39 78 L61 78" />
                </g>
                <g class="pupa-cloth pupa-cloth-raincoat">
                  <path class="cat-raincoat" d="M36.5 44 Q50 39 63.5 44 Q68.5 66 64 92.5 Q50 97.5 36 92.5 Q31.5 66 36.5 44 Z" />
                  <path class="cat-raincoat-flap" d="M43 45 L50 76 L57 45 L60 46 L53 80 L47 80 L40 46 Z" />
                  <circle class="cat-raindrop" cx="40" cy="64" r="1.2" />
                  <circle class="cat-raindrop" cx="60.5" cy="72" r="1.2" />
                  <circle class="cat-raindrop" cx="46" cy="86" r="1.2" />
                  <circle class="cat-raindrop" cx="56" cy="56" r="1.2" />
                </g>
                <g class="pupa-cloth pupa-cloth-scarf">
                  <path class="cat-scarf" d="M37 39 Q50 50 63 39 L64.5 49 Q50 60 35.5 49 Z" />
                  <path class="cat-scarf-tail" d="M57 47 L64 48 L62.5 66 L56 61 Z" />
                  <path class="cat-scarf-knit" d="M40 47 L60 47" />
                </g>
"""

NIGHTCAP_OLD = """                  <g class="pupa-hat-party">
                    <path class="cat-party-hat" d="M39 18 Q50 -8 61 18 Z" />
                    <path class="cat-party-band" d="M42.5 13 L57.5 13" />
                    <circle class="cat-party-pom" cx="50" cy="4.5" r="3.4" />
                  </g>
"""

NIGHTCAP_NEW = """                  <g class="pupa-hat-party">
                    <path class="cat-party-hat" d="M39 18 Q50 -8 61 18 Z" />
                    <path class="cat-party-band" d="M42.5 13 L57.5 13" />
                    <circle class="cat-party-pom" cx="50" cy="4.5" r="3.4" />
                  </g>
                  <!-- the nightcap, for the small hours -->
                  <g class="pupa-hat-nightcap">
                    <path class="cat-nightcap" d="M33 19 Q50 1 67 19 Q50 13 33 19 Z" />
                    <rect class="cat-nightcap-band" x="31" y="15" width="38" height="6" rx="3" />
                    <circle class="cat-nightcap-pom" cx="50" cy="3" r="3.6" />
                  </g>
"""

# ── styles.css: the clothes, the moods, the carried cat ─────────────────

COSTUME_OLD = """.pupa.is-welcome .pupa-cloth-welcome,
.pupa.is-welcome .pupa-hat-party { display: block; }
.pupa.is-welcome .cat-bell { display: none; }
"""

COSTUME_NEW = """.pupa.is-welcome .pupa-cloth-welcome,
.pupa.is-welcome .pupa-hat-party { display: block; }
.pupa.is-welcome .cat-bell { display: none; }

/* The clothes she wears for the weather.  The scarf goes with both of
 * the others: it is cold in December and it is wet in June, and a cat
 * that is out in the rain wears something round her neck. */
.pupa.is-sweater .pupa-cloth-sweater,
.pupa.is-sweater .pupa-cloth-scarf { display: block; }
.pupa.is-raincoat .pupa-cloth-raincoat,
.pupa.is-raincoat .pupa-cloth-scarf { display: block; }
.pupa.is-nightcap .pupa-hat-nightcap { display: block; }
.cat-sweater { fill: #c9752f; }
.cat-sweater-rib { fill: #a85a1d; }
.cat-sweater-knit {
  fill: none;
  stroke: #a85a1d;
  stroke-width: 1.1;
  stroke-linecap: round;
  opacity: .65;
}
.cat-raincoat { fill: #2f6f5e; }
.cat-raincoat-flap { fill: #275c4e; }
.cat-raindrop { fill: #9fd3e8; opacity: .8; }
.cat-scarf { fill: #b4436b; }
.cat-scarf-tail { fill: #9c3a5c; }
.cat-scarf-knit {
  fill: none;
  stroke: #8d3353;
  stroke-width: 1;
  stroke-linecap: round;
  opacity: .6;
}
.cat-nightcap { fill: #6b5ca5; }
.cat-nightcap-band { fill: #564a8a; }
.cat-nightcap-pom { fill: #f2c94c; }
"""

MOODS_OLD = """/* Waving: one paw goes up and says hello. */
.pupa.is-waving .pupa-arm-front { animation: pupa-wave .45s ease-in-out infinite alternate; }
.pupa.is-waving .pupa-eyes { animation: none; transform: scaleY(.6); }
"""

MOODS_NEW = """/* Waving: one paw goes up and says hello. */
.pupa.is-waving .pupa-arm-front { animation: pupa-wave .45s ease-in-out infinite alternate; }
.pupa.is-waving .pupa-eyes { animation: none; transform: scaleY(.6); }

/* ── her moods ─────────────────────────────────────────────────── */

/* Curious: the head goes over to one side and the eyes look up, the
 * way a cat looks at something she has not decided about yet. */
.pupa.is-curious .pupa-head { animation: pupa-curious-tilt 3.1s ease-in-out infinite; }
.pupa.is-curious .pupa-eyes { animation: none; transform: translateY(-1.5px) scaleY(1.12); }
.pupa.is-curious .pupa-ears { animation: pupa-ear-curious 2.6s ease-in-out infinite; }
.pupa.is-curious .pupa-tail { animation-duration: 1.1s; }

/* Sleepy: the eyes are half shut and the head nods -- the hour before
 * she actually sleeps. */
.pupa.is-sleepy .pupa-eyes { animation: none; transform: scaleY(.42); }
.pupa.is-sleepy .pupa-head { animation: pupa-nod 4.6s ease-in-out infinite; }
.pupa.is-sleepy .pupa-ears { animation: pupa-ear 2.2s ease-in-out infinite alternate; }
.pupa.is-sleepy .pupa-tail { animation-duration: 4.2s; }

/* Proud: the eyes are shut in a smug curve and the chest is out. */
.pupa.is-proud .pupa-eyes { animation: none; transform: scaleY(.24) translateY(1px); }
.pupa.is-proud .pupa-torso { transform: translateY(-1.5px) scale(1.03, 1.02); }
.pupa.is-proud .pupa-tail { animation: pupa-tail-proud 2.2s ease-in-out infinite alternate; }

/* Surprised: the eyes wide, the ears up, the body a little bigger. */
.pupa.is-surprised .pupa-eyes { animation: none; transform: scale(1.22); }
.pupa.is-surprised .pupa-ears { animation: pupa-ear .7s ease-in-out infinite alternate; }
.pupa.is-surprised .pupa-torso { animation: pupa-startle .5s ease-out; }

/* Playful: a wiggle, and a tail that will not stop. */
.pupa.is-playful .pupa-torso { animation: pupa-wiggle .9s ease-in-out infinite; }
.pupa.is-playful .pupa-tail { animation: pupa-tail-flick .55s ease-in-out infinite; }
.pupa.is-playful .pupa-eyes { animation: none; transform: scaleY(.78); }

/* Stretching: the arms go up and the back arches, the way a cat
 * stretches after a long nap. */
.pupa.is-stretch .pupa-arm-front { animation: pupa-stretch-arm 1.7s ease-in-out; }
.pupa.is-stretch .pupa-arm-back { animation: pupa-stretch-arm-b 1.7s ease-in-out; }
.pupa.is-stretch .pupa-torso { animation: pupa-arching 1.7s ease-in-out; }

@keyframes pupa-curious-tilt {
  0%, 100% { transform: rotate(-7deg); }
  50% { transform: rotate(4deg); }
}
@keyframes pupa-ear-curious {
  0%, 100% { transform: rotate(0deg); }
  50% { transform: rotate(-9deg); }
}
@keyframes pupa-nod {
  0%, 100% { transform: rotate(0deg) translateY(0); }
  50% { transform: rotate(4deg) translateY(2px); }
}
@keyframes pupa-tail-proud {
  from { transform: rotate(-4deg); }
  to { transform: rotate(11deg); }
}
@keyframes pupa-startle {
  0% { transform: scale(1, 1); }
  35% { transform: scale(1.06, 1.1); }
  100% { transform: scale(1, 1); }
}
@keyframes pupa-wiggle {
  0%, 100% { transform: rotate(-3deg); }
  50% { transform: rotate(3deg); }
}
@keyframes pupa-tail-flick {
  0%, 100% { transform: rotate(-9deg); }
  50% { transform: rotate(13deg); }
}
@keyframes pupa-stretch-arm {
  0% { transform: rotate(0deg); }
  40% { transform: rotate(-54deg); }
  100% { transform: rotate(0deg); }
}
@keyframes pupa-stretch-arm-b {
  0% { transform: rotate(0deg); }
  40% { transform: rotate(50deg); }
  100% { transform: rotate(0deg); }
}
@keyframes pupa-arching {
  0% { transform: translateY(0) scaleY(1); }
  40% { transform: translateY(-3px) scaleY(1.06); }
  100% { transform: translateY(0) scaleY(1); }
}

/* ── carried ───────────────────────────────────────────────────── */

/* A cat that is picked up does not stand there being dragged.
 *
 * She hangs from the hand: the legs let go of the floor and dangle,
 * the arms hang with them, the tail hangs down and flicks at the end,
 * the ears go back the way they do when a cat is not sure of the
 * situation, and the eyes stay wide.  And she wriggles -- because a
 * cat that is being carried does not stay still about it.
 *
 * The whole cat leans with the hand that is carrying her, and the
 * lean is what the script writes into --held-tilt: the faster the
 * hand moves, the further she leans over, and she comes back upright
 * when the hand stops. */
.pupa.is-held .pupa-stand { transform: rotate(var(--held-tilt, 0deg)); }
.pupa.is-held .pupa-eyes { animation: none; transform: scale(1.12); }
.pupa.is-held .pupa-ears { animation: pupa-ear-back 1.1s ease-in-out infinite alternate; }
.pupa.is-held .pupa-tail { animation: pupa-tail-hang 1.3s ease-in-out infinite alternate; }
.pupa.is-held .pupa-arm-front { animation: pupa-dangle 1.7s ease-in-out infinite alternate; }
.pupa.is-held .pupa-arm-back { animation: pupa-dangle-b 1.7s ease-in-out infinite alternate; }
.pupa.is-held .pupa-leg-front { animation: pupa-dangle-leg 1.9s ease-in-out infinite alternate; }
.pupa.is-held .pupa-leg-back { animation: pupa-dangle-leg-b 1.9s ease-in-out infinite alternate; }
.pupa.is-held .pupa-torso { animation: pupa-writhe 1.4s ease-in-out infinite; }

@keyframes pupa-ear-back {
  from { transform: rotate(-7deg); }
  to { transform: rotate(3deg); }
}
@keyframes pupa-tail-hang {
  from { transform: rotate(14deg); }
  to { transform: rotate(24deg); }
}
@keyframes pupa-dangle {
  from { transform: rotate(-7deg); }
  to { transform: rotate(4deg); }
}
@keyframes pupa-dangle-b {
  from { transform: rotate(6deg); }
  to { transform: rotate(-4deg); }
}
@keyframes pupa-dangle-leg {
  from { transform: rotate(-6deg); }
  to { transform: rotate(5deg); }
}
@keyframes pupa-dangle-leg-b {
  from { transform: rotate(5deg); }
  to { transform: rotate(-5deg); }
}
@keyframes pupa-writhe {
  0%, 100% { transform: translateX(0); }
  30% { transform: translateX(-1.6px) rotate(-1.5deg); }
  65% { transform: translateX(1.4px) rotate(1.2deg); }
}

/* Put down: she shakes herself off, the way a cat does when it is set
 * down after being carried -- the fur, the ears and the tail, in that
 * order. */
.pupa.is-shake .pupa-stand { animation: pupa-shake-off .52s ease-in-out 2; }
.pupa.is-shake .pupa-ears { animation: pupa-ear .4s ease-in-out infinite alternate; }
.pupa.is-shake .pupa-tail { animation: pupa-tail-flick .4s ease-in-out infinite; }
@keyframes pupa-shake-off {
  0% { transform: rotate(-8deg); }
  25% { transform: rotate(7deg); }
  50% { transform: rotate(-5deg); }
  75% { transform: rotate(4deg); }
  100% { transform: rotate(0deg); }
}
"""

# ── app.js: the states, the acts, and the carrying ─────────────────────

STATES_OLD = """    states: [
      "idle", "walking", "thinking", "reading", "talking", "happy",
      "licking", "sitting", "sleeping", "dancing", "waving", "jumping",
      "pointing"
    ],
    costumes: ["everyday", "teacher", "engineer", "accountant", "librarian", "reader", "welcome"],"""

STATES_NEW = """    states: [
      "idle", "walking", "thinking", "reading", "talking", "happy",
      "licking", "sitting", "sleeping", "dancing", "waving", "jumping",
      "pointing", "curious", "sleepy", "proud", "surprised", "playful",
      "stretch", "held", "shake"
    ],
    costumes: [
      "everyday", "teacher", "engineer", "accountant", "librarian",
      "reader", "welcome", "sweater", "raincoat", "nightcap"
    ],"""

LETTER_OLD = """      var letter = {
        everyday: "",
        welcome: "",
        teacher: "T",
        engineer: "E",
        accountant: "A",
        librarian: "L",
        reader: "R"
      }[name] || "";"""

LETTER_NEW = """      var letter = {
        everyday: "",
        welcome: "",
        teacher: "T",
        engineer: "E",
        accountant: "A",
        librarian: "L",
        reader: "R",
        sweater: "",
        raincoat: "",
        nightcap: ""
      }[name] || "";"""

ACTS_OLD = """    { match: /^(lick|groom|clean yourself|wash)\\b/, act: "lick" },
    { match: /^(surprise|surprise me)\\b/, act: "surprise" }
  ];"""

ACTS_NEW = """    { match: /^(lick|groom|clean yourself|wash)\\b/, act: "lick" },
    { match: /^(surprise|surprise me)\\b/, act: "surprise" },
    { match: /^(stretch|yawn|stretch out|awake)\\b/, act: "stretch" },
    { match: /^(curious|look around|look here)\\b/, act: "curious" },
    { match: /^(proud|show off)\\b/, act: "proud" },
    { match: /^(shake|shake off|shake yourself|fluff up)\\b/, act: "shake" }
  ];"""

ACT_HANDLERS_OLD = """    } else if (act === "surprise") {
      pollSurprise(true);
      reply = "Watch this.";
      pupa.say("Watch this.", 2600);
    } else {"""

ACT_HANDLERS_NEW = """    } else if (act === "surprise") {
      pollSurprise(true);
      reply = "Watch this.";
      pupa.say("Watch this.", 2600);
    } else if (act === "stretch") {
      pupa.setState("stretch");
      setTimeout(function () { pupa.setState("idle"); }, 2400);
      reply = "A cat has to stretch. Ask me again in a minute.";
      pupa.say("Long stretch. Ah.", 2600);
    } else if (act === "curious") {
      pupa.setState("curious");
      setTimeout(function () { pupa.setState("idle"); }, 3600);
      reply = "Something over there. What is it?";
      pupa.say("What is that?", 2800);
    } else if (act === "proud") {
      pupa.setState("proud");
      setTimeout(function () { pupa.setState("idle"); }, 3400);
      reply = "I am the best reader in this building, and I know it.";
      pupa.say("Obviously.", 2600);
    } else if (act === "shake") {
      pupa.setState("shake");
      setTimeout(function () { pupa.setState("idle"); }, 1600);
      reply = "All settled.";
      pupa.say("All settled.", 2200);
    } else {"""

DRAG_OLD = """      function move(e) {
        var dx = e.clientX - startX;
        var dy = e.clientY - startY;
        if (!moved && Math.abs(dx) + Math.abs(dy) > 4) moved = true;
        if (!moved) return;
        self.x = originX + dx;
        self.y = originY + dy;
        self.place();
      }"""

DRAG_NEW = """      function move(e) {
        var dx = e.clientX - startX;
        var dy = e.clientY - startY;
        if (!moved && Math.abs(dx) + Math.abs(dy) > 4) {
          moved = true;
          // She has been picked up.  A cat that is picked up hangs, and
          // she says so, because she is going to be held for a moment
          // and would like it to be known.
          self.setState("held");
          self.say("I am being carried. Say nothing.", 2400);
        }
        if (!moved) return;
        self.x = originX + dx;
        self.y = originY + dy;
        // The lean.  She goes over with the hand that is carrying her
        // and comes back upright when the hand stops, the way a thing
        // hanging from a hand does.
        var wanted = Math.max(-18, Math.min(18, dx * 0.16));
        swing = swing * 0.75 + wanted * 0.25;
        if (el.pupa) {
          el.pupa.style.setProperty("--held-tilt", swing.toFixed(1) + "deg");
        }
        self.place();
      }"""

DRAG_VAR_OLD = """      var originX = this.x;
      var originY = this.y;
      var moved = false;"""

DRAG_VAR_NEW = """      var originX = this.x;
      var originY = this.y;
      var moved = false;
      // How far she is leaning over, and how far she was last time: the
      // lean follows the hand instead of snapping to it.
      var swing = 0;"""

UP_OLD = """      function up() {
        document.removeEventListener("pointermove", move);
        document.removeEventListener("pointerup", up);
        self.dragging = false;
        if (moved) {
          // She goes back to her own edge, because a cat does not
          // stand on a page of words.
          var home = self.clampToLanes(self.x, self.y);
          self.unpoint();
          self.step(home.x, home.y, 0.9);
          setTimeout(function () { self.setState("idle"); }, 950);
          self.say("There is where I belong.", 2400);
        }
      }"""

UP_NEW = """      function up() {
        document.removeEventListener("pointermove", move);
        document.removeEventListener("pointerup", up);
        self.dragging = false;
        if (el.pupa) {
          el.pupa.style.setProperty("--held-tilt", "0deg");
        }
        if (moved) {
          // She shakes herself off before she goes anywhere -- a cat
          // that has been carried does that, and it is the whole of
          // what being put down feels like.
          self.setState("shake");
          // She goes back to her own edge, because a cat does not
          // stand on a page of words.
          var home = self.clampToLanes(self.x, self.y);
          self.unpoint();
          self.step(home.x, home.y, 0.9);
          setTimeout(function () { self.setState("idle"); }, 1800);
          self.say("There is where I belong.", 2400);
        }
      }"""

# ── app.js: the outfit for the day ─────────────────────────────────────

OUTFIT_OLD = """  // Which job PUPA is doing.  The outfit follows the question: money
  // puts on the accountant's visor, an explanation puts on the
  // teacher's coat, code and arithmetic put on the engineer's hard
  // hat, and the library puts on a waistcoat."""

OUTFIT_NEW = """  // The clothes she wears for the weather.
  //
  // Dhaka is cold in December and wet in June, and a cat notices.  So
  // she knits in the winter, wears a raincoat in the monsoon, and
  // puts a nightcap on in the small hours.  This is what she wears
  // when she is doing nothing in particular -- the outfit for the
  // question always wins over the outfit for the day.
  function outfitForTheDay() {
    var now = new Date();
    var month = now.getMonth() + 1;
    var hour = now.getHours();
    if (hour >= 22 || hour < 5) return "nightcap";
    if (month === 12 || month <= 2) return "sweater";
    if (month >= 6 && month <= 9) return "raincoat";
    return "everyday";
  }

  // Which job PUPA is doing.  The outfit follows the question: money
  // puts on the accountant's visor, an explanation puts on the
  // teacher's coat, code and arithmetic put on the engineer's hard
  // hat, and the library puts on a waistcoat."""

INIT_OLD = """      this.setCostume("everyday");
      this.setState("idle");"""

INIT_NEW = """      // She starts in what the day calls for, not in her everyday
      // collar: a cat does not go out in the rain in a shirt.
      this.setCostume(outfitForTheDay());
      this.setState("idle");"""

AFTER_OLD = """      pupa.setCostume(pupa.work || "everyday");
      pupa.setState("happy");"""

AFTER_NEW = """      pupa.setCostume(pupa.work && pupa.work !== "everyday" ? pupa.work : outfitForTheDay());
      pupa.setState("happy");"""

GREET_OLD = """    greetTimer = setTimeout(function () {
      pupa.setCostume("everyday");
    }, 9000);"""

GREET_NEW = """    greetTimer = setTimeout(function () {
      pupa.setCostume(outfitForTheDay());
    }, 9000);"""


def main() -> int:
    made = 0
    made += patch(HTML, CLOTH_OLD, CLOTH_NEW, "pupa-cloth-sweater", "the new clothes")
    made += patch(HTML, NIGHTCAP_OLD, NIGHTCAP_NEW, "pupa-hat-nightcap", "the nightcap")
    made += patch(CSS, COSTUME_OLD, COSTUME_NEW, "cat-sweater {", "the costume rules")
    made += patch(CSS, MOODS_OLD, MOODS_NEW, "pupa-curious-tilt", "the moods")
    made += patch(APP, STATES_OLD, STATES_NEW, '"curious", "sleepy"', "the states")
    made += patch(APP, LETTER_OLD, LETTER_NEW, 'nightcap: ""', "the badge letters")
    made += patch(APP, ACTS_OLD, ACTS_NEW, 'act: "stretch"', "the acts")
    made += patch(APP, ACT_HANDLERS_OLD, ACT_HANDLERS_NEW, 'act === "stretch"', "the acts' hands")
    made += patch(APP, DRAG_VAR_OLD, DRAG_VAR_NEW, "var swing = 0;", "the carry")
    made += patch(APP, DRAG_OLD, DRAG_NEW, "I am being carried", "the carry")
    made += patch(APP, UP_OLD, UP_NEW, "she shakes herself off", "the putting down")
    made += patch(APP, OUTFIT_OLD, OUTFIT_NEW, "outfitForTheDay", "the outfit for the day")
    made += patch(APP, INIT_OLD, INIT_NEW, "She starts in what the day calls for", "the outfit at the start")
    made += patch(APP, AFTER_OLD, AFTER_NEW, 'pupa.work !== "everyday"', "the outfit after an answer")
    made += patch(APP, GREET_OLD, GREET_NEW, "pupa.setCostume(outfitForTheDay());", "the outfit after the greeting")
    print(f"{made} change(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
