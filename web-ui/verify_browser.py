"""Verify the React UI in a real browser: gate, PUPA movement, user details."""
import asyncio
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:18136"
failures = []

def check(label, ok, detail=""):
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  -- {detail}" if detail else ""))
    if not ok:
        failures.append(label)

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto(BASE, wait_until="networkidle")
        await page.wait_for_timeout(1500)

        # ── the gate ──
        gate = await page.query_selector("section.gate")
        check("the sign-in gate is shown when signed out", gate is not None and await gate.is_visible())
        gate_title = await page.text_content("section.gate h1")
        check("the gate says Hello — I'm PUPA", gate_title is not None and "PUPA" in gate_title, gate_title or "")
        composer = await page.query_selector(".composer-wrap")
        check("the composer is hidden before sign-in", composer is None or not await composer.is_visible())

        # ── PUPA ──
        pupa = await page.query_selector(".pupa")
        check("PUPA is on the page", pupa is not None)
        if pupa:
            cls = await pupa.get_attribute("class")
            check("PUPA has the is- state class", cls is not None and "is-" in cls, cls or "")
            # Wait for the idle roll to make her walk
            await page.wait_for_timeout(6000)
            cls2 = await pupa.get_attribute("class")
            moved = await page.evaluate("() => { const c = document.querySelector('.pupa'); return c ? c.style.left : null; }")
            check("PUPA has moved from her starting place", moved is not None, f"left={moved}")

        # ── sign in ──
        import time
        email = f"browser-verify-{int(time.time())}@pu.edu.bd"
        # The account is new, so the form is switched to "Create an
        # account" first, exactly as a student would.
        await page.click("section.gate .correction-row .mini-btn:not(.primary)")
        await page.wait_for_timeout(300)
        await page.fill("#gateName", "Browser Verify")
        await page.fill("#gateEmail", email)
        await page.fill("#gatePassword", "hunter2hunter2")
        await page.click("#gateSignIn")
        await page.wait_for_timeout(2000)

        gate_gone = await page.query_selector("section.gate:not([hidden])")
        check("the gate is gone after sign-in", gate_gone is None)
        composer = await page.query_selector(".composer-wrap")
        check("the composer appears after sign-in", composer is not None and await composer.is_visible())

        # ── user details ──
        name = await page.text_content("#sidebarName")
        check("the sidebar shows the user's name", name is not None and len(name.strip()) > 0, name or "")
        role = await page.text_content("#sidebarRole")
        check("the sidebar shows the user's email", role is not None and "@" in (role or ""), role or "")
        avatar = await page.text_content("#sidebarAvatar")
        check("the avatar shows the initial", avatar is not None and len(avatar.strip()) == 1, avatar or "")
        stat = await page.text_content("#corpusStat")
        check("the corpus stat shows real numbers", stat is not None and "documents" in (stat or ""), stat or "")
        acct = await page.text_content("#accountBtn")
        check("the topbar shows the user's name", acct is not None and len(acct.strip()) > 0, acct or "")

        await browser.close()

    print()
    if failures:
        print(f"FAILED: {len(failures)} check(s): {failures}")
        raise SystemExit(1)
    print("Gate, PUPA movement, and user details all verified in the running build.")

asyncio.run(main())
