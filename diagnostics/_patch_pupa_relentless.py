"""A cat that is being carried wants to get out, and never stops saying so.

She was hanging still while she was carried: a wriggle of a pixel and a
half, a paw that moved "a little", legs that swayed.  That is a cat
being carried, and it is a **patient** cat being carried.  The student
asked for her to be relentless about wanting out.

So the motion is now a struggle, and it is fast:

* the **body wriggles** hard -- three and a half pixels and three and a
  half degrees, with a bob, on a wobbling curve, not a slide;
* the **legs kick**, and the two of them are out of phase with each
  other, the way a cat's back legs are;
* the **arm out to the side paws** at the air, reaching for the ground;
* the **paw over her face slides off** her eye and scrabbles;
* the **head turns away** and looks back over her shoulder;
* the **ears go flat** and flick, and the **tail lashes**.

And she says so, over and over, in the bubble where the student is
looking.  A cat that wants down says it once and then says it again.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
WEB = ROOT / "campus_pu" / "api" / "web"

CSS_EDITS: list[tuple[str, str]] = [
    # The ears go flat and flick, and the tail lashes.
    (
        """.pupa.is-held .pupa-ears { animation: pupa-ear-back 1.1s ease-in-out infinite alternate; }
.pupa.is-held .pupa-tail { animation: pupa-tail-hang 1.3s ease-in-out infinite alternate; }
""",
        """.pupa.is-held .pupa-ears { animation: pupa-carried-ears .5s ease-in-out infinite alternate; }
.pupa.is-held .pupa-tail { animation: pupa-carried-tail .44s ease-in-out infinite alternate; }
""",
    ),
    # The body wriggles.  The rule is written twice in the file, so it is
    # written twice here too.
    (
        """.pupa.is-held .pupa-torso { animation: pupa-writhe 1.4s ease-in-out infinite; }
""",
        """.pupa.is-held .pupa-torso { animation: pupa-carried-writhe .78s cubic-bezier(.45,.05,.55,.95) infinite; }
""",
    ),
    # The legs kick.
    (
        """.pupa.is-held .pupa-carried-leg-front { animation: pupa-carried-leg-sway 2.1s ease-in-out infinite alternate; }
.pupa.is-held .pupa-carried-leg-back { animation: pupa-carried-leg-sway-b 2.4s ease-in-out infinite alternate; }
""",
        """.pupa.is-held .pupa-carried-leg-front { animation: pupa-carried-leg-kick .6s ease-in-out infinite; }
.pupa.is-held .pupa-carried-leg-back { animation: pupa-carried-leg-kick-b .6s ease-in-out infinite; }
""",
    ),
    # The eyes are wide, and she is not pleased.
    (
        """.pupa.is-held .pupa-eyes { animation: none; transform: scale(1.12); }
""",
        """.pupa.is-held .pupa-eyes { animation: none; transform: scale(1.2); }
""",
    ),
    # The head turns away and looks back over her shoulder.
    (
        """/* The head goes over towards the paw that is covering her eye. */
.pupa.is-held .pupa-head { transform: rotate(-14deg); }
""",
        """/* The head goes over towards the paw that is covering her eye, and
 * then it turns away and looks back over her shoulder, because she is
 * trying to work out who is carrying her. */
.pupa.is-held .pupa-head { animation: pupa-carried-head 1.1s ease-in-out infinite; }
""",
    ),
    # The arm paws at the air, and the paw over her face slides off.
    (
        """/* The arm out to the side does not hold still, and the paw over her
 * face moves a little. */
.pupa.is-held .pupa-carried-arm-out { animation: pupa-carried-reach 2.3s ease-in-out infinite alternate; }
.pupa.is-held .pupa-carried-paw-up { animation: pupa-carried-paw 1.9s ease-in-out infinite alternate; }
""",
        """/* The arm out to the side paws at the air, reaching for the ground,
 * and the paw over her face slides off her eye and scrabbles. */
.pupa.is-held .pupa-carried-arm-out { animation: pupa-carried-reach .7s ease-in-out infinite; }
.pupa.is-held .pupa-carried-paw-up { animation: pupa-carried-paw .64s ease-in-out infinite; }
""",
    ),
    # The keyframes that answer all of that.
    (
        """/* The arm that goes out to the side reaches a little further and comes
 * back. */
@keyframes pupa-carried-reach {
  0%   { transform: rotate(-7deg); }
  50%  { transform: rotate(0deg); }
  100% { transform: rotate(5deg); }
}
""",
        """/* The arm that goes out to the side paws at the air: back, forward
 * and down towards the floor, and back again.  It is not reaching for
 * something -- it is trying to get its feet on the ground. */
@keyframes pupa-carried-reach {
  0%   { transform: rotate(-19deg) translateY(0); }
  46%  { transform: rotate(5deg) translateY(2px); }
  100% { transform: rotate(-9deg) translateY(0); }
}
""",
    ),
    (
        """/* The paw over her face is not still: it moves a little, the way a paw
 * does when it is resting on a face it is fond of. */
@keyframes pupa-carried-paw {
  0%   { transform: rotate(-7deg) translateY(0); }
  50%  { transform: rotate(-1deg) translateY(-1.6px); }
  100% { transform: rotate(4deg) translateY(0); }
}
""",
        """/* The paw over her face slides off her eye and scrabbles at the air.
 * A paw that is resting on a face it is fond of does not do this. */
@keyframes pupa-carried-paw {
  0%   { transform: rotate(-17deg) translateY(-1px); }
  44%  { transform: rotate(7deg) translateY(2.2px); }
  100% { transform: rotate(-17deg) translateY(-1px); }
}
""",
    ),
    (
        """/* The dangling legs sway, and they sway against each other. */
@keyframes pupa-carried-leg-sway {
  0%   { transform: rotate(-6deg); }
  100% { transform: rotate(5deg); }
}
@keyframes pupa-carried-leg-sway-b {
  0%   { transform: rotate(5deg); }
  100% { transform: rotate(-6deg); }
}
""",
        """/* The dangling legs kick, and the two of them are out of phase with
 * each other, the way a cat's back legs are. */
@keyframes pupa-carried-leg-kick {
  0%   { transform: rotate(-16deg); }
  50%  { transform: rotate(10deg); }
  100% { transform: rotate(-16deg); }
}
@keyframes pupa-carried-leg-kick-b {
  0%   { transform: rotate(13deg); }
  50%  { transform: rotate(-10deg); }
  100% { transform: rotate(13deg); }
}
""",
    ),
    (
        """@keyframes pupa-writhe {
  0%, 100% { transform: translateX(0); }
  30% { transform: translateX(-1.6px) rotate(-1.5deg); }
  65% { transform: translateX(1.4px) rotate(1.2deg); }
}
""",
        """@keyframes pupa-writhe {
  0%, 100% { transform: translateX(0); }
  30% { transform: translateX(-1.6px) rotate(-1.5deg); }
  65% { transform: translateX(1.4px) rotate(1.2deg); }
}

/* The body of a cat that wants to get out.  It is not a slide from
 * side to side: it is a wriggle, with a bob in it, and it does not
 * stop. */
@keyframes pupa-carried-writhe {
  0%   { transform: translate(0, 0) rotate(0deg); }
  18%  { transform: translate(-3.4px, 1.5px) rotate(-3.6deg); }
  40%  { transform: translate(3px, -0.8px) rotate(3.1deg); }
  62%  { transform: translate(-1.4px, 1.1px) rotate(-1.6deg); }
  83%  { transform: translate(2px, -0.5px) rotate(2deg); }
  100% { transform: translate(0, 0) rotate(0deg); }
}

/* The head turns away from the paw and looks back over her shoulder. */
@keyframes pupa-carried-head {
  0%   { transform: rotate(-14deg) translateX(0); }
  32%  { transform: rotate(5deg) translateX(1.8px); }
  66%  { transform: rotate(-11deg) translateX(-1.2px); }
  100% { transform: rotate(-14deg) translateX(0); }
}

/* The ears go flat back and flick. */
@keyframes pupa-carried-ears {
  from { transform: rotate(-12deg); }
  to { transform: rotate(3deg); }
}

/* The tail lashes. */
@keyframes pupa-carried-tail {
  from { transform: rotate(3deg); }
  to { transform: rotate(35deg); }
}
""",
    ),
]

JS_EDITS: list[tuple[str, str]] = [
    # She stops nagging the moment she is not being carried.
    (
        """      if (name !== "happy" && this.moodTimer) {
        clearTimeout(this.moodTimer);
        this.moodTimer = null;
      }
""",
        """      if (name !== "happy" && this.moodTimer) {
        clearTimeout(this.moodTimer);
        this.moodTimer = null;
      }
      // The nagging stops the moment she is not being carried, whichever
      // way that came about -- put down, put down by somebody else, or
      // a state that is not being carried at all.
      if (name !== "held" && this.heldTimer) {
        clearInterval(this.heldTimer);
        this.heldTimer = null;
      }
""",
    ),
    # The nagging itself.
    (
        """    // The bubble sits above the cat and points at her.  It is kept on
    // the screen: a bubble that hangs off the edge of the window when
    // she walks to the left is a bubble nobody can read.
""",
        """    // A cat that has been picked up and wants to get out does not say it
    // once and then stop.  She keeps at it, and she says it in the
    // bubble, because that is where the student is looking.  The lines
    // repeat because she is **relentless**, and because the second time
    // a cat says "put me down" she means it more than the first time.
    nagAboutBeingHeld: function () {
      var self = this;
      if (this.heldTimer) clearInterval(this.heldTimer);
      var lines = [
        "I am being carried. Say nothing.",
        "Put me down.",
        "Put me down.",
        "I want down.",
        "Down. Now.",
        "Put me down.",
        "I am being carried. Say nothing."
      ];
      var index = 0;
      this.say(lines[0], 2400);
      this.heldTimer = setInterval(function () {
        index = (index + 1) % lines.length;
        self.say(lines[index], 2400);
      }, 2300);
    },

    // And she stops when she is put down.
    stopNag: function () {
      if (this.heldTimer) {
        clearInterval(this.heldTimer);
        this.heldTimer = null;
      }
    },

    // The bubble sits above the cat and points at her.  It is kept on
    // the screen: a bubble that hangs off the edge of the window when
    // she walks to the left is a bubble nobody can read.
""",
    ),
    # Being picked up starts it.
    (
        """          self.setState("held");
          self.say("I am being carried. Say nothing.", 2400);
""",
        """          self.setState("held");
          self.nagAboutBeingHeld();
""",
    ),
    # Being put down stops it.
    (
        """        self.dragging = false;
        if (el.pupa) {
          el.pupa.style.setProperty("--held-tilt", "0deg");
        }
""",
        """        self.dragging = false;
        self.stopNag();
        if (el.pupa) {
          el.pupa.style.setProperty("--held-tilt", "0deg");
        }
""",
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    """Apply the edits to one file, keeping the endings it already had."""
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if marker in text:
        print(f"{path.name}: already patched")
        return False
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


def main() -> int:
    ok = True
    ok &= patch(WEB / "styles.css", CSS_EDITS, "pupa-carried-writhe")
    ok &= patch(WEB / "app.js", JS_EDITS, "nagAboutBeingHeld")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
