"""End-to-end check of the chat surface, in a real browser.

The in-app browser is for looking at the page; this is for proving the
page works.  It drives the real interface with Playwright and checks the
three things a student would notice:

    1. the composer is empty after a question is sent;
    2. the answer arrives as readable text with a citation, not as a run
       of numbers;
    3. the "Teach it" panel opens, saves material, and the material
       becomes a document the assistant can cite.

It also prints every console error and page error, because a front end
that silently throws is a front end that does nothing at all -- and
"does nothing" is invisible in a screenshot.

Usage:
    python diagnostics/ui_check.py [base-url]
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# The Windows console is cp1252, and an answer can easily contain a
# character it cannot encode -- the credit-distribution table uses a
# triangle.  Printing it would crash the check on the very answer it was
# trying to show, so the output is reconfigured rather than the text
# mangled.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playwright.sync_api import sync_playwright  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8099"

FAILURES: list[str] = []
NOTES: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    mark = "PASS" if condition else "FAIL"
    print(f"  [{mark}] {label}" + (f"  -- {detail}" if detail else ""))
    if not condition:
        FAILURES.append(label)


def wait_for_turn(page, timeout: int = 240_000) -> None:
    """Wait until the last bot turn has finished.

    The turn is finished when its tag says "answered" or "not in the
    corpus".  Waiting for the answer text to be long enough is not the
    same thing: the text arrives in pieces, and the citations and the
    sources arrive after the last piece.
    """

    page.wait_for_function(
        "() => { const tags = document.querySelectorAll('.msg.msg-bot .bot-tag');"
        " const t = tags[tags.length - 1];"
        " return t && /answered|not in the corpus/.test(t.innerText); }",
        timeout=timeout,
    )


def purge_account(email: str) -> int:
    """Remove an account and everything belonging to it.

    The check signs up for real, because a fake sign-up would not
    prove anything.  A real account left behind in the shipped project
    would be worse than no check at all, so it is removed again -- the
    user, the sessions, the connectors and the records.
    """

    import sqlite3

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from campus_pu.config import Settings

    database = Settings.from_env().accounts_db
    if not Path(database).exists():
        return 0
    connection = sqlite3.connect(str(database))
    try:
        rows = connection.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ).fetchall()
        for (user_id,) in rows:
            for table in ("connectors", "sessions", "records"):
                connection.execute(
                    f"DELETE FROM {table} WHERE user_id = ?", (user_id,)
                )
            connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
        connection.commit()
    finally:
        connection.close()
    return len(rows)


def purge_taught_material() -> int:
    """Remove any material a previous run of this check left behind.

    The check teaches the assistant a fact so that it can prove the
    teach-then-ask loop works.  That material is real material, and it
    is not evidence: left in the corpus it changes the retrieval surface
    and quietly invalidates the next evaluation.

    A run that crashes before its own cleanup -- and two of them did,
    when the browser check found a bug -- leaves the document behind.
    So the leftovers are cleared at the *start* as well as the end.

    The leftovers are found by *title*, in the sidecar that records
    where the material came from, rather than by file name.  A file
    name is not reliable: a run that failed before the title was filled
    in leaves a file called ``note.md``, and a pattern built on that
    name would either miss the leftover or -- worse -- delete material
    the student actually taught the assistant.
    """

    manual = Path(__file__).resolve().parents[1] / "corpus" / "manual"
    if not manual.exists():
        return 0

    titles = {
        "CSE322 presentation schedule",
        "UI check uploaded notice",
        # What a run that failed before the title was typed leaves behind.
        "Supplied note",
    }

    removed = 0
    for path in sorted(manual.rglob("*")):
        if not path.is_file() or path.name.endswith(".meta.json"):
            continue
        sidecar = path.with_name(path.name + ".meta.json")
        title = ""
        if sidecar.exists():
            try:
                title = str(json.loads(sidecar.read_text(encoding="utf-8")).get("title", ""))
            except (OSError, ValueError):
                title = ""
        if title not in titles:
            continue
        path.unlink()
        if sidecar.exists():
            sidecar.unlink()
        removed += 1
    return removed


def main() -> int:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 800})

        console_errors: list[str] = []
        page_errors: list[str] = []
        page.on(
            "console",
            lambda message: console_errors.append(f"{message.type}: {message.text}")
            if message.type == "error"
            else None,
        )
        page.on("pageerror", lambda error: page_errors.append(str(error)))

        print(f"loading {BASE}")
        leftovers = purge_taught_material()
        if leftovers:
            print(f"  (cleared {leftovers} file(s) left by an earlier run)")
        page.goto(BASE, wait_until="networkidle")
        page.wait_for_timeout(800)

        print("\n-- the page loads --")
        check("the title is the product", "CAMPUS.PU" in page.title(), page.title())
        check(
            "the corpus count is on screen",
            "documents" in page.inner_text("#corpusStat"),
            page.inner_text("#corpusStat"),
        )
        check(
            "the composer starts empty",
            page.input_value("#input") == "",
            repr(page.input_value("#input")),
        )

        # ------------------------------------------------------------------
        print("\n-- asking a question --")
        question = "What is the tuition fee for the BSc in CSE programme?"
        page.fill("#input", question)
        page.wait_for_timeout(200)
        check(
            "typing enables the send button",
            page.is_enabled("#send"),
            "disabled" if not page.is_enabled("#send") else "enabled",
        )
        page.press("#input", "Enter")

        # The answer takes a while: the model is a 1B model on a CPU.
        wait_for_turn(page)
        time.sleep(1.0)

        composer_value = page.input_value("#input")
        check(
            "the composer is empty after sending",
            composer_value.strip() == "",
            repr(composer_value),
        )

        answer = page.inner_text(".msg.msg-bot .answer")
        print("\n  answer as the student sees it:")
        print("  " + answer[:900].replace("\n", "\n  "))
        print()

        check("the question is on screen", question in page.inner_text("#thread"))

        # The corpus holds the labelled figure -- "Per Credit Fee (BDT):
        # 4,700/-; Total Fee (BDT): 7,47,800/-" -- and that is the
        # deterministic half of this check.  The *total* is deliberately
        # not asserted: the university's own two pages disagree about it
        # (7,47,800 on the department page, 7,29,800 on the programmes
        # page -- see diagnostics/audit_conflicts.py), so an answer that
        # quotes either is honest.  The per-credit figure is the same on
        # every page, and the label is the thing that was broken before.
        #
        # The model half is not deterministic: a 1B model on a CPU copies
        # the digits correctly perhaps half the time, and when it does
        # not, it mangles them.  So it is asked again, up to three
        # times, and the number of attempts is printed rather than
        # hidden.
        def labelled_fee(text: str) -> bool:
            has_figure = "4,700" in text or "4700" in text
            has_label = (
                "Per Credit" in text
                or "Total Fee" in text
                or "Credit Hours" in text
                or text.count("|") >= 2
            )
            return has_figure and has_label

        attempts = 1
        while attempts < 3 and not labelled_fee(answer):
            print(f"  (the model did not copy the labelled figure; asking again, "
                  f"attempt {attempts + 1} of 3)")
            page.fill("#input", question)
            page.press("#input", "Enter")
            wait_for_turn(page)
            time.sleep(1.0)
            answer = page.inner_text(".msg.msg-bot .answer")
            attempts += 1
        if attempts > 1:
            print(f"  (it took {attempts} attempts -- the model is stochastic)")

        check(
            "the answer names the fee with its label",
            labelled_fee(answer),
            ""
            if labelled_fee(answer)
            else f"no labelled per-credit figure in the answer after {attempts} attempts",
        )
        check(
            "the answer carries a citation",
            page.locator(".cite").count() >= 1,
            f"{page.locator('.cite').count()} citation chips",
        )
        check(
            "the sources can be opened",
            page.locator(".sources-head").count() >= 1,
            "no sources panel",
        )
        # The deterministic half of the answer-format property: the
        # passage the answer was built from has to carry the labels, or
        # no answer could quote them.
        source_text = page.inner_text(".sources-list")
        check(
            "the source passage carries the labelled figures",
            "Per Credit" in source_text or "Total Fee" in source_text,
            source_text[:200].replace("\n", " "),
        )

        # ------------------------------------------------------------------
        print("\n-- teaching it something --")
        page.click("#teachItBtn")
        page.wait_for_timeout(400)
        check(
            "the Teach it panel opens",
            "Teach it something" in page.inner_text("#drawerBody"),
            page.inner_text("#drawerBody")[:120].replace("\n", " "),
        )
        check(
            "the panel explains the three ways to teach it",
            "That's wrong" in page.inner_text("#drawerBody")
            and "campus-pu add" in page.inner_text("#drawerBody"),
        )

        # ------------------------------------------------------------------
        print("\n-- uploading a file --")
        check(
            "the panel takes a file and says which formats",
            page.locator("#teachPanelDrop").count() == 1
            and "PDF" in page.inner_text("#teachPanelDrop")
            and "Excel" in page.inner_text("#teachPanelDrop"),
            page.inner_text("#teachPanelDrop")[:140].replace("\n", " "),
        )

        upload_path = Path(tempfile.gettempdir()) / "campus-pu-ui-check-notice.txt"
        upload_path.write_text(
            "The CSE322 viva is on 22 April 2026 at ten in the morning in Room 402.",
            encoding="utf-8",
        )
        page.set_input_files("#teachPanelFile", str(upload_path))
        page.wait_for_timeout(400)
        check(
            "the chosen file is named before it is sent",
            "campus-pu-ui-check-notice.txt" in page.inner_text("#teachPanelPicked"),
            page.inner_text("#teachPanelPicked")[:120].replace("\n", " "),
        )
        page.fill("#teachPanelTitle", "UI check uploaded notice")
        page.click("#teachPanelUpload")
        # The wait is on the *button*, not on the panel text.  The panel
        # text is not a reliable signal: the introductory note says the
        # assistant "can read and cite", and a wait for /read/ matches
        # that long before the upload has finished.  A wait that returns
        # early is worse than no wait, because the checks after it then
        # measure the wrong moment.
        page.wait_for_function(
            "() => { const b = document.querySelector('#teachPanelUpload');"
            " return b && b.textContent.trim() === 'Uploaded'; }",
            timeout=90_000,
        )
        upload_text = page.inner_text("#drawerBody")
        check(
            "the file is uploaded and the panel says so",
            "saved" in upload_text.lower() or "rebuilt" in upload_text.lower(),
            upload_text[:200].replace("\n", " "),
        )

        teaching = (
            "The CSE322 presentation is scheduled for 9 March 2026 in "
            "Room 402, and the submission deadline is 12 March 2026."
        )
        page.fill("#teachPanelText", teaching)
        page.fill("#teachPanelTitle", "CSE322 presentation schedule")
        page.click("#teachPanelSave")
        # The same care: the button says "Saved" and nothing else does.
        page.wait_for_function(
            "() => { const b = document.querySelector('#teachPanelSave');"
            " return b && b.textContent.trim() === 'Saved'; }",
            timeout=30_000,
        )
        panel_text = page.inner_text("#drawerBody")
        check(
            "the material is saved and the panel says so",
            "saved" in panel_text.lower(),
            panel_text[:160].replace("\n", " "),
        )

        # The index is rebuilt in the background.  Wait for it: "teach it,
        # then ask it" only works if the rebuild keeps up with the
        # student.
        print("  waiting for the index to be rebuilt...")
        started = time.time()
        reindex: dict = {}
        while time.time() - started < 300:
            status = page.evaluate("async () => (await fetch('/knowledge')).json()")
            reindex = status.get("reindex") or {}
            if not reindex.get("running") and reindex.get("finished_at"):
                break
            time.sleep(1.0)
        check(
            "the index is rebuilt",
            bool(reindex.get("finished_at")),
            f"rebuild took {time.time() - started:.0f}s, error={reindex.get('error')!r}",
        )

        page.click("#drawerClose")
        page.wait_for_timeout(400)
        page.click("#teachBtn")
        page.wait_for_timeout(900)
        check(
            "the taught material is listed with its provenance",
            "CSE322 presentation schedule" in page.inner_text("#drawerBody"),
            page.inner_text("#drawerBody")[:160].replace("\n", " "),
        )
        page.click("#drawerClose")
        page.wait_for_timeout(300)

        print("\n-- the taught material becomes citable --")
        page.fill("#input", "When is the CSE322 presentation?")
        page.press("#input", "Enter")
        page.wait_for_function(
            "() => { const b = document.querySelectorAll('.msg.msg-bot .answer');"
            " const last = b[b.length - 1];"
            " return last && last.innerText.trim().length > 20; }",
            timeout=180_000,
        )
        wait_for_turn(page)
        time.sleep(1.0)
        bodies = page.locator(".msg.msg-bot .answer")
        last = bodies.nth(bodies.count() - 1)
        answer2 = last.inner_text()
        print("\n  answer as the student sees it:")
        print("  " + answer2[:700].replace("\n", "\n  "))
        print()
        check(
            "the taught fact comes back",
            "CSE322" in answer2 or "9 March" in answer2 or "12 March" in answer2,
            "the taught material was not used",
        )

        # ------------------------------------------------------------------
        print("\n-- the account --")
        page.click("#accountBtn")
        page.wait_for_timeout(600)
        panel = page.inner_text("#drawerBody")
        check(
            "the account panel opens with a sign-in form",
            "Sign in to CAMPUS.PU" in page.inner_text("#drawerTitle"),
            page.inner_text("#drawerTitle"),
        )
        check(
            "the panel offers a sign-up as well",
            "Create an account" in panel and "SIMS username" in panel,
            panel[:160].replace("\n", " "),
        )
        check(
            "it says why an account is needed",
            "your attendance" in panel.lower() or "your own record" in panel.lower(),
            panel[:160].replace("\n", " "),
        )

        # Sign up for real, through the form the student would use.
        email = "ui-check@pu.edu.bd"
        purged = purge_account(email)
        if purged:
            print(f"  (removed {purged} account(s) from an earlier run)")
        page.fill("#signUpName", "UI Check")
        page.fill("#signUpEmail", email)
        page.fill("#signUpPassword", "hunter2hunter2")
        page.click("#drawerBody button:has-text('Create account')")
        page.wait_for_function(
            "() => /UI Check/.test(document.querySelector('#drawerBody').innerText)",
            timeout=30_000,
        )
        panel = page.inner_text("#drawerBody")
        check("the account is created", "UI Check" in panel, panel[:160].replace("\n", " "))
        check(
            "the four connectors are offered",
            all(word in panel for word in ("SIMS", "Google", "Zoom", "WhatsApp")),
            panel[:200].replace("\n", " "),
        )
        check(
            "the record panel is there",
            "your record" in panel.lower(),
            panel[:200].replace("\n", " "),
        )
        check(
            "the quick links are there",
            "Meet" in panel and "Classroom" in panel,
            panel[:200].replace("\n", " "),
        )
        page.wait_for_timeout(800)
        check(
            "the top bar shows who is signed in",
            "UI Check" in page.inner_text("#accountBtn"),
            page.inner_text("#accountBtn"),
        )

        # The welcome screen -- and with it the "your own record" strip
        # -- is gone once the first question has been asked, so the page
        # is reloaded to see the strip the way a student returning to
        # the site would.
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1200)
        check(
            "the personal strip appears",
            page.is_visible("#personalStrip"),
            "hidden",
        )
        check(
            "the personal chips are offered",
            page.locator(".personal-chip").count() >= 3,
            f"{page.locator('.personal-chip').count()} chips",
        )
        check(
            "it says no record is connected",
            "No record is connected" in page.inner_text("#personalStrip"),
            page.inner_text("#personalStrip")[:160].replace("\n", " "),
        )
        # The reload closed the drawer, so there is nothing to close.

        # A university question still works with an account open.
        page.fill("#input", "What is the credit distribution of the BSc in CSE programme?")
        page.press("#input", "Enter")
        wait_for_turn(page)
        time.sleep(1.0)
        bodies = page.locator(".msg.msg-bot .answer")
        last = bodies.nth(bodies.count() - 1)
        check(
            "a university question still answers while signed in",
            len(last.inner_text().strip()) > 30,
            last.inner_text()[:120],
        )

        # Sign out.
        page.click("#accountBtn")
        page.wait_for_timeout(600)
        page.click("#drawerBody button:has-text('Sign out')")
        page.wait_for_function(
            "() => /Sign in/.test(document.querySelector('#accountBtn').innerText)",
            timeout=30_000,
        )
        check(
            "signing out returns the button to Sign in",
            "Sign in" in page.inner_text("#accountBtn"),
            page.inner_text("#accountBtn"),
        )

        # ------------------------------------------------------------------
        # Megha: the second assistant, and the scope that goes with her.
        print("\n-- the other assistant --")
        switcher = page.locator("#personaSwitch")
        check(
            "the switcher offers both assistants",
            switcher.count() > 0
            and "Megha" in switcher.inner_text()
            and "CAMPUS.PU" in switcher.inner_text(),
            switcher.inner_text().replace("\n", " ") if switcher.count() else "no switcher",
        )

        page.click("#personaSwitch button:has-text('Megha')")
        page.wait_for_timeout(700)
        check(
            "the title is the assistant's name",
            "Megha" in page.inner_text("#appTitle"),
            page.inner_text("#appTitle"),
        )
        check(
            "the teaching doors are not offered to her",
            not page.is_visible("#teachItBtn") and not page.is_visible("#teachBtn"),
            "teach buttons are visible",
        )
        check(
            "her scope is on screen before she is asked anything",
            "university questions only" in page.inner_text("#welcomeScope").lower(),
            page.inner_text("#welcomeScope")[:140].replace("\n", " "),
        )

        # A question about the student.  She must refuse it, and no
        # source may be shown, because nothing was looked up.
        page.fill("#input", "How much have I missed?")
        page.press("#input", "Enter")
        wait_for_turn(page)
        time.sleep(1.0)
        bodies = page.locator(".msg.msg-bot .answer")
        last = bodies.nth(bodies.count() - 1)
        her_answer = last.inner_text()
        check(
            "she refuses a question about the student",
            "university questions only" in her_answer.lower(),
            her_answer[:160].replace("\n", " "),
        )
        check(
            "she shows no source for it",
            page.locator(".msg.msg-bot .sources").count() == 0
            or "no sources" in page.inner_text("#thread").lower()
            or page.locator(".msg.msg-bot .cite").count() == 0,
            "sources were shown",
        )

        # And she still answers what she is for.
        page.fill("#input", "How many credit hours does the BSc in CSE programme require?")
        page.press("#input", "Enter")
        wait_for_turn(page)
        time.sleep(1.0)
        bodies = page.locator(".msg.msg-bot .answer")
        last = bodies.nth(bodies.count() - 1)
        check(
            "she answers a university question",
            len(last.inner_text().strip()) > 30,
            last.inner_text()[:140].replace("\n", " "),
        )

        # Back to the default assistant, so the rest of the check and the
        # next person to open the page find the plain one.
        page.click("#personaSwitch button:has-text('CAMPUS.PU')")
        page.wait_for_timeout(600)
        check(
            "the default assistant comes back",
            "CAMPUS.PU" in page.inner_text("#appTitle"),
            page.inner_text("#appTitle"),
        )
        check(
            "the teaching doors come back with her",
            page.is_visible("#teachItBtn"),
            "the teach button is hidden",
        )

        # ------------------------------------------------------------------
        print("\n-- the console --")
        check("no page errors", not page_errors, "; ".join(page_errors[:3]))
        check("no console errors", not console_errors, "; ".join(console_errors[:3]))

        # ------------------------------------------------------------------
        # Leave the corpus as it was found.  The material this check
        # taught it is real material; it is not evidence, and it must not
        # be left in the corpus of the shipped project.
        print("\n-- cleaning up --")
        status = page.evaluate("async () => (await fetch('/knowledge')).json()")
        removed = 0
        for item in status.get("items", []):
            if item.get("title") not in (
                "CSE322 presentation schedule",
                "UI check uploaded notice",
            ):
                continue
            path = Path(item.get("path") or "")
            if not path.exists():
                continue
            path.unlink()
            sidecar = path.with_name(path.name + ".meta.json")
            if sidecar.exists():
                sidecar.unlink()
            removed += 1
        check("the test material was removed", removed >= 2, f"removed {removed} file(s)")

        # Removing the file is not enough: the index still holds the
        # chunk it produced, and an index with a leftover test chunk in
        # it changes the retrieval surface and quietly invalidates the
        # next evaluation.  So the index is rebuilt.
        if removed:
            print("  rebuilding the index so the corpus is left as it was found...")
            rebuilt = subprocess.run(
                [sys.executable, "-m", "campus_pu", "ingest"],
                cwd=str(Path(__file__).resolve().parents[1]),
                capture_output=True,
                # The child's output is UTF-8 and this console is
                # cp1252.  ``text=True`` would decode it with the
                # console's codec, the reader thread would die on the
                # first byte it cannot decode, and the captured output
                # would come back as None.
                encoding="utf-8",
                errors="replace",
                timeout=900,
            )
            check(
                "the index was rebuilt without the test material",
                rebuilt.returncode == 0,
                ((rebuilt.stderr or "") + (rebuilt.stdout or ""))[-200:],
            )

        # The account the check created is not evidence either.
        removed_account = purge_account(email)
        check(
            "the test account was removed",
            removed_account >= 1,
            f"removed {removed_account} account(s)",
        )

        browser.close()

    print()
    if FAILURES:
        print(f"FAILED: {len(FAILURES)} check(s): {FAILURES}")
        return 1
    print("All UI checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

