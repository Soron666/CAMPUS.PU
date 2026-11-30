"""A note on the thread, so a stuck run can be seen rather than guessed at.

The command path adds its messages to the thread and then answers.  When
the messages do not appear, the only way to find out why is to watch
where the run stops, and the thread itself is the one thing that is
always in the page.

This is a diagnostic and nothing more: it writes a ``data-note``
attribute on the thread, and it says nothing to the student.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "campus_pu" / "api" / "web" / "app.js"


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


js, bom = read(JS)

js = swap(
    js,
    """  function runCommand(name, question) {
    if (state.busy) return;
    state.busy = true;
    el.send.disabled = true;

    if (el.welcome && el.welcome.parentNode) el.welcome.parentNode.removeChild(el.welcome);
    if (question) addUserMessage(question);

    var bot = addBotMessage();
""",
    """  function runCommand(name, question) {
    // A note on the thread, so that a run which does not show up can be
    // seen rather than guessed at.  It says nothing to the student.
    var note = function (text) {
      try { el.thread.setAttribute("data-note", text); } catch (e) { /* no thread */ }
    };
    note("run-start " + name + " busy=" + state.busy);
    if (state.busy) return;
    state.busy = true;
    el.send.disabled = true;

    if (el.welcome && el.welcome.parentNode) el.welcome.parentNode.removeChild(el.welcome);
    note("run-welcome-gone children=" + el.thread.children.length);
    if (question) addUserMessage(question);
    note("run-user-added children=" + el.thread.children.length);

    var bot = addBotMessage();
    note("run-bot-added children=" + el.thread.children.length);
""",
    "the start of runCommand",
)

js = swap(
    js,
    """      touchConversation(question || data.title || name);
    }).catch(function (error) {
""",
    """      touchConversation(question || data.title || name);
      note("run-done children=" + el.thread.children.length);
    }).catch(function (error) {
      note("run-error children=" + el.thread.children.length);
""",
    "the end of runCommand",
)

write(JS, js, bom)
print("app.js: the thread now carries a note about the last run")
