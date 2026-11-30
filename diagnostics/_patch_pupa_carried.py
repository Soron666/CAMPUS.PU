"""Give PUPA the pose of a cat that is being carried, and a hand to pet her.

The student sent a picture of a cat being carried: one arm stretched
straight out to the side, the other paw up over her face, the head
cocked over, and a hand closed round her chest.  That is the pose, and
this patch draws it.

With the pose come three other things the picture makes obvious:

* she can be **petted with the mouse** -- a hand does not have to
  press to pet a cat, it moves over her;
* **clicking her** says hello, and says the same hello every time;
* when she is **looking for something** she holds a glass and says
  where she is looking.

And two that are not in the picture but that a cat does: she **watches
the mouse**, and she **falls asleep when you leave the tab**.

The three web files are CRLF, and they stay CRLF: the patch reads the
bytes, works in LF, and writes the file back in the endings it had.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
WEB = ROOT / "campus_pu" / "api" / "web"

# ── the page ────────────────────────────────────────────────────

HTML_EDITS: list[tuple[str, str]] = [
    # The eyes sit in a group of their own, so that the gaze can be
    # moved without touching the expression.
    (
        """                  <g class="pupa-eyes">
                    <ellipse class="cat-eye" cx="43" cy="26" rx="3.3" ry="3.8" />
                    <ellipse class="cat-eye" cx="57" cy="26" rx="3.3" ry="3.8" />
                    <circle class="cat-glint" cx="44.2" cy="24.6" r="1.1" />
                    <circle class="cat-glint" cx="58.2" cy="24.6" r="1.1" />
                  </g>
""",
        """                  <!-- The eyes sit in a group of their own, so that the
                       gaze can be moved without touching the expression.
                       An expression scales the eyes and the gaze slides
                       them, and the two must not fight over one
                       transform. -->
                  <g class="pupa-gaze">
                    <g class="pupa-eyes">
                      <ellipse class="cat-eye" cx="43" cy="26" rx="3.3" ry="3.8" />
                      <ellipse class="cat-eye" cx="57" cy="26" rx="3.3" ry="3.8" />
                      <circle class="cat-glint" cx="44.2" cy="24.6" r="1.1" />
                      <circle class="cat-glint" cx="58.2" cy="24.6" r="1.1" />
                    </g>
                  </g>
""",
    ),
    # The arm that goes out to the side.
    (
        """                <!-- the far arm, behind the body and a shade darker -->
                <g class="pupa-arm pupa-arm-back">
                  <path class="cat-limb cat-limb-back" d="M37 52 Q29 60 30 70" />
                  <circle class="cat-paw-pad cat-paw-back" cx="29.5" cy="71.5" r="4.4" />
                </g>
""",
        """                <!-- the far arm, behind the body and a shade darker -->
                <g class="pupa-arm pupa-arm-back">
                  <path class="cat-limb cat-limb-back" d="M37 52 Q29 60 30 70" />
                  <circle class="cat-paw-pad cat-paw-back" cx="29.5" cy="71.5" r="4.4" />
                </g>

                <!-- The arm that goes out to the side.
                     This is the pose of a cat that is being carried:
                     one arm is stretched straight out, the other paw
                     comes up over her face, and her head is cocked
                     over.  It is drawn here and shown only while she
                     is held, the way the loaf is drawn and shown only
                     while she sleeps. -->
                <g class="pupa-carried-arm-out">
                  <path class="cat-limb cat-limb-arm" d="M37 53 Q22 51 13 43" />
                  <g class="pupa-carried-paw-out">
                    <circle class="cat-paw-pad" cx="13" cy="42" r="4.6" />
                    <path class="cat-toe" d="M10.4 43.6 L9.6 45.4 M13 44.4 L12.4 46.2 M15.6 43.2 L15 45" />
                  </g>
                </g>
""",
    ),
    # The hand that is carrying her.
    (
        """                <!-- the collar and the bell, worn every day -->
                <g class="pupa-collar">
                  <path class="cat-collar" d="M37 40 Q50 48 63 40 L63 46 Q50 54 37 46 Z" />
                  <circle class="cat-bell" cx="50" cy="50" r="3.2" />
                </g>
""",
        """                <!-- the collar and the bell, worn every day -->
                <g class="pupa-collar">
                  <path class="cat-collar" d="M37 40 Q50 48 63 40 L63 46 Q50 54 37 46 Z" />
                  <circle class="cat-bell" cx="50" cy="50" r="3.2" />
                </g>

                <!-- The hand that is carrying her.
                     A cat that is being carried is being carried by a
                     hand, and the hand is round her chest.  It is drawn
                     here and shown only while she is held. -->
                <g class="pupa-carried-hand">
                  <path class="cat-hand-arm" d="M85 61 L74 58" />
                  <path class="cat-hand-palm" d="M74 50 Q62 47 59 58 Q58 68 68 69 Q75 67 75 58 Z" />
                  <path class="cat-hand-line" d="M62 53 Q69 55 73 59 M61 59 Q68 61 72 64" />
                </g>
""",
    ),
    # The glass she looks through.
    (
        """                <g class="pupa-prop pupa-prop-book">
                  <path class="cat-book-page" d="M50 68 Q42 63 33 66 L33 82 Q42 79 50 84 Z" />
                  <path class="cat-book-page" d="M50 68 Q58 63 67 66 L67 82 Q58 79 50 84 Z" />
                  <path class="cat-book-line" d="M50 68 L50 84" />
                </g>
""",
        """                <g class="pupa-prop pupa-prop-book">
                  <path class="cat-book-page" d="M50 68 Q42 63 33 66 L33 82 Q42 79 50 84 Z" />
                  <path class="cat-book-page" d="M50 68 Q58 63 67 66 L67 82 Q58 79 50 84 Z" />
                  <path class="cat-book-line" d="M50 68 L50 84" />
                </g>

                <!-- The glass she looks through while she is looking for
                     something.  It is in her paw with the handle down
                     and the lens up, where she can see through it. -->
                <g class="pupa-prop pupa-prop-magnifier">
                  <circle class="cat-lens-glass" cx="73" cy="55" r="7.4" />
                  <circle class="cat-lens-ring" cx="73" cy="55" r="7.4" />
                  <path class="cat-lens-handle" d="M68.6 59.4 L69.2 70" />
                </g>
""",
    ),
    # The paw that comes up over her face, on the head and last.
    (
        """                  <!-- the nightcap, for the small hours -->
                  <g class="pupa-hat-nightcap">
                    <path class="cat-nightcap" d="M33 19 Q50 1 67 19 Q50 13 33 19 Z" />
                    <rect class="cat-nightcap-band" x="31" y="15" width="38" height="6" rx="3" />
                    <circle class="cat-nightcap-pom" cx="50" cy="3" r="3.6" />
                  </g>
                </g>
              </g>
""",
        """                  <!-- the nightcap, for the small hours -->
                  <g class="pupa-hat-nightcap">
                    <path class="cat-nightcap" d="M33 19 Q50 1 67 19 Q50 13 33 19 Z" />
                    <rect class="cat-nightcap-band" x="31" y="15" width="38" height="6" rx="3" />
                    <circle class="cat-nightcap-pom" cx="50" cy="3" r="3.6" />
                  </g>

                  <!-- The paw that comes up over her face while she is
                       being carried.  It is on the head and not beside
                       it, because the head is what it covers -- and it
                       is the last thing drawn on her, because a paw in
                       front of a face is in front of the face. -->
                  <g class="pupa-carried-paw-up">
                    <path class="cat-limb cat-limb-arm" d="M63 47 Q69 36 61 29" />
                    <g class="pupa-carried-paw-face">
                      <circle class="cat-paw-pad" cx="57.5" cy="24" r="5.4" />
                      <path class="cat-toe" d="M54.2 20.4 L52.8 18.4 M57.5 19.2 L57.5 17 M60.8 20.4 L62.2 18.4" />
                    </g>
                  </g>
                </g>
              </g>
""",
    ),
    # The hearts, when she is being petted.
    (
        """              <!-- only while she is asleep -->
              <g class="pupa-zzz">
                <text class="cat-z" x="58" y="60">z</text>
                <text class="cat-z cat-z-big" x="66" y="50">Z</text>
              </g>
            </svg>
""",
        """              <!-- only while she is asleep -->
              <g class="pupa-zzz">
                <text class="cat-z" x="58" y="60">z</text>
                <text class="cat-z cat-z-big" x="66" y="50">Z</text>
              </g>

              <!-- The hearts, when she is being petted.  Each one is
                   inside a group of its own, because the animation
                   gives the heart a transform of its own and a
                   transform on the heart itself would throw the
                   place it is put away. -->
              <g class="pupa-hearts">
                <g transform="translate(76,16)">
                  <path class="cat-heart" d="M0 3 C -3.2 -1.4 -10 0.8 -10 6 C -10 11.4 -4.4 15.6 0 19.6 C 4.4 15.6 10 11.4 10 6 C 10 0.8 3.2 -1.4 0 3 Z" />
                </g>
                <g transform="translate(78,34)">
                  <path class="cat-heart cat-heart-small" d="M0 3 C -3.2 -1.4 -10 0.8 -10 6 C -10 11.4 -4.4 15.6 0 19.6 C 4.4 15.6 10 11.4 10 6 C 10 0.8 3.2 -1.4 0 3 Z" />
                </g>
              </g>
            </svg>
""",
    ),
    # The button says what she can be done to.
    (
        """      <button class="pupa" id="pupa" type="button" draggable="false"
              title="PUPA — drag her anywhere, or click for what she can do"
              aria-label="PUPA, the assistant. Drag her anywhere, or click for what she can do.">
""",
        """      <button class="pupa" id="pupa" type="button" draggable="false"
              title="PUPA — drag her anywhere, pet her with the mouse, or click to hear what she can do"
              aria-label="PUPA, the assistant. Drag her anywhere, pet her with the mouse, or click to hear what she can do.">
""",
    ),
]

# ── the stylesheet ─────────────────────────────────────────────

CSS_EDITS: list[tuple[str, str]] = [
    # The colours of the hand that is carrying her.
    (
        """  --cat-cheek: rgba(233, 139, 150, .45);
""",
        """  --cat-cheek: rgba(233, 139, 150, .45);
  /* The hand that is carrying her. */
  --cat-hand: #d59a70;
  --cat-hand-dark: #a2704c;
""",
    ),
    # Nothing of hers may be cut off: the arm that goes out to the
    # side reaches past the edge of her own box.
    (
        """.pupa-kit {
  position: absolute;
  inset: 0;
  transform: scaleX(1);
  transition: transform .18s ease;
}
""",
        """.pupa, .pupa-kit, .pupa-hop { overflow: visible; }
.pupa-kit {
  position: absolute;
  inset: 0;
  transform: scaleX(1);
  transition: transform .18s ease;
}
""",
    ),
    # The carried pose.
    (
        """.pupa.is-held .pupa-stand { transform: rotate(var(--held-tilt, 0deg)); }
.pupa.is-held .pupa-eyes { animation: none; transform: scale(1.12); }
.pupa.is-held .pupa-ears { animation: pupa-ear-back 1.1s ease-in-out infinite alternate; }
.pupa.is-held .pupa-tail { animation: pupa-tail-hang 1.3s ease-in-out infinite alternate; }
.pupa.is-held .pupa-arm-front { animation: pupa-dangle 1.7s ease-in-out infinite alternate; }
.pupa.is-held .pupa-arm-back { animation: pupa-dangle-b 1.7s ease-in-out infinite alternate; }
.pupa.is-held .pupa-leg-front { animation: pupa-dangle-leg 1.9s ease-in-out infinite alternate; }
.pupa.is-held .pupa-leg-back { animation: pupa-dangle-leg-b 1.9s ease-in-out infinite alternate; }
.pupa.is-held .pupa-torso { animation: pupa-writhe 1.4s ease-in-out infinite; }
""",
        """.pupa.is-held .pupa-stand { transform: rotate(var(--held-tilt, 0deg)); }
.pupa.is-held .pupa-eyes { animation: none; transform: scale(1.12); }
.pupa.is-held .pupa-ears { animation: pupa-ear-back 1.1s ease-in-out infinite alternate; }
.pupa.is-held .pupa-tail { animation: pupa-tail-hang 1.3s ease-in-out infinite alternate; }
.pupa.is-held .pupa-leg-front { animation: pupa-dangle-leg 1.9s ease-in-out infinite alternate; }
.pupa.is-held .pupa-leg-back { animation: pupa-dangle-leg-b 1.9s ease-in-out infinite alternate; }
.pupa.is-held .pupa-torso { animation: pupa-writhe 1.4s ease-in-out infinite; }

/* Her ordinary arms are put away while she is carried.  The arm that
 * goes out to the side takes the place of the one that would hang,
 * and the paw that comes up over her face takes the place of the
 * other. */
.pupa.is-held .pupa-arm-front,
.pupa.is-held .pupa-arm-back { display: none; }

/* And the pose itself.
 *
 * A student sent a picture of a cat being carried, and the picture is
 * this: one arm straight out to the side, the other paw up over her
 * face, and the head cocked over towards the paw.  The parts are
 * drawn on the cat all the time and shown only while she is held,
 * the way the loaf is drawn and shown only while she sleeps. */
.pupa-carried-arm-out,
.pupa-carried-paw-up,
.pupa-carried-hand { display: none; }
.pupa.is-held .pupa-carried-arm-out,
.pupa.is-held .pupa-carried-paw-up,
.pupa.is-held .pupa-carried-hand { display: block; }

/* The head goes over towards the paw that is covering her eye. */
.pupa.is-held .pupa-head { transform: rotate(-11deg); }

/* The arm out to the side does not hold still, the paw over her face
 * moves a little, and the hand on her chest shifts its grip. */
.pupa.is-held .pupa-carried-arm-out { animation: pupa-carried-reach 2.3s ease-in-out infinite alternate; }
.pupa.is-held .pupa-carried-paw-up { animation: pupa-dangle 1.7s ease-in-out infinite alternate; }
.pupa.is-held .pupa-carried-hand { animation: pupa-carried-grip 2.6s ease-in-out infinite alternate; }

/* The joints of the new parts are written down in her own
 * coordinates, like the joints of the rest of her. */
.pupa-carried-arm-out { transform-origin: 37px 53px; }
.pupa-carried-paw-up { transform-origin: 63px 47px; }
""",
    ),
    # The hand's grip replaces the second dangling arm.
    (
        """@keyframes pupa-dangle-b {
  from { transform: rotate(6deg); }
  to { transform: rotate(-4deg); }
}
""",
        """/* The hand on her chest shifts its grip.  It is a small thing, and
 * it is the thing that makes the hand look like a hand. */
@keyframes pupa-carried-grip {
  from { transform: translate(0, 0); }
  to { transform: translate(-0.8px, 1px); }
}
""",
    ),
    # The new sections, after the shake-off.
    (
        """@keyframes pupa-shake-off {
  0% { transform: rotate(-8deg); }
  25% { transform: rotate(7deg); }
  50% { transform: rotate(-5deg); }
  75% { transform: rotate(4deg); }
  100% { transform: rotate(0deg); }
}
""",
        """@keyframes pupa-shake-off {
  0% { transform: rotate(-8deg); }
  25% { transform: rotate(7deg); }
  50% { transform: rotate(-5deg); }
  75% { transform: rotate(4deg); }
  100% { transform: rotate(0deg); }
}

/* ── the hand that is carrying her ─────────────────────────────── */

.cat-hand-arm {
  fill: none;
  stroke: var(--cat-hand);
  stroke-width: 8;
  stroke-linecap: round;
}
.cat-hand-palm { fill: var(--cat-hand); }
.cat-hand-line {
  fill: none;
  stroke: var(--cat-hand-dark);
  stroke-width: 1.2;
  stroke-linecap: round;
  opacity: .7;
}

/* ── the gaze ─────────────────────────────────────────────────── */

/* The eyes are in a group of their own, so that the gaze can be slid
 * without touching the expression: an expression scales the eyes and
 * the gaze moves them, and the two must not fight over one
 * transform. */
.pupa-gaze {
  transform: translate(var(--gaze-x, 0px), var(--gaze-y, 0px));
  transition: transform .16s ease-out;
}

/* ── being petted ─────────────────────────────────────────────── */

/* A cat that is being stroked closes her eyes and leans into the
 * hand.  The hearts go up while she is being told she is loved, and
 * the tail goes with it. */
.pupa.is-petted .pupa-eyes { animation: none; transform: scaleY(.2); }
.pupa.is-petted .pupa-head { transform: rotate(var(--pet-tilt, -9deg)); }
.pupa.is-petted .pupa-torso { animation: pupa-purr 1.15s ease-in-out infinite; }
.pupa.is-petted .pupa-tail { animation: pupa-tail-content .62s ease-in-out infinite alternate; }
.pupa.is-petted .pupa-ears { animation: pupa-ear-content 1.4s ease-in-out infinite alternate; }

.pupa-hearts { display: none; }
.pupa.is-petted .pupa-hearts { display: block; }
.cat-heart {
  fill: var(--cat-nose);
  transform-box: fill-box;
  transform-origin: center;
}
.cat-heart-small { fill: #f4a9b3; }
.pupa.is-petted .cat-heart { animation: pupa-heart-up 2.3s ease-out infinite; }
.pupa.is-petted .cat-heart-small { animation-delay: .8s; }

@keyframes pupa-purr {
  0%, 100% { transform: translateX(0) scale(1, 1); }
  25% { transform: translateX(.5px) scale(1.012, .992); }
  75% { transform: translateX(-.5px) scale(.992, 1.012); }
}
@keyframes pupa-tail-content {
  from { transform: rotate(-10deg); }
  to { transform: rotate(10deg); }
}
@keyframes pupa-ear-content {
  from { transform: rotate(-3deg); }
  to { transform: rotate(2deg); }
}
@keyframes pupa-heart-up {
  0% { opacity: 0; transform: translate(0, 5px) scale(.55); }
  22% { opacity: .95; }
  100% { opacity: 0; transform: translate(8px, -17px) scale(1.05); }
}

/* ── searching ────────────────────────────────────────────────── */

/* When she is looking for something she holds a glass, and her eyes
 * go with it.  The glass is in her paw with the lens up, and she
 * sweeps it about the way a person looks for something in a drawer.
 * The other things she works with are put away: she cannot hold a
 * spanner and a glass at the same time. */
.pupa.is-searching .pupa-prop-magnifier { display: block; }
.pupa.is-searching .pupa-prop-wrench,
.pupa.is-searching .pupa-prop-calculator,
.pupa.is-searching .pupa-prop-book { display: none; }
.pupa.is-searching .pupa-eyes { animation: pupa-search-eyes 1.45s ease-in-out infinite alternate; }
.pupa.is-searching .pupa-prop-magnifier { animation: pupa-search-glass 2.1s ease-in-out infinite alternate; }
.pupa.is-searching .pupa-head { animation: pupa-search-head 2.6s ease-in-out infinite alternate; }
.pupa.is-searching .pupa-tail { animation-duration: .8s; }

.cat-lens-glass { fill: #dceaf2; opacity: .8; }
.cat-lens-ring {
  fill: none;
  stroke: #8d8a83;
  stroke-width: 2;
}
.cat-lens-handle {
  fill: none;
  stroke: #8d8a83;
  stroke-width: 2.6;
  stroke-linecap: round;
}

@keyframes pupa-search-eyes {
  from { transform: translateX(-2.2px); }
  to { transform: translateX(2.2px); }
}
@keyframes pupa-search-glass {
  from { transform: rotate(-13deg) translateX(-1.5px); }
  to { transform: rotate(13deg) translateX(1.5px); }
}
@keyframes pupa-search-head {
  from { transform: rotate(-5deg); }
  to { transform: rotate(5deg); }
}
""",
    ),
]

# ── the script ─────────────────────────────────────────────────

JS_EDITS: list[tuple[str, str]] = [
    # Two new states.
    (
        """    states: [
      "idle", "walking", "thinking", "reading", "talking", "happy",
      "licking", "sitting", "sleeping", "dancing", "waving", "jumping",
      "pointing", "curious", "sleepy", "proud", "surprised", "playful",
      "stretch", "held", "shake"
    ],
""",
        """    states: [
      "idle", "walking", "thinking", "searching", "reading", "talking",
      "happy", "licking", "sitting", "sleeping", "dancing", "waving",
      "jumping", "pointing", "curious", "sleepy", "proud", "surprised",
      "playful", "stretch", "held", "shake", "petted"
    ],
""",
    ),
    # The new bookkeeping.
    (
        """    facing: "right",
    dragging: false,
""",
        """    facing: "right",
    dragging: false,
    // Being petted.  A stroke is a short movement of the mouse over
    // her, and a few strokes together are a cat being petted.
    petLast: null,
    petDistance: 0,
    petStrokes: 0,
    petTimer: null,
    // Where she is looking.  The gaze is put on the page once a frame
    // and not once a mouse move.
    gazeFrame: null,
    gazePending: null,
""",
    ),
    # The listeners.
    (
        """      // When the conversation scrolls under her, the pointer follows
      // the answer it is pointing at.
      if (el.thread) {
        el.thread.addEventListener("scroll", function () { self.aim(); });
      }
    },
""",
        """      // When the conversation scrolls under her, the pointer follows
      // the answer it is pointing at.
      if (el.thread) {
        el.thread.addEventListener("scroll", function () { self.aim(); });
      }
      // She watches the mouse.  A cat watches the thing that is
      // moving, and it is the eyes that move: a head that turns with
      // the mouse looks like a puppet.
      document.addEventListener("pointermove", function (event) {
        self.onGazeMove(event);
      });
      // And a mouse over her is a hand on her: she can be petted.
      if (el.pupa) {
        el.pupa.addEventListener("pointermove", function (event) {
          self.onPointerMove(event);
        });
        el.pupa.addEventListener("pointerleave", function () {
          self.petLast = null;
        });
      }
      // A cat that is left alone goes to sleep, and wakes up when you
      // come back.  So does this one.
      document.addEventListener("visibilitychange", function () {
        if (document.hidden) {
          if (self.isFree()) self.setState("sleeping");
          return;
        }
        if (self.state === "sleeping") {
          self.setState("stretch");
          self.say("I was dozing. Hello.", 3000);
          setTimeout(function () {
            if (self.state === "stretch") self.setState("idle");
          }, 2400);
        }
      });
    },
""",
    ),
    # The new behaviour, before the tap.
    (
        """    onTap: function () {
      if (this.dragging) return;
      // She is the button that opens the commands: a mascot that cannot
      // be asked for anything is a picture of a mascot.
      this.say("I can do things as well as answer. Here they are.", 4600);
""",
        """    // Is she doing something that must not be interrupted?  A cat in
    // the middle of an answer does not stop to be petted, and a
    // question that is being read is not the moment for a greeting.
    isFree: function () {
      return [
        "idle", "sitting", "happy", "curious", "playful", "sleepy",
        "proud", "surprised", "licking"
      ].indexOf(this.state) >= 0;
    },

    // Where she is looking.
    //
    // The eyes slide a little towards the mouse, and they slide less
    // when the mouse is far away: you do not stare at something across
    // the room.  The whole head is not turned, because a head that
    // turns with the mouse looks like a puppet.
    lookAt: function (clientX, clientY) {
      if (!el.pupa) return;
      var box = el.pupa.getBoundingClientRect();
      var headX = box.left + box.width * 0.5;
      var headY = box.top + box.height * 0.22;
      var dx = clientX - headX;
      var dy = clientY - headY;
      var distance = Math.sqrt(dx * dx + dy * dy) || 1;
      var reach = Math.max(0, Math.min(1, 140 / distance));
      var gx = (dx / distance) * 2.6 * reach;
      var gy = (dy / distance) * 1.8 * reach;
      el.pupa.style.setProperty("--gaze-x", gx.toFixed(2) + "px");
      el.pupa.style.setProperty("--gaze-y", gy.toFixed(2) + "px");
    },

    // The mouse, wherever it is on the page.
    onGazeMove: function (event) {
      this.gazePending = { x: event.clientX, y: event.clientY };
      if (this.gazeFrame) return;
      var self = this;
      this.gazeFrame = window.requestAnimationFrame(function () {
        self.gazeFrame = null;
        if (self.gazePending) self.lookAt(self.gazePending.x, self.gazePending.y);
      });
    },

    // Being petted.
    //
    // A hand does not have to press to pet a cat; it moves over her.
    // So the strokes are counted from the distance the mouse travels
    // while it is over her, and a few strokes together are a cat being
    // petted rather than a mouse passing over a picture.
    onPointerMove: function (event) {
      if (!el.pupa) return;
      if (this.dragging) return;
      // A finger on a screen is a drag, not a stroke.
      if (event.pointerType && event.pointerType !== "mouse") return;
      var last = this.petLast;
      if (!last) {
        this.petLast = { x: event.clientX, y: event.clientY };
        return;
      }
      var dx = event.clientX - last.x;
      var dy = event.clientY - last.y;
      last.x = event.clientX;
      last.y = event.clientY;
      var moved = Math.sqrt(dx * dx + dy * dy);
      if (moved < 0.5) return;
      this.petDistance += moved;
      if (this.petDistance < 22) return;
      this.petDistance = 0;
      this.petStrokes += 1;
      this.pet();
    },

    // Being petted, said in her own words.
    pet: function () {
      if (!el.pupa) return;
      if (this.petStrokes === 1) {
        this.say("Oh. That is the right place.", 2800);
      } else if (this.petStrokes === 5) {
        this.say("Mrrp. Keep going.", 2600);
      }
      if (this.isFree()) this.setState("petted");
      if (this.petTimer) clearTimeout(this.petTimer);
      var self = this;
      this.petTimer = setTimeout(function () {
        self.petTimer = null;
        self.petStrokes = 0;
        if (self.state === "petted") self.setState("idle");
      }, 2800);
    },

    // Where she is looking, in the words of the thing she is looking
    // in.  "Looking in your Google Classroom" says more than "Reading
    // three passages", because the student can see which of their own
    // things she is about to open.
    whereLooking: function () {
      var labels = [];
      (state.sources || []).forEach(function (src) {
        if (!src) return;
        var authority = (src.authority || "").toLowerCase();
        if (authority !== "personal") return;
        if (src.label && labels.indexOf(src.label) < 0) labels.push(src.label);
      });
      if (!labels.length) return "Looking in the university's documents\\u2026";
      var first = labels[0].replace(/^Your\\b/, "your");
      if (labels.length === 1) return "Looking in " + first + "\\u2026";
      return "Looking in " + first + " and " + (labels.length - 1) +
        " other place" + (labels.length === 2 ? "" : "s") + "\\u2026";
    },

    onTap: function () {
      if (this.dragging) return;
      // She says hello.  A cat that greets you differently every time
      // is not greeting you -- so it is the same line every time, and
      // it is the line she is here for.
      this.say("Hello, I am PUPA. How can I help you?", 4600);
      // She is pleased to be spoken to, unless she is in the middle of
      // an answer.
      if (this.isFree()) this.setState("happy");
      // She is also the button that opens the commands: a mascot that
      // cannot be asked for anything is a picture of a mascot.
""",
    ),
    # The searching state.
    (
        """    pupa.setState("thinking");
    pupa.say("Let me look into that…", 3000);
""",
        """    // She goes looking for it: the glass comes out of her paw and she
    // sweeps it about until she has found it.
    pupa.setState("searching");
    pupa.say("Let me look into that…", 3000);
""",
    ),
    # And she says where.
    (
        """          pupa.setState("reading");
          if (pupa.costume === "everyday") pupa.setCostume("reader");
          pupa.say(n
            ? "Reading " + n + " passage" + (n === 1 ? "" : "s") + "\\u2026"
            : "Checking whether the corpus covers this\\u2026", 3000);
""",
        """          pupa.setState("reading");
          if (pupa.costume === "everyday") pupa.setCostume("reader");
          // She says where she is looking, and not only how much she
          // has read: the student can see which of their own things
          // she is about to open.
          pupa.say(pupa.whereLooking(), 3200);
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
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits, "
          f"{'CRLF' if crlf else 'LF'} kept)")
    return True


def main() -> int:
    ok = True
    ok &= patch(WEB / "index.html", HTML_EDITS, "pupa-carried-arm-out")
    ok &= patch(WEB / "styles.css", CSS_EDITS, "pupa-carried-arm-out")
    ok &= patch(WEB / "app.js", JS_EDITS, "onGazeMove")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
