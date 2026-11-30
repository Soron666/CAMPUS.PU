"""The cat's new life, and the new student's first minute.

Six things go in:

  1. **A real loaf.**  A sleeping cat is not a standing cat with her
     eyes shut.  She folds into a loaf -- the body low and round, the
     paws tucked under, the head sunk and tipped to one side, the ears
     laid back, the tail curled round the front along the floor -- so
     the loaf is drawn as its own shape and the standing shape is put
     away while she sleeps.

  2. **A better idle.**  She breathes, shifts her weight, looks about
     now and then, and moves her ears and her tail while she waits.

  3. **She reminds what she can answer.**  The catalogue comes from the
     service, so the welcome screen, her bubble and the commands
     cannot disagree about what she can do.

  4. **No white block above the chat box.**  The live suggestion was a
     white card sitting on a white composer; it is now a line of words,
     and the welcome cards are rules with words on them rather than
     cards.

  5. **The student can take things away.**  The cached copies, the
     attached accounts, the facts she remembers and the chats she has
     kept can each be removed on their own.

  6. **An account is needed, and PUPA says hello.**  The composer is
     only there for somebody signed in, and she greets them by name in
     her party hat.

The files are spliced, not rewritten: the line endings in the web
folder are CRLF and they stay CRLF, and every patch is guarded by its
own marker so that running this twice changes nothing the second time.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "campus_pu" / "api" / "web"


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
# index.html
# ----------------------------------------------------------------------

HTML_GATE_OLD = """    <div class="thread" id="thread">
      <!-- empty state -->
      <section class="welcome" id="welcome">
"""

HTML_GATE_NEW = """    <div class="thread" id="thread">
      <!-- The gate.  An account is needed before anything can be asked,
           and PUPA is here to say hello while it is made. -->
      <section class="gate" id="gate" hidden>
        <div class="gate-card">
          <h1>Hello &mdash; I&rsquo;m PUPA</h1>
          <p class="gate-sub">
            Your university assistant for Presidency University. Sign in
            and I will answer for <em>you</em> &mdash; your attendance,
            your results, your assignments &mdash; and the
            university&rsquo;s own documents, with the source attached.
          </p>
          <form class="account-form gate-form" id="gateForm" autocomplete="off">
            <label for="gateEmail">Email address</label>
            <input id="gateEmail" name="email" type="email" placeholder="you@pu.edu.bd" autocomplete="off" />
            <label for="gatePassword">Password</label>
            <input id="gatePassword" name="password" type="password" placeholder="&#8226;&#8226;&#8226;&#8226;&#8226;&#8226;&#8226;&#8226;" autocomplete="off" />
            <div class="account-message" id="gateMessage"></div>
            <div class="correction-row">
              <button class="mini-btn primary" id="gateSignIn" type="submit">Sign in</button>
              <button class="mini-btn" id="gateSignUp" type="button">Create an account</button>
            </div>
          </form>
          <p class="gate-note">
            The account is yours alone and it lives on this machine. Your
            record is read with your own credentials and is never sent
            anywhere else.
          </p>
        </div>
      </section>

      <!-- empty state -->
      <section class="welcome" id="welcome">
"""

HTML_CAPABILITIES_OLD = """        <div class="welcome-badges">
          <span>Your corpus stays on your laptop</span>
          <span>Every answer cites its source</span>
          <span>Says so when it does not know</span>
        </div>
"""

HTML_CAPABILITIES_NEW = """        <div class="welcome-badges">
          <span>Your corpus stays on your laptop</span>
          <span>Every answer cites its source</span>
          <span>Says so when it does not know</span>
        </div>

        <!-- What she can answer.  The list comes from the service, so
             it is the same list the commands are made of, and it cannot
             say she can do something she cannot. -->
        <div class="capabilities" id="capabilities">
          <div class="capabilities-head">What I can answer</div>
          <div class="capability-groups" id="capabilityGroups"></div>
        </div>
"""

HTML_BOW_OLD = """                <!-- the collar and the bell, worn every day -->
                <g class="pupa-collar">
                  <path class="cat-collar" d="M37 40 Q50 48 63 40 L63 46 Q50 54 37 46 Z" />
                  <circle class="cat-bell" cx="50" cy="50" r="3.2" />
                </g>
"""

HTML_BOW_NEW = """                <!-- the collar and the bell, worn every day -->
                <g class="pupa-collar">
                  <path class="cat-collar" d="M37 40 Q50 48 63 40 L63 46 Q50 54 37 46 Z" />
                  <circle class="cat-bell" cx="50" cy="50" r="3.2" />
                </g>

                <!-- the outfit she wears when she says hello: a bow,
                     because a new student is somebody to be pleased
                     about.  The bell comes off for it. -->
                <g class="pupa-cloth pupa-cloth-welcome">
                  <path class="cat-bow-left" d="M50 45 L42 40.5 L42 49.5 Z" />
                  <path class="cat-bow-right" d="M50 45 L58 40.5 L58 49.5 Z" />
                  <circle class="cat-bow-knot" cx="50" cy="45" r="2.1" />
                </g>
"""

HTML_HAT_OLD = """                  <g class="pupa-hat">
                    <path class="cat-hat-dome" d="M31 19 Q50 -4 69 19 Z" />
                    <rect class="cat-hat-brim" x="26" y="17" width="48" height="5" rx="2.5" />
                    <path class="cat-hat-ridge" d="M50 1 L50 17" />
                  </g>
                </g>
"""

HTML_HAT_NEW = """                  <g class="pupa-hat">
                    <path class="cat-hat-dome" d="M31 19 Q50 -4 69 19 Z" />
                    <rect class="cat-hat-brim" x="26" y="17" width="48" height="5" rx="2.5" />
                    <path class="cat-hat-ridge" d="M50 1 L50 17" />
                  </g>
                  <!-- the party hat, for the greeting -->
                  <g class="pupa-hat-party">
                    <path class="cat-party-hat" d="M39 18 Q50 -8 61 18 Z" />
                    <path class="cat-party-band" d="M42.5 13 L57.5 13" />
                    <circle class="cat-party-pom" cx="50" cy="-4" r="3.2" />
                  </g>
                </g>
"""

HTML_LOAF_OLD = """              </g>

              <!-- only while she is asleep -->
              <g class="pupa-zzz">
                <text class="cat-z" x="66" y="14">z</text>
                <text class="cat-z cat-z-big" x="74" y="6">Z</text>
              </g>
"""

HTML_LOAF_NEW = """              </g>

              <!-- The loaf.
                   A sleeping cat is not a standing cat with her eyes
                   shut.  She folds herself into a loaf: the body low
                   and round on the floor, the paws tucked under her
                   chin, the head sunk and tipped to one side, the ears
                   laid back, and the tail curled round the front along
                   the ground.  So the loaf is drawn as its own shape,
                   and the standing shape is put away while she sleeps. -->
              <g class="pupa-loaf">
                <!-- the body: one low round mound -->
                <path class="cat-loaf-body" d="M22 112 C 22 80 30 63 45 62 C 60 63 68 80 68 112 C 56 117 34 117 22 112 Z" />
                <ellipse class="cat-loaf-belly" cx="45" cy="104" rx="19" ry="8" />

                <!-- the tail, curled round the front along the floor -->
                <g class="pupa-loaf-tail">
                  <path class="cat-tail-stem" d="M23 101 C 25 113 39 117 56 113 C 66 110 68 103 62 99.5 C 60 98 57.5 99 56.5 101" />
                  <circle class="cat-tail-tip" cx="56.5" cy="101" r="3.2" />
                </g>

                <!-- the collar, drawn behind the head so that only its
                     edges show, and the bell hanging at the side of
                     her neck where it falls when she lies down -->
                <path class="cat-collar" d="M19 88 Q37 102 55 88 L56 93 Q37 107 18 93 Z" />
                <circle class="cat-bell" cx="55.5" cy="95" r="2.3" />

                <!-- the head, sunk in front and tipped to one side -->
                <g class="pupa-loaf-head">
                  <g class="pupa-loaf-ears">
                    <path class="cat-ear" d="M25 81 L21 69 L33 75 Z" />
                    <path class="cat-ear-inner" d="M27.4 79 L25 72.6 L31 76.6 Z" />
                    <path class="cat-ear" d="M49 81 L53 69 L41 75 Z" />
                    <path class="cat-ear-inner" d="M46.6 79 L49 72.6 L43 76.6 Z" />
                  </g>
                  <ellipse class="cat-head" cx="37" cy="90" rx="15.5" ry="12.5" />
                  <ellipse class="cat-muzzle" cx="37" cy="94.5" rx="6" ry="4" />
                  <!-- her eyes are shut: two lines, not two eyes -->
                  <g class="pupa-loaf-eyes">
                    <path class="cat-eye-line" d="M28.5 87.5 Q32 90.5 35.5 87.5" />
                    <path class="cat-eye-line" d="M39 87.5 Q42.5 90.5 46 87.5" />
                  </g>
                  <ellipse class="cat-cheek" cx="25.5" cy="93" rx="3.6" ry="2.2" />
                  <ellipse class="cat-cheek" cx="48.5" cy="93" rx="3.6" ry="2.2" />
                  <path class="cat-nose" d="M37 92 L34.4 94.4 L39.6 94.4 Z" />
                  <path class="cat-mouth-line" d="M37 94.4 L37 96.4 M37 96.4 Q34.6 98.4 32.6 96.2 M37 96.4 Q39.4 98.4 41.4 96.2" />
                  <g class="cat-whiskers">
                    <path class="cat-whisker" d="M27 91 L19 89 M27 94 L19 95" />
                    <path class="cat-whisker" d="M47 91 L55 89 M47 94 L55 95" />
                  </g>
                </g>

                <!-- the front paws, tucked under her chin -->
                <ellipse class="cat-foot" cx="29" cy="104" rx="5.6" ry="2.9" />
                <ellipse class="cat-foot" cx="45" cy="105" rx="5.6" ry="2.9" />
              </g>

              <!-- only while she is asleep -->
              <g class="pupa-zzz">
                <text class="cat-z" x="58" y="60">z</text>
                <text class="cat-z cat-z-big" x="66" y="50">Z</text>
              </g>
"""

# ----------------------------------------------------------------------
# styles.css
# ----------------------------------------------------------------------

CSS_SLEEP_OLD = """/* Sleeping: she folds down and her eye stays shut. */
.pupa.is-sleeping .pupa-eyes { animation: none; transform: scaleY(.12); }
.pupa.is-sleeping .pupa-torso { transform: translateY(18px) scaleY(.84); }
.pupa.is-sleeping .pupa-head { transform: translateY(22px) rotate(-10deg); }
.pupa.is-sleeping .pupa-leg-front,
.pupa.is-sleeping .pupa-leg-back { transform: scaleY(.4); }
.pupa.is-sleeping .pupa-zzz { display: block; animation: pupa-zzz 2.6s ease-in-out infinite; }
.pupa.is-sleeping .pupa-tail { animation-duration: 4s; }
"""

CSS_SLEEP_NEW = """/* Sleeping: she is a loaf.
 *
 * A sleeping cat is not a standing cat with her eyes shut.  She folds
 * herself into a loaf -- the body low and round, the paws tucked
 * under, the head sunk and tipped to one side, the ears laid back,
 * the tail curled round the front along the floor.  So the loaf is
 * drawn as its own shape, and the standing shape is put away while
 * she sleeps.  Squashing the standing shape would have left the arms
 * floating in the air and the legs sticking out of the sides, which
 * is what a cat looks like when a cat is drawn by a machine. */
.pupa-stand, .pupa-loaf { transition: opacity .38s ease; }
.pupa-loaf {
  opacity: 0;
  pointer-events: none;
  transform-origin: 45px 115px;
}
.pupa.is-sleeping .pupa-stand { opacity: 0; }
.pupa.is-sleeping .pupa-loaf { opacity: 1; animation: pupa-loaf-breathe 3.8s ease-in-out infinite; }
.pupa.is-sleeping .pupa-zzz { display: block; animation: pupa-zzz 2.6s ease-in-out infinite; }

/* The loaf is drawn in her own colours, and the tail moves now and
 * then in its sleep, because even a sleeping cat twitches. */
.cat-loaf-body { fill: var(--cat-fur); }
.cat-loaf-belly { fill: var(--cat-belly); opacity: .45; }
.cat-eye-line {
  fill: none;
  stroke: var(--cat-eye);
  stroke-width: 1.7;
  stroke-linecap: round;
}
.pupa-loaf-tail { transform-origin: 23px 101px; }
.pupa.is-sleeping .pupa-loaf-tail { animation: pupa-loaf-tail 5.2s ease-in-out infinite alternate; }
@keyframes pupa-loaf-breathe {
  0%, 100% { transform: scaleY(1) scaleX(1); }
  50% { transform: scaleY(1.024) scaleX(.993); }
}
@keyframes pupa-loaf-tail {
  from { transform: rotate(-2.5deg); }
  to { transform: rotate(3deg); }
}
"""

CSS_IDLE_OLD = """/* Idle: she breathes, and her ears move now and then.  A cat that
 * stands perfectly still is a picture of a cat and not a cat.  The
 * breathing is slow enough that it is not noticed and quick enough to
 * be noticed when it is looked for. */
.pupa.is-idle .pupa-torso { animation: pupa-breathe 3.9s ease-in-out infinite; }
.pupa.is-idle .pupa-ears { animation: pupa-ear-idle 6.4s ease-in-out infinite; }
"""

CSS_IDLE_NEW = """/* Idle: she breathes, she shifts her weight, she looks about, and her
 * ears and her tail move now and then.  A cat that stands perfectly
 * still is a picture of a cat and not a cat.  The breathing is slow
 * enough that it is not noticed and quick enough to be noticed when it
 * is looked for; the rest of it is what makes her look like she is
 * waiting for something rather than parked. */
.pupa.is-idle .pupa-torso { animation: pupa-breathe 3.9s ease-in-out infinite; }
.pupa.is-idle .pupa-head { animation: pupa-head-idle 7.6s ease-in-out infinite; }
.pupa.is-idle .pupa-ears { animation: pupa-ear-idle 6.4s ease-in-out infinite; }
.pupa.is-idle .pupa-eyes { animation: pupa-idle-eyes 11.3s infinite; }
.pupa.is-idle .pupa-tail { animation: pupa-tail-idle 3.4s ease-in-out infinite alternate; }

/* The head drifts, the way a cat's head drifts when it is watching
 * something and then looking at something else.  It comes back, so it
 * never looks like a twitch that has got stuck on. */
@keyframes pupa-head-idle {
  0%, 100% { transform: rotate(0deg) translateY(0); }
  17% { transform: rotate(-2.6deg) translateY(-.6px); }
  34% { transform: rotate(1.6deg) translateY(0); }
  52% { transform: rotate(-1.1deg) translateY(.5px); }
  71% { transform: rotate(2.1deg) translateY(0); }
}

/* The eyes: open, a blink now and then, and once in a while a glance
 * to one side, the way a cat looks at something that moved. */
@keyframes pupa-idle-eyes {
  0%, 87%, 100% { transform: scaleY(1) translateX(0); }
  89% { transform: scaleY(.12) translateX(0); }
  91% { transform: scaleY(1) translateX(0); }
  94% { transform: scaleY(1) translateX(1.7px); }
  97% { transform: scaleY(1) translateX(1.7px); }
  99% { transform: scaleY(1) translateX(0); }
}

/* The tail: a slow sway while she is standing about. */
@keyframes pupa-tail-idle {
  from { transform: rotate(-7deg); }
  to { transform: rotate(9deg); }
}
"""

CSS_BREATHE_OLD = """@keyframes pupa-breathe {
  0%, 100% { transform: scaleY(1) scaleX(1); }
  50% { transform: scaleY(1.016) scaleX(.993); }
}
"""

CSS_BREATHE_NEW = """/* The breathing comes with the weight: she is not standing to
 * attention, she is leaning on one hip and breathing. */
@keyframes pupa-breathe {
  0%, 100% { transform: scaleY(1) scaleX(1) translateX(0); }
  30% { transform: scaleY(1.012) scaleX(.996) translateX(.6px); }
  50% { transform: scaleY(1.02) scaleX(.99) translateX(1px); }
  70% { transform: scaleY(1.01) scaleX(.997) translateX(.3px); }
}
"""

CSS_LIVE_OLD = """.live-suggest {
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
"""

CSS_LIVE_NEW = """/* No box.  The strip used to be a white card sitting on a white
 * composer, and a white card above a white box is a white block: the
 * one thing on the screen that looked like it had been dropped there
 * by accident.  It is now a line of words, with the words underlined,
 * and it sits in the same column as the composer. */
.live-suggest {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  max-width: 780px;
  margin: 0 auto 4px;
  padding: 0 4px;
  border: 0;
  border-radius: 0;
  background: none;
  box-shadow: none;
  animation: live-rise .28s cubic-bezier(.22, .9, .3, 1) both;
}
"""

CSS_CHIP_OLD = """.live-chip {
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
"""

CSS_CHIP_NEW = """.live-chip {
  display: inline-flex;
  align-items: baseline;
  gap: 8px;
  border: 0;
  border-bottom: 1px dashed color-mix(in srgb, var(--accent) 45%, transparent);
  border-radius: 0;
  background: none;
  color: inherit;
  padding: 2px 1px;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
  opacity: 0;
  transform: translateY(4px);
}
.live-chip.is-in { animation: live-chip-in .32s ease-out forwards; }
.live-chip:hover { border-bottom-color: var(--accent); background: none; }
"""

CSS_SUGGESTION_OLD = """.suggestion {
  border: 1px solid var(--border);
  background: var(--bg-raised);
  color: var(--text);
  border-radius: var(--radius);
  padding: 13px 15px;
  cursor: pointer;
  display: flex; flex-direction: column; gap: 3px;
  transition: border-color .14s, transform .14s, box-shadow .14s;
}
.suggestion:hover {
  border-color: var(--border-strong);
  transform: translateY(-1px);
  box-shadow: var(--shadow);
}
"""

CSS_SUGGESTION_NEW = """/* The starting points are rules with words on them, not cards.  A
 * row of six white cards under the heading was the other thing on the
 * screen that looked like a block, and it hid the questions behind
 * their own borders. */
.suggestion {
  border: 0;
  border-top: 1px solid var(--border);
  border-radius: 0;
  background: none;
  color: var(--text);
  padding: 12px 2px 10px;
  cursor: pointer;
  display: flex; flex-direction: column; gap: 3px;
  transition: border-color .14s, transform .14s;
}
.suggestion:hover {
  border-top-color: var(--accent);
  transform: translateY(-1px);
  box-shadow: none;
}
"""

CSS_HIDDEN_OLD = """.pupa-cloth,
.pupa-prop,
.pupa-glasses,
.pupa-visor,
.pupa-hat,
.pupa-badge,
.pupa-mouth-open,
.pupa-tongue,
.pupa-zzz { display: none; }
"""

CSS_HIDDEN_NEW = """.pupa-cloth,
.pupa-prop,
.pupa-glasses,
.pupa-visor,
.pupa-hat,
.pupa-hat-party,
.pupa-badge,
.pupa-mouth-open,
.pupa-tongue,
.pupa-zzz { display: none; }
"""

CSS_WELCOME_OUTFIT_OLD = """/* A reader: glasses and a book in her paw. */
.pupa.is-reader .pupa-glasses,
.pupa.is-reader .pupa-prop-book,
.pupa.is-reader .pupa-badge { display: block; }
"""

CSS_WELCOME_OUTFIT_NEW = """/* A reader: glasses and a book in her paw. */
.pupa.is-reader .pupa-glasses,
.pupa.is-reader .pupa-prop-book,
.pupa.is-reader .pupa-badge { display: block; }

/* The greeting: a party hat and a bow, because a new student is
 * somebody to be pleased about.  The bell comes off for it -- a cat
 * that is being let in takes the bell off. */
.pupa.is-welcome .pupa-cloth-welcome,
.pupa.is-welcome .pupa-hat-party { display: block; }
.pupa.is-welcome .cat-bell { display: none; }
.cat-bow-left, .cat-bow-right, .cat-bow-knot { fill: var(--brand-orange); }
.cat-party-hat { fill: #d95d8c; }
.cat-party-band {
  fill: none;
  stroke: #fff6ea;
  stroke-width: 1.7;
  stroke-linecap: round;
}
.cat-party-pom { fill: #f5c451; }
"""

CSS_GATE_OLD = """/* ── messages ──────────────────────────────────────────────── */
"""

CSS_GATE_NEW = """/* ── the gate ─────────────────────────────────────────────── */

/* The app asks for an account before anything can be asked, so the
 * first thing a new student meets is PUPA saying hello and a form to
 * sign in with.  It is a card and not a wall, and the list of what
 * she can answer is under it, so the student knows what they are
 * signing in for. */
.gate {
  max-width: 780px;
  margin: 0 auto;
  padding: clamp(24px, 6vh, 64px) 24px 8px;
}
.gate-card {
  max-width: 460px;
  margin: 0 auto;
  padding: 24px 26px 20px;
  border: 1px solid var(--border);
  border-radius: 16px;
  background: var(--bg-raised);
}
.gate-card h1 {
  font-family: var(--serif);
  font-size: clamp(21px, 3vw, 27px);
  font-weight: 600;
  letter-spacing: -.01em;
  margin: 0 0 8px;
  line-height: 1.25;
}
.gate-sub {
  margin: 0 0 6px;
  color: var(--text-muted);
  font-size: 13.5px;
  line-height: 1.65;
}
.gate-sub em { font-style: normal; color: var(--accent-text); font-weight: 600; }
.gate-form { margin-top: 10px; }
.gate-note {
  margin: 14px 0 0;
  color: var(--text-faint);
  font-size: 11.5px;
  line-height: 1.6;
}

/* Signed out, the welcome screen keeps only what is still true: the
 * list of what she can answer.  The heading and the three badges go,
 * because they talk about an account that does not exist yet. */
.welcome.signed-out .welcome-mark,
.welcome.signed-out h1,
.welcome.signed-out .welcome-sub,
.welcome.signed-out .welcome-badges,
.welcome.signed-out .suggestions { display: none; }
.welcome.signed-out { padding-top: 0; }

/* ── what she can answer ───────────────────────────────────── */

.capabilities {
  max-width: 780px;
  margin: 26px auto 0;
  text-align: left;
}
.capabilities-head {
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: .06em;
  text-transform: uppercase;
  color: var(--text-muted);
  padding-bottom: 8px;
  border-bottom: 1px solid var(--border);
}
.capability-groups { display: flex; flex-direction: column; gap: 20px; padding-top: 16px; }
.capability-group-head {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px 10px;
  margin-bottom: 8px;
}
.capability-group-title { font-size: 13.5px; font-weight: 600; color: var(--text); }
.capability-group-blurb { font-size: 12px; color: var(--text-muted); }
.capability-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.capability-chip {
  border: 1px solid var(--border);
  background: none;
  color: var(--text);
  border-radius: 999px;
  padding: 5px 12px;
  font: inherit;
  font-size: 12.5px;
  line-height: 1.4;
  cursor: pointer;
  transition: border-color .14s, color .14s, transform .12s;
}
.capability-chip:hover {
  border-color: var(--accent);
  color: var(--accent-text);
  transform: translateY(-1px);
}
.capability-chip:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }

/* ── messages ──────────────────────────────────────────────── */
"""

CSS_STORED_OLD = """/* ── PUPA's panel ────────────────────────────────────────────────────── */
"""

CSS_STORED_NEW = """/* ── what is stored on this machine ─────────────────────────────────── */

/* Two lists, because they are two different things: the copies that
 * were fetched, and the accounts they came from.  Either can go on
 * its own, and the student is told which is which. */
.stored { display: flex; flex-direction: column; gap: 10px; }
.stored-body { display: flex; flex-direction: column; gap: 12px; }
.stored-group { display: flex; flex-direction: column; gap: 6px; }
.stored-group-head {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: .05em;
  text-transform: uppercase;
  color: var(--text-muted);
}
.stored-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 9px 11px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-raised);
}
.stored-text { flex: 1; min-width: 0; }
.stored-text strong { display: block; font-size: 12.5px; font-weight: 600; color: var(--text); }
.stored-when { font-size: 11.5px; color: var(--text-muted); }
.stored-row .mini-btn { flex: none; padding: 4px 9px; font-size: 11px; }

/* ── PUPA's panel ────────────────────────────────────────────────────── */
"""

# ----------------------------------------------------------------------
# app.js
# ----------------------------------------------------------------------

JS_STATE_OLD = """    personalNotes: [],      // connection notes from the last turn
    commands: []            // the things the student can tell PUPA to do
  };
"""

JS_STATE_NEW = """    personalNotes: [],      // connection notes from the last turn
    commands: [],           // the things the student can tell PUPA to do
    tips: [],               // what she can answer, said now and then
    tipIndex: 0,            // which of them she says next
    greeted: false          // whether she has already said hello today
  };
"""

JS_ELEMENTS_OLD = """    palette: document.getElementById("palette"),
    paletteChips: document.getElementById("paletteChips"),
    pupaBtn: document.getElementById("pupaBtn")
  };
"""

JS_ELEMENTS_NEW = """    palette: document.getElementById("palette"),
    paletteChips: document.getElementById("paletteChips"),
    pupaBtn: document.getElementById("pupaBtn"),
    gate: document.getElementById("gate"),
    gateForm: document.getElementById("gateForm"),
    capabilityGroups: document.getElementById("capabilityGroups"),
    composerWrap: document.querySelector(".composer-wrap")
  };
"""

JS_COSTUME_OLD = """    costumes: ["everyday", "teacher", "engineer", "accountant", "librarian", "reader"],
"""

JS_COSTUME_NEW = """    costumes: ["everyday", "teacher", "engineer", "accountant", "librarian", "reader", "welcome"],
"""

JS_LETTER_OLD = """      var letter = {
        everyday: "",
        teacher: "T",
"""

JS_LETTER_NEW = """      var letter = {
        everyday: "",
        welcome: "",
        teacher: "T",
"""

JS_INIT_OLD = """      this.say("Hi, I'm PUPA. Ask me anything about the university.", 5200);
      this.scheduleWalk(4600);
"""

JS_INIT_NEW = """      // She does not greet herself here.  What she says first depends
      // on whether there is an account, and that is only known when the
      // account has been read.
      this.scheduleWalk(4600);
"""

JS_CAPABILITIES_OLD = """  function loadCommands() {
"""

JS_CAPABILITIES_NEW = """  // -- what she can answer ---------------------------------------------
  //
  // The catalogue comes from the service, so the welcome screen, the
  // bubble and the commands are made of the same list and cannot
  // disagree about what PUPA can do.
  function loadCapabilities() {
    return fetch("/api/pupa/capabilities", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        state.tips = data.tips || [];
        renderCapabilities(data.groups || []);
      })
      .catch(function () { /* the welcome text stays as it is */ });
  }

  function renderCapabilities(groups) {
    if (!el.capabilityGroups) return;
    el.capabilityGroups.innerHTML = "";
    groups.forEach(function (group) {
      var block = elFrom("div", "capability-group");
      var head = elFrom("div", "capability-group-head");
      head.appendChild(elFrom("span", "capability-group-title", escapeHtml(group.title || "")));
      if (group.blurb) {
        head.appendChild(elFrom("span", "capability-group-blurb", escapeHtml(group.blurb)));
      }
      block.appendChild(head);
      var chips = elFrom("div", "capability-chips");
      (group.items || []).forEach(function (item) {
        var chip = elFrom("button", "capability-chip", escapeHtml(item.title || ""));
        chip.type = "button";
        chip.title = item.question || "";
        if (item.needs_connection) {
          chip.title = (item.question || "") + " -- this one needs a connected account.";
        }
        chip.addEventListener("click", function () {
          askCapability(item);
        });
        chips.appendChild(chip);
      });
      block.appendChild(chips);
      el.capabilityGroups.appendChild(block);
    });
  }

  // A capability is either a command -- run from the student's own
  // record -- or a question, which is asked the ordinary way.
  function askCapability(item) {
    if (!item) return;
    // Nothing can be asked without an account, so a capability that
    // needs one opens the sign-in rather than pretending to answer.
    if (!state.user) {
      openAccountPanel();
      pupa.say("Sign in first, and I will answer that one.", 3200);
      return;
    }
    if (item.command) {
      runCommand(item.command, item.question || "");
      return;
    }
    el.input.value = item.question || "";
    autoSize();
    send(item.question || "", false);
  }

  // -- what she says when there is nothing else to say --------------------
  //
  // A student who has just arrived does not know what to ask, so she
  // says one of the things she can do -- but only while there is
  // nothing else on the screen and only while she is idle.  Once the
  // conversation has started she keeps quiet about it.
  var remindTimer = null;

  function remindWhatSheCanDo() {
    if (!state.tips.length || !state.user) return;
    if (state.busy) return;
    if (pupa.state !== "idle" || pupa.walking || pupa.pointing) return;
    // The welcome screen is taken off the page when the conversation
    // starts, and she does not talk over a conversation.
    if (!el.welcome || !el.welcome.parentNode) return;
    state.tipIndex = (state.tipIndex + 1) % state.tips.length;
    pupa.say(state.tips[state.tipIndex], 4600);
  }

  function startReminders() {
    if (remindTimer) clearInterval(remindTimer);
    remindTimer = setInterval(remindWhatSheCanDo, 19000);
  }

  function loadCommands() {
"""

JS_GATE_OLD = """  function paintAccount() {
    var user = state.user;
    if (user) {
      el.accountBtn.textContent = user.name;
      el.sidebarName.textContent = user.name;
      el.sidebarRole.textContent = user.email;
      el.sidebarAvatar.textContent = (user.name || "?").charAt(0).toUpperCase();
      el.sidebarAvatar.classList.add("on");
    } else {
      el.accountBtn.textContent = "Sign in";
      el.sidebarName.textContent = "Sign in";
      el.sidebarRole.textContent = "to use your own record";
      el.sidebarAvatar.textContent = "?";
      el.sidebarAvatar.classList.remove("on");
    }
    renderPersonalChips();
  }
"""

JS_GATE_NEW = """  function paintAccount() {
    var user = state.user;
    if (user) {
      el.accountBtn.textContent = user.name;
      el.sidebarName.textContent = user.name;
      el.sidebarRole.textContent = user.email;
      el.sidebarAvatar.textContent = (user.name || "?").charAt(0).toUpperCase();
      el.sidebarAvatar.classList.add("on");
    } else {
      el.accountBtn.textContent = "Sign in";
      el.sidebarName.textContent = "Sign in";
      el.sidebarRole.textContent = "to use your own record";
      el.sidebarAvatar.textContent = "?";
      el.sidebarAvatar.classList.remove("on");
    }
    paintGate();
    renderPersonalChips();
  }

  // The gate.
  //
  // The app asks for an account before anything can be asked, so the
  // composer is only there for somebody who is signed in, and the
  // welcome screen keeps only the list of what she can answer.
  function paintGate() {
    var signedIn = !!state.user;
    if (el.gate) el.gate.hidden = signedIn;
    if (el.welcome) el.welcome.classList.toggle("signed-out", !signedIn);
    if (el.composerWrap) el.composerWrap.hidden = !signedIn;
    if (el.palette) el.palette.hidden = !signedIn;
    if (signedIn) {
      if (!state.greeted) {
        state.greeted = true;
        greetStudent(state.user.name);
      }
    } else {
      state.greeted = false;
      pupa.setCostume("welcome");
      pupa.say("Hello. Sign in and I will answer for you.", 6000);
    }
  }

  // The greeting.  A new student is met by PUPA in her party hat, and
  // she says hello by name before she says anything else.
  var greetTimer = null;

  function greetStudent(name) {
    pupa.setCostume("welcome");
    pupa.setState("happy");
    pupa.say("Hello, " + name + ". I am PUPA \\u2014 ask me anything.", 5200);
    if (greetTimer) clearTimeout(greetTimer);
    greetTimer = setTimeout(function () {
      pupa.setCostume("everyday");
    }, 9000);
  }
"""

JS_STORED_OLD = """  function renderAccountPanel() {
"""

JS_STORED_NEW = """  // -- what is stored on this machine -------------------------------------
  //
  // Two different things, and the student may take either of them away:
  //
  //   * the **cached copies** -- the classroom, the calendar, the pages,
  //     the posts, the notices -- which are copies of things that live
  //     somewhere else;
  //   * the **attached accounts** -- the credentials -- which are the
  //     thing that is allowed to fetch those copies again.
  //
  // Emptying a cache removes what is stored.  Detaching an account
  // stops it filling up again.  They are kept apart on purpose.
  function storedSection() {
    var section = elFrom("div", "stored");
    section.appendChild(elFrom("div", "section-head", "What is stored on this machine"));
    var body = elFrom("div", "stored-body");
    body.appendChild(elFrom("div", "record-empty", "Reading\\u2026"));
    section.appendChild(body);

    api("/api/pupa/cached").then(function (data) {
      body.innerHTML = "";
      var cached = data.cached || [];
      var attached = data.attached || [];

      if (!cached.length && !attached.length) {
        body.appendChild(elFrom("div", "record-empty",
          "Nothing is stored for this account yet."));
        return;
      }

      if (attached.length) {
        var att = elFrom("div", "stored-group");
        att.appendChild(elFrom("div", "stored-group-head", "Attached accounts"));
        attached.forEach(function (item) {
          var row = elFrom("div", "stored-row");
          var text = elFrom("div", "stored-text");
          text.appendChild(elFrom("strong", null, escapeHtml(item.title)));
          var line = item.account ? escapeHtml(item.account) : "connected";
          text.appendChild(elFrom("div", "stored-when", line));
          row.appendChild(text);
          var drop = elFrom("button", "mini-btn", "Detach");
          drop.type = "button";
          drop.addEventListener("click", function () {
            api("/me/connectors/" + encodeURIComponent(item.name), { method: "DELETE" })
              .then(function () { return loadAccount(); })
              .then(function () { renderAccountPanel(); })
              .catch(function () { /* the service is not answering */ });
          });
          row.appendChild(drop);
          att.appendChild(row);
        });
        body.appendChild(att);
      }

      if (cached.length) {
        var cache = elFrom("div", "stored-group");
        cache.appendChild(elFrom("div", "stored-group-head", "Cached copies"));
        cached.forEach(function (item) {
          var row = elFrom("div", "stored-row");
          var text = elFrom("div", "stored-text");
          text.appendChild(elFrom("strong", null, escapeHtml(item.title)));
          var detail = escapeHtml(item.detail || "");
          if (item.count) {
            detail = detail + " \\u00b7 " + item.count +
              (item.count === 1 ? " thing" : " things");
          }
          text.appendChild(elFrom("div", "stored-when", detail));
          row.appendChild(text);
          var drop = elFrom("button", "mini-btn", "Remove");
          drop.type = "button";
          drop.addEventListener("click", function () {
            api("/api/pupa/cached/" + encodeURIComponent(item.key), { method: "DELETE" })
              .then(function () { renderAccountPanel(); })
              .catch(function () { /* the service is not answering */ });
          });
          row.appendChild(drop);
          cache.appendChild(row);
        });
        var clear = elFrom("button", "mini-btn", "Clear the cached copies");
        clear.type = "button";
        clear.addEventListener("click", function () {
          api("/api/pupa/cached", { method: "DELETE" })
            .then(function () { renderAccountPanel(); })
            .catch(function () { /* the service is not answering */ });
        });
        cache.appendChild(clear);
        body.appendChild(cache);
      }
    }).catch(function (error) {
      body.innerHTML = "";
      body.appendChild(notice("warn", error.message));
    });

    return section;
  }

  function renderAccountPanel() {
"""

JS_STORED_MOUNT_OLD = """    body.appendChild(connectors);

    // -- the record itself --
"""

JS_STORED_MOUNT_NEW = """    body.appendChild(connectors);

    // -- what is stored, and what can be taken away --
    body.appendChild(storedSection());

    // -- the record itself --
"""

JS_FACTS_OLD = """    } else {
      facts.forEach(function (fact) {
        var item = elFrom("div", "pupa-item");
        item.appendChild(elFrom("strong", null, escapeHtml(fact.key)));
        item.appendChild(document.createTextNode(" is " + escapeHtml(fact.value)));
        about.appendChild(item);
      });
    }
"""

JS_FACTS_NEW = """    } else {
      facts.forEach(function (fact) {
        // Every fact can be taken back on its own: a student who has
        // told PUPA three things does not want to lose the other two
        // because one of them was a mistake.
        var item = elFrom("div", "pupa-item pupa-reminder");
        var text = elFrom("div", "pupa-reminder-body");
        text.appendChild(elFrom("strong", null, escapeHtml(fact.key)));
        text.appendChild(document.createTextNode(" is " + escapeHtml(fact.value)));
        item.appendChild(text);
        var drop = elFrom("button", "mini-btn", "Forget");
        drop.type = "button";
        drop.addEventListener("click", function () {
          api("/api/profile?key=" + encodeURIComponent(fact.key), { method: "DELETE" })
            .then(function () { openPupaPanel(); })
            .catch(function () { /* the service is not answering */ });
        });
        item.appendChild(drop);
        about.appendChild(item);
      });
    }
"""

JS_CHATS_OLD = """    } else {
      kept.slice(0, 8).forEach(function (chat) {
        var row = elFrom("div", "pupa-item");
        row.appendChild(elFrom("strong", null, escapeHtml(chat.title || "(no title)")));
        chats.appendChild(row);
      });
    }
"""

JS_CHATS_NEW = """    } else {
      kept.slice(0, 8).forEach(function (chat) {
        // A chat can be deleted from here as well as from the sidebar.
        var row = elFrom("div", "pupa-item pupa-reminder");
        var text = elFrom("div", "pupa-reminder-body");
        text.appendChild(elFrom("strong", null, escapeHtml(chat.title || "(no title)")));
        row.appendChild(text);
        var drop = elFrom("button", "mini-btn", "Delete");
        drop.type = "button";
        drop.addEventListener("click", function () {
          deleteConversation(chat.id);
          openPupaPanel();
        });
        row.appendChild(drop);
        chats.appendChild(row);
      });
    }
"""

JS_WIRING_OLD = """  el.newChat.addEventListener("click", newChat);
"""

JS_WIRING_NEW = """  // The gate form: the same sign-in the panel offers, put where a new
  // student meets it.
  if (el.gateForm) {
    el.gateForm.addEventListener("submit", function (event) {
      event.preventDefault();
      var message = document.getElementById("gateMessage");
      var email = document.getElementById("gateEmail");
      var password = document.getElementById("gatePassword");
      var button = document.getElementById("gateSignIn");
      message.textContent = "";
      button.disabled = true;
      api("/login", {
        method: "POST",
        body: { email: email.value.trim(), password: password.value }
      }).then(function (data) {
        state.user = data.user;
        paintAccount();
        password.value = "";
      }).catch(function (error) {
        message.textContent = error.message;
        button.disabled = false;
      });
    });
    var toSignUp = document.getElementById("gateSignUp");
    if (toSignUp) toSignUp.addEventListener("click", openAccountPanel);
  }

  el.newChat.addEventListener("click", newChat);
"""

JS_START_OLD = """  // The commands come from the server, so the page and the server can
  // never disagree about what PUPA can do.
  loadCommands();
  pupa.init();
"""

JS_START_NEW = """  // The commands come from the server, so the page and the server can
  // never disagree about what PUPA can do.
  loadCommands();
  // And so does the list of what she can answer.
  loadCapabilities();
  pupa.init();
  // She reminds what she can answer while there is nothing else to
  // read, and she stops once the conversation has started.
  startReminders();
"""

JS_FOCUS_OLD = """  autoSize();
  el.input.focus();
})();
"""

JS_FOCUS_NEW = """  autoSize();
  // The composer is only there for somebody signed in, so the focus
  // goes to the sign-in box until then.
  if (state.user) {
    el.input.focus();
  } else {
    var gateEmail = document.getElementById("gateEmail");
    if (gateEmail) gateEmail.focus();
  }
})();
"""


def main() -> int:
    made = 0
    made += patch("index.html", HTML_GATE_OLD, HTML_GATE_NEW, "pupa-cat-1")
    made += patch("index.html", HTML_CAPABILITIES_OLD, HTML_CAPABILITIES_NEW, "pupa-cat-2")
    made += patch("index.html", HTML_BOW_OLD, HTML_BOW_NEW, "pupa-cat-3")
    made += patch("index.html", HTML_HAT_OLD, HTML_HAT_NEW, "pupa-cat-4")
    made += patch("index.html", HTML_LOAF_OLD, HTML_LOAF_NEW, "pupa-cat-5")
    made += patch("styles.css", CSS_SLEEP_OLD, CSS_SLEEP_NEW, "pupa-cat-6")
    made += patch("styles.css", CSS_IDLE_OLD, CSS_IDLE_NEW, "pupa-cat-7")
    made += patch("styles.css", CSS_BREATHE_OLD, CSS_BREATHE_NEW, "pupa-cat-8")
    made += patch("styles.css", CSS_LIVE_OLD, CSS_LIVE_NEW, "pupa-cat-9")
    made += patch("styles.css", CSS_CHIP_OLD, CSS_CHIP_NEW, "pupa-cat-10")
    made += patch("styles.css", CSS_SUGGESTION_OLD, CSS_SUGGESTION_NEW, "pupa-cat-11")
    made += patch("styles.css", CSS_HIDDEN_OLD, CSS_HIDDEN_NEW, "pupa-cat-12")
    made += patch("styles.css", CSS_WELCOME_OUTFIT_OLD, CSS_WELCOME_OUTFIT_NEW, "pupa-cat-13")
    made += patch("styles.css", CSS_GATE_OLD, CSS_GATE_NEW, "pupa-cat-14")
    made += patch("styles.css", CSS_STORED_OLD, CSS_STORED_NEW, "pupa-cat-15")
    made += patch("app.js", JS_STATE_OLD, JS_STATE_NEW, "pupa-cat-16")
    made += patch("app.js", JS_ELEMENTS_OLD, JS_ELEMENTS_NEW, "pupa-cat-17")
    made += patch("app.js", JS_COSTUME_OLD, JS_COSTUME_NEW, "pupa-cat-18")
    made += patch("app.js", JS_LETTER_OLD, JS_LETTER_NEW, "pupa-cat-19")
    made += patch("app.js", JS_INIT_OLD, JS_INIT_NEW, "pupa-cat-20")
    made += patch("app.js", JS_CAPABILITIES_OLD, JS_CAPABILITIES_NEW, "pupa-cat-21")
    made += patch("app.js", JS_GATE_OLD, JS_GATE_NEW, "pupa-cat-22")
    made += patch("app.js", JS_STORED_OLD, JS_STORED_NEW, "pupa-cat-23")
    made += patch("app.js", JS_STORED_MOUNT_OLD, JS_STORED_MOUNT_NEW, "pupa-cat-24")
    made += patch("app.js", JS_FACTS_OLD, JS_FACTS_NEW, "pupa-cat-25")
    made += patch("app.js", JS_CHATS_OLD, JS_CHATS_NEW, "pupa-cat-26")
    made += patch("app.js", JS_WIRING_OLD, JS_WIRING_NEW, "pupa-cat-27")
    made += patch("app.js", JS_START_OLD, JS_START_NEW, "pupa-cat-28")
    made += patch("app.js", JS_FOCUS_OLD, JS_FOCUS_NEW, "pupa-cat-29")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
