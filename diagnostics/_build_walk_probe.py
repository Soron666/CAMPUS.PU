"""Build the page that shows the walk, one phase at a time.

A cat that slides across the floor looks exactly like a cat that walks,
until you stop the clock and look at the legs.  So this page freezes
the stride at four phases -- the same keyframes, the same stylesheet,
the same cat as the app serves -- and puts them side by side.

It also asks a question the stylesheet has to answer correctly: where
does a transform pivot when the stylesheet says `transform-origin:
62px 88px` and the SVG's viewBox starts at x = 14?  If the answer is
"not where you meant it", every joint in the cat is turning about the
wrong point, and that is exactly what a walk that looks like a hover
would look like.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "campus_pu" / "api" / "web"
OUT = ROOT / "diagnostics" / "_pupa_walk.html"

html = (WEB / "index.html").read_text(encoding="utf-8")
css = (WEB / "styles.css").read_text(encoding="utf-8")

# The cat, straight out of the page.  Only the inside of the button:
# the button itself is built here, so that the pose can be put on it.
start = html.find('<button class="pupa"')
open_end = html.find(">", start)
end = html.find("</button>", open_end)
if start < 0 or end < 0:
    raise SystemExit("could not find the cat in index.html")
cat = html[open_end + 1:end]

# The four phases of one stride.  The animation alternates, so its
# period is twice the duration: a delay of -0.31s is the far end of
# the swing and -0.155s is the middle of it.
PHASES = [
    ("the swing begins", "0s"),
    ("the foot lifts", "-0.155s"),
    ("the foot is planted", "-0.31s"),
    ("the foot pushes off", "-0.465s"),
]


def phase_cell(label, delay):
    body = cat.replace('id="pupaBadge"', 'id="badge-%s"' % label.replace(" ", "-"))
    return (
        '<div class="cell"><div class="pupa-stage phase" style="--d: %s">'
        '<button class="pupa is-walking is-everyday" type="button">%s</button>'
        "</div><p>%s</p></div>" % (delay, body, label)
    )


rows = "".join(phase_cell(label, delay) for label, delay in PHASES)

page = """<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8" />
<title>PUPA — the walk, one phase at a time</title>
<style>
{css}
</style>
<style>
  body {{
    margin: 0;
    padding: 18px;
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
  }}
  h1 {{ font-size: 17px; margin: 0 0 4px; }}
  h2 {{ font-size: 12px; margin: 20px 0 6px; color: var(--text-muted); }}
  p.lead {{ margin: 0 0 14px; color: var(--text-muted); font-size: 12px; }}
  .row {{ display: flex; flex-wrap: wrap; gap: 8px; }}
  .cell {{
    width: 152px;
    padding: 5px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--bg-raised);
    text-align: center;
  }}
  .cell p {{ margin: 4px 0 0; font-size: 10px; color: var(--text-muted); }}
  .cell .pupa-stage {{
    position: relative;
    inset: auto;
    height: 250px;
    width: 100%;
    display: flex;
    justify-content: center;
    align-items: flex-start;
    background:
      repeating-linear-gradient(to bottom,
        transparent 0 24px,
        rgba(0,0,0,.06) 24px 25px);
  }}
  /* The floor she walks on, so that the gap under a lifted paw can be
     seen rather than guessed at. */
  .cell .pupa-stage::after {{
    content: "";
    position: absolute;
    left: 6px;
    right: 6px;
    bottom: 20px;
    height: 2px;
    background: #e5484d;
    opacity: .55;
  }}
  .cell .pupa {{
    position: relative;
    left: 0 !important;
    top: 68px !important;
    transform: scale(1.35);
    transform-origin: top center;
    transition: none;
  }}

  /* The clock is stopped.  Everything that moves while she walks is
     held at the same point in the cycle, so the four cells are four
     moments of one stride and not four different cats. */
  .phase .pupa-leg-front,
  .phase .pupa-leg-back,
  .phase .pupa-arm-front,
  .phase .pupa-arm-back,
  .phase .pupa-torso,
  .phase .pupa-head,
  .phase .pupa-tail {{
    animation-play-state: paused;
    animation-delay: var(--d, 0s);
  }}

  /* Where does a joint turn?  The red dot is the hip of the near leg,
     exactly where it should be.  The blue line is the leg.  If the
     leg swings about the dot, the origin means what it says; if it
     swings about a point to the right of the dot, every joint in the
     cat is turning about the wrong place. */
  .pivots {{ display: flex; gap: 18px; flex-wrap: wrap; }}
  .pivot {{ border: 1px solid var(--border); border-radius: 10px; padding: 6px; }}
  .pivot p {{ margin: 4px 0 0; font-size: 11px; color: var(--text-muted); }}
  .probe-a {{ transform-box: view-box; transform-origin: 62px 88px; transform: rotate(30deg); }}
  .probe-b {{ transform-box: view-box; transform-origin: 48px 88px; transform: rotate(30deg); }}
</style>
</head>
<body>
<h1>PUPA — the walk, one phase at a time</h1>
<p class="lead">The same keyframes and the same stylesheet as the app. The clock is stopped in each cell.</p>

<h2>One stride, four moments</h2>
<div class="row">{rows}</div>

<h2>Where does a joint turn?</h2>
<div class="pivots">
  <div class="pivot">
    <svg viewBox="14 0 72 122" width="200" height="340">
      <line x1="14" y1="88" x2="86" y2="88" stroke="#bbb" stroke-width="0.8" />
      <circle cx="62" cy="88" r="2.6" fill="#e5484d" />
      <g class="probe-a">
        <line x1="62" y1="88" x2="62" y2="116" stroke="#2f6feb" stroke-width="3" />
        <ellipse cx="62" cy="117" rx="5" ry="3" fill="#2f6feb" />
      </g>
    </svg>
    <p>A &mdash; transform-origin: 62px 88px</p>
  </div>
  <div class="pivot">
    <svg viewBox="14 0 72 122" width="200" height="340">
      <line x1="14" y1="88" x2="86" y2="88" stroke="#bbb" stroke-width="0.8" />
      <circle cx="62" cy="88" r="2.6" fill="#e5484d" />
      <g class="probe-b">
        <line x1="62" y1="88" x2="62" y2="116" stroke="#2f6feb" stroke-width="3" />
        <ellipse cx="62" cy="117" rx="5" ry="3" fill="#2f6feb" />
      </g>
    </svg>
    <p>B &mdash; transform-origin: 48px 88px</p>
  </div>
</div>
</body>
</html>
""".format(css=css, rows=rows)

OUT.write_text(page, encoding="utf-8")
print("diagnostics/_pupa_walk.html is built")
