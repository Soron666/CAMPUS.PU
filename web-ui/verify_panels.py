"""Verify panels, deletes, answer tags, home click in browser."""
import asyncio, time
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

        email = f"panel-verify-{int(time.time())}@pu.edu.bd"
        await page.click("section.gate .correction-row .mini-btn:not(.primary)")
        await page.wait_for_timeout(300)
        await page.fill("#gateName", "Panel Verify")
        await page.fill("#gateEmail", email)
        await page.fill("#gatePassword", "hunter2hunter2")
        await page.click("#gateSignIn")
        await page.wait_for_timeout(2000)

        await page.click("#accountBtn")
        await page.wait_for_timeout(800)
        head = await page.query_selector(".drawer .account-head")
        check("account panel shows the avatar head", head is not None)
        quick = await page.query_selector(".drawer .quick-links")
        check("account panel shows quick links", quick is not None)
        sims = await page.query_selector(".drawer .connector:has-text('SIMS')")
        check("account panel shows the SIMS connector", sims is not None)
        google = await page.query_selector(".drawer .connector:has-text('Google Classroom')")
        check("account panel shows the Google connector", google is not None)
        wa = await page.query_selector(".drawer .connector:has-text('WhatsApp')")
        check("account panel shows the WhatsApp connector", wa is not None)
        stored = await page.query_selector(".drawer .stored")
        check("account panel shows what is stored", stored is not None)
        sims_connect = await page.query_selector(".drawer .connector:has-text('SIMS') .mini-btn.primary")
        check("SIMS connector has a working Connect button", sims_connect is not None)
        await page.click(".drawer-head .icon-btn")
        await page.wait_for_timeout(400)

        await page.fill(".composer textarea, .composer input[type=text]", "What is the tuition fee for CSE?")
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(15000)
        # Close any open drawer so it doesn't block the menu
        try:
            await page.click(".drawer-head .icon-btn", timeout=3000)
        except Exception:
            pass

        tag = await page.text_content(".msg-bot .bot-tag")
        check("the bot answer carries a tag", tag is not None and tag.strip() in ("answered", "not in the corpus"), tag or "")

        await page.click(".menu-btn")
        await page.wait_for_timeout(500)
        rows = await page.query_selector_all(".history-row")
        check("the conversation appears in history", len(rows) >= 1, f"{len(rows)} rows")
        if rows:
            del_btn = await rows[0].query_selector(".history-delete")
            check("the history row has a delete button", del_btn is not None)
            if del_btn:
                before = len(rows)
                await del_btn.click()
                await page.wait_for_timeout(1200)
                after = await page.query_selector_all(".history-row")
                check("deleting the chat removes it from the list", len(after) < before, f"{before} -> {len(after)}")
                await page.click(".menu-btn")
                await page.wait_for_timeout(500)
                rows = await page.query_selector_all(".history-row")
                check("deleted chat gone from history", len(rows) == 0, f"{len(rows)} rows")

        await page.fill(".composer textarea, .composer input[type=text]", "hello")
        await page.click("#brand")
        await page.wait_for_timeout(500)
        box = await page.input_value(".composer textarea, .composer input[type=text]")
        welcome = await page.query_selector(".welcome")
        check("the brand click starts a new chat (welcome shown)", welcome is not None)

        await browser.close()

    print()
    if failures:
        print(f"FAILED: {len(failures)} check(s): {failures}")
        raise SystemExit(1)
    print("Connectors panel, history delete, answer tags, and home click all verified.")

asyncio.run(main())
