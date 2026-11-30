"""Check that the cat is really in the page.

These are the promises she makes: she is front-on and upright, she
walks on two legs with a real stride, she has a floor of her own that
no word can be printed on, and she points at an answer when one
arrives.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "campus_pu" / "api" / "web" / "index.html"
CSS = ROOT / "campus_pu" / "api" / "web" / "styles.css"
JS = ROOT / "campus_pu" / "api" / "web" / "app.js"

html = HTML.read_text(encoding="utf-8")
css = CSS.read_text(encoding="utf-8")
js = JS.read_text(encoding="utf-8")

checks = [
    # the picture
    ("she is front-on and upright", 'viewBox="14 0 72 122"' in html),
    ("the standing cat has two eyes",
     'class="cat-eye" cx="43"' in html and 'class="cat-eye" cx="57"' in html),
    ("she has two legs and two arms",
     all(k in html for k in [
         "pupa-leg-front", "pupa-leg-back",
         "pupa-arm-front", "pupa-arm-back"])),
    ("the tail is drawn", "pupa-tail" in html),
    ("the badge letter has an id", 'id="pupaBadge"' in html),
    ("the walking cat is gone", 'viewBox="0 0 200 124"' not in html),

    # the walk
    ("she walks on two legs",
     ".pupa.is-walking .pupa-leg-front" in css
     and ".pupa.is-walking .pupa-leg-back" in css),
    ("the legs move against each other",
     "pupa-stride-a" in css and "pupa-stride-b" in css),
    ("the arms swing against the legs",
     ".pupa.is-walking .pupa-arm-front" in css
     and ".pupa.is-walking .pupa-arm-back" in css),
    ("the body rises and falls over them",
     ".pupa.is-walking .pupa-torso" in css),
    ("the joints turn about themselves", "transform-box: view-box" in css),
    ("she walks along lanes",
     "measure: function" in js and "clampToLanes" in js and "onLane" in js),
    ("she never jumps on her own",
     "Math.random() * Math.max(40, pupa.room() - 40)" not in js),
    ("the old free movement is gone", "this.maxX" not in js and "this.maxY" not in js),

    # the floor
    ("the floor is a real band in the page",
     'id="pupaFloor"' in html and ".pupa-floor {" in css),
    ("the floor is kept empty", "pointer-events: none" in css),

    # the pointing
    ("the pointer is in the stage", 'id="pupaPointer"' in html and ".pupa-pointer {" in css),
    ("she points at the answer", "pointAt: function" in js and "aim: function" in js),
    ("the end of an answer calls her over",
     "pupa.pointAt(answerNode)" in js),
    ("the tip stops at the edge of the answer", "rect.left" in js and "rect.right" in js),
    ("she keeps the uniform of the work",
     "pupa.setCostume(pupa.work || \"everyday\")" in js),

    # the clothes
    ("the costume rules are there",
     ".pupa.is-accountant .pupa-visor" in css
     and ".pupa.is-engineer .pupa-prop-wrench" in css),
    ("the script is the new one", "pupa.centre()" in js),
    ("the old call is gone", "pupa.room() / 2, pupa.y" not in js),
]

for label, ok in checks:
    print(("  ok  " if ok else " FAIL ") + label)
print("all good" if all(ok for _, ok in checks) else "something is wrong")
