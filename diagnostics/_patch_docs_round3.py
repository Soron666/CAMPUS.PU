"""Write down the two things this round found.

**The Google connection stays.**  The student connected Google once and
then found the assistant saying "Google Classroom is not connected for
this account" while the panel said CONNECTED.  Three things caused it,
and they are written down so that they are not found again the hard
way: the account chooser's tile is a button and the reader clicked the
wrapper; the password page was answered in the wrong order; and a
renewal was thrown away when the reading that asked for it failed.

**The carried pose is drawn.**  She was standing on her feet while she
was being carried, which is a cat that is standing with a hand in the
way and not a cat that is being carried.  The legs that dangle are drawn
for this pose and shown only while she is held, the way the loaf is.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

README_EDITS: list[tuple[str, str]] = [
    (
        """The **Sign in again** button on the Google card is there for the times
you want to do it yourself: press it and a browser window opens with
Google's own form, or leave the password box empty and the assistant
signs in with the password it kept. The cookies that are alive after a
reading are the ones that are kept, so the session is not written down
once and left to go stale.
""",
        """The **Sign in again** button on the Google card is there for the times
you want to do it yourself: press it and a browser window opens with
Google's own form, or leave the password box empty and the assistant
signs in with the password it kept. The cookies that are alive after a
reading are the ones that are kept, so the session is not written down
once and left to go stale.

**The connection stays until you take it apart.** Google hands out a
session and then checks it, and every so often it asks for the password
again -- so the reading answers that question itself, from the password
it kept, and the session is renewed without you. The renewal is kept
even when the reading that asked for it failed, because the cookies
Google handed out on the way to the failure are the session that is
alive. Nothing but the **Disconnect** button on the Google card takes
the connection away.

**The panel and the answer say the same thing.** They used to ask
different questions -- the panel asked whether there was a connector
record, and the answer asked whether there was a session that worked --
so the panel could say CONNECTED while the answer said *"Google Classroom
is not connected for this account"*. Both now ask the same question, in
one place, and give the same answer.
""",
    ),
    (
        """* **She is carried the way a cat is carried.** Pick her up and she does
  not hang limply: one arm goes straight out to the side, the other paw
  comes up over her face, her head is cocked over towards the paw, and a
  hand is closed round her chest. Put her down and she shakes herself off.
""",
        """* **She is carried the way a cat is carried.** Pick her up and she does
  not hang limply: one arm goes straight out to the side, the other paw
  comes up over her face, her head is cocked over towards the paw, and a
  hand is closed round her chest -- a palm, four fingers and a thumb. She
  is **not standing on anything**: the legs that reach the floor are put
  away and two legs that dangle are shown instead, bent at the knee with
  the feet turned back. A cat that is carried and still has her feet on
  the floor is a cat that is standing with a hand in the way. Put her
  down and she shakes herself off.
""",
    ),
]

AGENTS_EDITS: list[tuple[str, str]] = [
    (
        """116. **A cat that is left alone goes to sleep.** When the tab is hidden she
    curls up, and when you come back she stretches and says so. It costs
    nothing, and it is what a cat does.
""",
        """116. **A cat that is left alone goes to sleep.** When the tab is hidden she
    curls up, and when you come back she stretches and says so. It costs
    nothing, and it is what a cat does.
117. **The account chooser's tile is a button.** The element that carries
    the address is not always the element that can be clicked: Google's
    account tile is a `<button>`, and the `<li>` around it is a wrapper
    with no handler on it. Clicking the wrapper is clicking nothing, and
    the sign-in then stands on the chooser for ever.
118. **The password is answered before the account.** A page with a
    password box on it is a page that wants the password, and nothing
    else on it is an answer to that -- the address is still in a corner
    of the password page. A reader that looks for the account first
    clicks the address and goes back to the beginning of the step, and
    the password it already had never gets typed.
119. **A renewal is kept even when the reading failed.** Google's journey
    hands out new cookies on the way, and they are the session that is
    alive. A reading that throws them away makes the next reading start
    from the dead session again.
120. **One question, one answer.** The panel and the answer both ask
    which of Google's four states the connection is in -- `oauth`,
    `session`, `linked` or `none` -- and they ask it in one place, so a
    panel that says CONNECTED cannot stand next to an answer that says
    "not connected".
121. **Only the student takes a connection apart.** `store.disconnect` is
    called from exactly one place: the DELETE route the Disconnect button
    calls. The reading, the refresher and the renewal never remove a
    connector, and a failed reading never takes the connection away.
122. **A carried pose is drawn, not transformed.** She does not stand on
    her feet while she is being carried: the legs that reach the floor
    are put away and legs that dangle are shown instead. A paw over the
    face has an outline of its own, or it is a patch of the same colour
    lying on her eye; and each finger of the hand has a dark edge under
    it, or the four of them run together into one striped blob.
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
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


def main() -> int:
    ok = True
    ok &= patch(ROOT / "README.md", README_EDITS, "The connection stays until you take it apart")
    ok &= patch(ROOT / "AGENTS.md", AGENTS_EDITS, "122. **A carried pose is drawn")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
