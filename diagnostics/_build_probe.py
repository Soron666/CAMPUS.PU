"""Probe: why is the costume not showing?

Renders one cat in the teacher costume and writes down what the
browser actually thinks the computed display of each costume group is.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "campus_pu" / "api" / "web"
OUT = ROOT / "diagnostics" / "_pupa_probe.html"

html = (WEB / "index.html").read_text(encoding="utf-8")
css = (WEB / "styles.css").read_text(encoding="utf-8")

start = html.find('<button class="pupa"')
end = html.find("</button>", start)
cat = html[start:end]

page = """<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8" />
<title>PUPA — probe</title>
<style>
{css}
</style>
<style>
  body {{ margin: 0; padding: 24px; background: var(--bg); font-family: var(--sans); }}
  .pupa-stage {{ position: relative; inset: auto; height: 200px; }}
  .pupa {{ position: relative; left: 0 !important; top: 0 !important; transform: scale(2); }}
  #report {{ font-family: var(--mono); font-size: 13px; white-space: pre; }}
</style>
</head>
<body>
<div class="pupa-stage">
<button class="pupa is-teacher is-idle" type="button" id="cat">{cat}</button>
</div>
<div id="report">…</div>
<script>
  (function () {{
    var names = [
      "pupa-cloth-coat", "pupa-cloth-vest", "pupa-cloth-overalls",
      "pupa-badge", "pupa-glasses", "pupa-visor", "pupa-hat",
      "pupa-hold-book", "pupa-hold-calculator", "pupa-hold-wrench",
      "pupa-collar", "pupa-eyes", "pupa-torso"
    ];
    var lines = [];
    names.forEach(function (name) {{
      var node = document.querySelector("#cat ." + name);
      if (!node) {{
        lines.push(name + " : NOT IN THE DOM");
        return;
      }}
      var style = getComputedStyle(node);
      var box = node.getBoundingClientRect();
      lines.push(
        name + " : display=" + style.display +
        " visibility=" + style.visibility +
        " opacity=" + style.opacity +
        " box=" + Math.round(box.width) + "x" + Math.round(box.height)
      );
    }});
    document.getElementById("report").textContent = lines.join("\\n");
  }})();
</script>
</body>
</html>
""".format(css=css, cat=cat)

OUT.write_text(page, encoding="utf-8")
print("diagnostics/_pupa_probe.html is built")
