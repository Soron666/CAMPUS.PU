"""The panel's items can be opened, and the notice comes faster.

The student asked for the PUPA notifications to be clickable, and for
PUPA to say something as soon as she gets something.  So:

* every item in "What matters right now" carries the address of the
  thing it is about -- the classroom page the work is in, or the sheet
  the teacher posted -- and the panel says how to see the rest of the
  list;
* the notices are looked for every **thirty seconds** and not every
  minute and a half, because a message that arrives in a group is a
  question that is being asked now;
* a notification whose address ends in "#pupa" opens the panel, which is
  where the thing it is about is on the list.

Usage:
    python diagnostics/_patch_the_panel_links_and_the_faster_notice.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


def main() -> int:
    app_js = ROOT / "campus_pu" / "api" / "web" / "app.js"
    styles = ROOT / "campus_pu" / "api" / "web" / "styles.css"

    # -- the items of the panel carry their address -------------------------
    splice(
        app_js,
        '''      items.slice(0, 8).forEach(function (item) {
        var row = elFrom("div", "pupa-item");
        row.appendChild(elFrom("strong", null, escapeHtml(item.title)));
        if (item.why) {
          row.appendChild(elFrom("div", "pupa-why", escapeHtml(item.why)));
        }
        important.appendChild(row);
      });''',
        '''      items.slice(0, 8).forEach(function (item) {
        var row = elFrom("div", "pupa-item");
        row.appendChild(elFrom("strong", null, escapeHtml(item.title)));
        if (item.why) {
          row.appendChild(elFrom("div", "pupa-why", escapeHtml(item.why)));
        }
        // Every item says where it is.  A line the student cannot open
        // is a line the student has to go and look for.
        if (item.link) {
          var open = elFrom("a", "pupa-link", "open it");
          open.href = item.link;
          open.target = "_blank";
          open.rel = "noopener";
          row.appendChild(open);
        }
        important.appendChild(row);
      });
      if (items.length > 8) {
        important.appendChild(elFrom("div", "pupa-empty",
          "...and " + (items.length - 8) + " more. Say **show all** to see " +
          "every one of them."));
      }''',
        "the panel items can be opened",
    )

    # -- the notices come faster -------------------------------------------
    splice(
        app_js,
        '''    learn.timers.push(setInterval(pollNotices, 90000));''',
        '''    // A message that arrives in a group is a question that is being
    // asked now, and not in a minute and a half.
    learn.timers.push(setInterval(pollNotices, 30000));''',
        "the notices are looked for every thirty seconds",
    )

    # -- a clicked notification opens the panel -----------------------------
    splice(
        app_js,
        '''      loadConversations();
      renderHistory();
      return data;''',
        '''      loadConversations();
      renderHistory();
      // A notification that was clicked carries "#pupa" in its address,
      // and the panel is where the thing the notice was about is on the
      // list.
      if (window.location.hash === "#pupa" && state.user) {
        openPupaPanel();
      }
      return data;''',
        "a clicked notification opens the panel",
    )

    # -- and the link is drawn like a link ----------------------------------
    splice(
        styles,
        '''.pupa-item .pupa-why { color: var(--text-muted); font-size: 11.5px; }
.pupa-item .pupa-when { color: var(--accent-text); font-weight: 600; font-size: 11.5px; }
''',
        '''.pupa-item .pupa-why { color: var(--text-muted); font-size: 11.5px; }
.pupa-item .pupa-when { color: var(--accent-text); font-weight: 600; font-size: 11.5px; }
.pupa-item .pupa-link {
  display: inline-block; margin-top: 6px;
  color: var(--accent-text); font-size: 11.5px; font-weight: 600;
  text-decoration: none; border-bottom: 1px solid currentColor;
}
.pupa-item .pupa-link:hover { text-decoration: underline; }
''',
        "the link is drawn like a link",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
