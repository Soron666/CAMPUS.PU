"""The panel keeps itself up to date while it is open.

What matters now is not the same thing at nine in the morning as it is
at nine at night, and a message that arrives while the drawer is open
is a thing the student needs to see.  So the panel is asked again every
two minutes while it is open, and the cards are redrawn in place.

Usage:
    python diagnostics/_patch_the_panel_refreshes_itself.py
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

    splice(
        app_js,
        '''  function openPupaPanel() {
    if (!state.user) {
      openAccountPanel();
      return;
    }
    openDrawer("PUPA", "What she knows about you");
    var body = elFrom("div", "pupa-panel");
    body.appendChild(elFrom("div", "pupa-empty", "Loading..."));
    el.drawerBody.appendChild(body);
    fetch("/api/pupa/panel", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) { renderPupaPanel(data); })
      .catch(function () {
        el.drawerBody.innerHTML = "";
        el.drawerBody.appendChild(
          elFrom("div", "pupa-empty", "The service is not answering.")
        );
      });
  }''',
        '''  function openPupaPanel() {
    if (!state.user) {
      openAccountPanel();
      return;
    }
    openDrawer("PUPA", "What she knows about you");
    var body = elFrom("div", "pupa-panel");
    body.appendChild(elFrom("div", "pupa-empty", "Loading..."));
    el.drawerBody.appendChild(body);
    fetch("/api/pupa/panel", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        renderPupaPanel(data);
        startThePanelRefresh();
      })
      .catch(function () {
        el.drawerBody.innerHTML = "";
        el.drawerBody.appendChild(
          elFrom("div", "pupa-empty", "The service is not answering.")
        );
      });
  }

  // The panel keeps itself up to date while it is open.
  //
  // What matters now is not the same thing at nine in the morning as it
  // is at nine at night: work that was due this week becomes work that
  // is due today, and a message that arrives while the drawer is open
  // is a thing the student needs to see.  So the panel is asked again
  // every two minutes, and the cards are redrawn in place.
  var panelTimer = null;

  function stopThePanelRefresh() {
    if (panelTimer) {
      window.clearInterval(panelTimer);
      panelTimer = null;
    }
  }

  function startThePanelRefresh() {
    stopThePanelRefresh();
    panelTimer = window.setInterval(function () {
      if (!el.drawer.classList.contains("open")) {
        stopThePanelRefresh();
        return;
      }
      fetch("/api/pupa/panel", { headers: { Accept: "application/json" } })
        .then(function (r) { return r.json(); })
        .then(function (data) { renderPupaPanel(data); })
        .catch(function () { /* the service is not answering; the panel stays as it is */ });
    }, 120000);
  }''',
        "the panel refreshes itself",
    )

    splice(
        app_js,
        '''  function openDrawer(kicker, title) {
    el.drawerKicker.textContent = kicker;''',
        '''  function openDrawer(kicker, title) {
    // Any other drawer takes over, and the panel stops asking.
    stopThePanelRefresh();
    el.drawerKicker.textContent = kicker;''',
        "another drawer takes over",
    )

    splice(
        app_js,
        '''  function closeDrawer() {
    el.drawer.classList.remove("open");
    el.scrim.classList.remove("on");
  }''',
        '''  function closeDrawer() {
    stopThePanelRefresh();
    el.drawer.classList.remove("open");
    el.scrim.classList.remove("on");
  }''',
        "the panel stops when it closes",
    )

    # -- and the row under the box is asked again now and then --------------
    splice(
        app_js,
        '''    learn.timers.push(setInterval(pollNotices, 30000));
    learn.timers.push(setInterval(pollCorpus, 60000));''',
        '''    learn.timers.push(setInterval(pollNotices, 30000));
    // The questions under the box are written by the model from the
    // student's own record, so they are asked for again now and then:
    // what the student needs this week is not what they needed last
    // week.
    learn.timers.push(setInterval(loadSuggestions, 120000));
    learn.timers.push(setInterval(pollCorpus, 60000));''',
        "the row under the box is asked again",
    )

    # -- and the panel is asked again when the student comes back ----------
    splice(
        app_js,
        '''  function watchForNotices() {''',
        '''  // When the student comes back to the tab, the cards are asked for
  // again: the ones they left behind are not the ones that are there
  // now.
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) return;
    if (!el.drawer || !el.drawer.classList.contains("open")) return;
    if (el.drawerTitle.textContent !== "What she knows about you") return;
    openPupaPanel();
  });

  function watchForNotices() {''',
        "the panel is asked again when the student comes back",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
