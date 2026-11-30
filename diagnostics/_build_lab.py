"""Build the laboratory page for the cat.

It takes the *real* index.html and the *real* styles.css and inlines
them, so that what is on the laboratory page is exactly what the app
serves.  A laboratory that shows a copy of the cat is a laboratory
that can be wrong.

It shows both of her shapes: the one on all fours and the one up on
her hind legs.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "campus_pu" / "api" / "web"
OUT = ROOT / "diagnostics" / "cat.html"

html = (WEB / "index.html").read_text(encoding="utf-8")
css = (WEB / "styles.css").read_text(encoding="utf-8")

# The cat herself, straight out of the page.  Only the *inside* of the
# button is taken: the button itself is built here, so that the
# costume and the pose can be put on it.  (A button inside a button is
# not HTML, and the browser throws the inner one away.)
start = html.find('<button class="pupa"')
open_end = html.find(">", start)
end = html.find("</button>", open_end)
if start < 0 or end < 0:
    raise SystemExit("could not find the cat in index.html")
cat = html[open_end + 1:end]

COSTUMES = ["everyday", "teacher", "engineer", "accountant", "librarian", "reader"]
STATES = [
    "idle", "walking", "talking", "licking", "sitting", "sleeping",
    "dancing", "waving", "pointing",
]


def cell(label, costume, state):
    body = cat.replace('id="pupaBadge"', 'id="badge-%s-%s"' % (costume, state))
    return (
        '<div class="cell"><div class="pupa-stage">'
        '<button class="pupa is-%s is-%s" type="button">%s</button>'
        "</div><p>%s &middot; %s</p></div>" % (costume, state, body, costume, state)
    )


rows = []
rows.append("<h2>Every pose</h2>")
rows.append('<div class="row">%s</div>' % "".join(cell(n, "teacher", n) for n in STATES))
rows.append("<h2>Every costume</h2>")
rows.append('<div class="row">%s</div>' % "".join(cell(n, n, "idle") for n in COSTUMES))
rows.append('<div class="row">%s</div>' % "".join(cell(n, n, "walking") for n in COSTUMES))

page = """<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8" />
<title>PUPA — the laboratory</title>
<style>
{css}
</style>
<style>
  /* The laboratory: the cat at a size where the proportions can be
     judged, in every costume and every pose. */
  body {{
    margin: 0;
    padding: 20px;
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
  }}
  h1 {{ font-size: 18px; margin: 0 0 4px; }}
  h2 {{ font-size: 13px; margin: 22px 0 8px; color: var(--text-muted); }}
  p.lead {{ margin: 0 0 16px; color: var(--text-muted); font-size: 13px; }}
  .row {{ display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 18px; }}
  .cell {{
    width: 300px;
    padding: 8px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--bg-raised);
    text-align: center;
  }}
  .cell p {{ margin: 4px 0 0; font-size: 11px; color: var(--text-muted); }}
  .cell .pupa-stage {{
    position: relative;
    inset: auto;
    height: 320px;
    width: 100%;
    display: flex;
    justify-content: center;
    align-items: flex-start;
  }}
  .cell .pupa {{
    position: relative;
    left: 0 !important;
    top: 6px !important;
    transform: scale(2.3);
    transform-origin: top center;
    transition: none;
  }}
</style>
</head>
<body>
<h1>PUPA — the laboratory</h1>
<p class="lead">Both of her shapes, every costume and every pose, so that a wrong joint cannot hide.</p>
{rows}
</body>
</html>
""".format(css=css, rows="\n".join(rows))

OUT.write_text(page, encoding="utf-8")
print("diagnostics/cat.html is built")
