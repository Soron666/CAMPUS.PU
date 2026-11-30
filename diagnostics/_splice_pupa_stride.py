"""Give PUPA a stride that reads as walking.

She was sliding.  The cat moved across the floor and the legs moved
four pixels, which is a cat being dragged rather than a cat walking.

The pivot was never the problem -- the joints turn about exactly the
right places (diagnostics/_origin_probe.html proves it).  The problem
is the size of the movement, and the missing lift:

  * A foot that leaves the ground shows a gap under the paw.  That
    gap is the whole of the difference between walking and hovering,
    so the swing now lifts the foot seven units clear of the floor.

  * The body rises and falls over the legs.  It used to rise two and
    a half pixels, which is nothing at this size; it is three now,
    and the arms and the head rise with it so that they stay attached
    to the body.

  * The arms swing against the legs, from side to side rather than
    from one end of the swing to the other, so that a cat walking
    towards you looks like it is walking towards you.

The cycle is written out in full (0, 25, 50, 75, 100 per cent) rather
than as a swing from one end to the other, because a walk has a moment
when both feet are on the ground and a moment when neither of them is.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = ROOT / "campus_pu" / "api" / "web" / "styles.css"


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


css, bom = read(CSS)

# ── the rules that say which animation runs when she walks ──────

css = swap(
    css,
    """.pupa.is-walking .pupa-leg-front { animation: pupa-stride-a .62s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-leg-back { animation: pupa-stride-b .62s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-arm-front { animation: pupa-arm-swing .62s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-arm-back { animation: pupa-arm-swing-b .62s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-torso { animation: pupa-bob .31s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-head { animation: pupa-head-bob .62s ease-in-out infinite alternate; }
.pupa.is-walking .pupa-tail { animation-duration: 1.3s; }
""",
    """.pupa.is-walking .pupa-leg-front { animation: pupa-stride-a .62s ease-in-out infinite; }
.pupa.is-walking .pupa-leg-back { animation: pupa-stride-b .62s ease-in-out infinite; }
.pupa.is-walking .pupa-arm-front { animation: pupa-arm-swing .62s ease-in-out infinite; }
.pupa.is-walking .pupa-arm-back { animation: pupa-arm-swing-b .62s ease-in-out infinite; }
.pupa.is-walking .pupa-torso { animation: pupa-bob .62s ease-in-out infinite; }
.pupa.is-walking .pupa-head { animation: pupa-head-bob .62s ease-in-out infinite; }
.pupa.is-walking .pupa-tail { animation: pupa-tail-walk 1.3s ease-in-out infinite; }
""",
    "the walking rules",
)

# ── the stride itself ──────────────────────────────────────────

css = swap(
    css,
    """/* The stride: one leg and then the other.  The leg coming forward is
 * foreshortened -- it looks shorter, the way a leg coming towards you
 * looks shorter -- and the leg going back looks longer. */
@keyframes pupa-stride-a {
  from { transform: scaleY(1) rotate(-8deg); }
  to { transform: scaleY(.84) rotate(8deg); }
}
@keyframes pupa-stride-b {
  from { transform: scaleY(.84) rotate(8deg); }
  to { transform: scaleY(1) rotate(-8deg); }
}
/* The arms swing against the legs. */
@keyframes pupa-arm-swing {
  from { transform: rotate(-13deg); }
  to { transform: rotate(13deg); }
}
@keyframes pupa-arm-swing-b {
  from { transform: rotate(13deg); }
  to { transform: rotate(-13deg); }
}
@keyframes pupa-bob {
  from { transform: translateY(0); }
  to { transform: translateY(-2.5px); }
}
""",
    """/* The stride: one leg and then the other, written out in full.
 *
 * A quarter of the way through, the foot is in the air: it is lifted
 * seven units, which puts a clear gap between the paw and the floor,
 * and it is foreshortened, which is what a leg coming towards you
 * looks like.  At half past, the foot is on the ground again and the
 * other one is in the air.  A walk has a moment when both feet are
 * down and a moment when neither of them is, and that is the whole of
 * the difference between walking and sliding.
 *
 * Before, the leg moved four pixels and the cat slid across the
 * floor.  A four pixel movement is not a step; it is a twitch. */
@keyframes pupa-stride-a {
  0%   { transform: translate(0, 0) rotate(-4deg) scaleY(1); }
  25%  { transform: translate(-4px, -7px) rotate(-18deg) scaleY(.86); }
  50%  { transform: translate(0, 0) rotate(3deg) scaleY(.97); }
  75%  { transform: translate(4px, -7px) rotate(17deg) scaleY(.86); }
  100% { transform: translate(0, 0) rotate(-4deg) scaleY(1); }
}
@keyframes pupa-stride-b {
  0%   { transform: translate(4px, -7px) rotate(16deg) scaleY(.88); }
  25%  { transform: translate(0, 0) rotate(-3deg) scaleY(.98); }
  50%  { transform: translate(-4px, -7px) rotate(-16deg) scaleY(.88); }
  75%  { transform: translate(0, 0) rotate(4deg) scaleY(1); }
  100% { transform: translate(4px, -7px) rotate(16deg) scaleY(.88); }
}
/* The arms swing against the legs, and they rise and fall with the
 * body, so that they never come away from her shoulders. */
@keyframes pupa-arm-swing {
  0%   { transform: translateY(-3px) rotate(-19deg); }
  25%  { transform: translateY(0) rotate(-12deg); }
  50%  { transform: translateY(-3px) rotate(17deg); }
  75%  { transform: translateY(0) rotate(10deg); }
  100% { transform: translateY(-3px) rotate(-19deg); }
}
@keyframes pupa-arm-swing-b {
  0%   { transform: translateY(-3px) rotate(17deg); }
  25%  { transform: translateY(0) rotate(10deg); }
  50%  { transform: translateY(-3px) rotate(-19deg); }
  75%  { transform: translateY(0) rotate(-12deg); }
  100% { transform: translateY(-3px) rotate(17deg); }
}
/* The body rises over the leg that is pushing her up and drops while
 * the other one swings through.  Two rises to every stride. */
@keyframes pupa-bob {
  0%   { transform: translateY(-3px); }
  25%  { transform: translateY(0); }
  50%  { transform: translateY(-3px); }
  75%  { transform: translateY(0); }
  100% { transform: translateY(-3px); }
}
""",
    "the stride keyframes",
)

# ── the head and the tail ───────────────────────────────────────

css = swap(
    css,
    """@keyframes pupa-head-bob {
  from { transform: translateY(0) rotate(-1.5deg); }
  to { transform: translateY(-2.5px) rotate(1.5deg); }
}
""",
    """@keyframes pupa-head-bob {
  0%   { transform: translateY(-3px) rotate(-2deg); }
  25%  { transform: translateY(0) rotate(1deg); }
  50%  { transform: translateY(-3px) rotate(2deg); }
  75%  { transform: translateY(0) rotate(-1deg); }
  100% { transform: translateY(-3px) rotate(-2deg); }
}
/* The tail keeps time with the stride and rides up and down with the
 * body, so that it never comes away from her back. */
@keyframes pupa-tail-walk {
  0%   { transform: translateY(-3px) rotate(-11deg); }
  25%  { transform: translateY(0) rotate(-4deg); }
  50%  { transform: translateY(-3px) rotate(15deg); }
  75%  { transform: translateY(0) rotate(8deg); }
  100% { transform: translateY(-3px) rotate(-11deg); }
}
""",
    "the head bob",
)

write(CSS, css, bom)
print("styles.css: the stride reads as a walk")
