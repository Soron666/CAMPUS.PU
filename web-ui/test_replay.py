"""Test chat replay: ask a question, close chat, reopen from history, verify the answer replays."""
import asyncio, time
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:18136"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)[:400]))
        await page.goto(BASE, wait_until="networkidle")
        await page.wait_for_timeout(1500)

        email = f"replay-{int(time.time())}@pu.edu.bd"
        await page.click("section.gate .correction-row .mini-btn:not(.primary)")
        await page.wait_for_timeout(300)
        await page.fill("#gateName", "Replay")
        await page.fill("#gateEmail", email)
        await page.fill("#gatePassword", "hunter2hunter2")
        await page.click("#gateSignIn")
        await page.wait_for_timeout(2000)

        # Ask a question
        await page.fill(".composer textarea, .composer input[type=text]", "What is the tuition fee for CSE?")
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(15000)
        try:
            await page.click(".drawer-head .icon-btn", timeout=3000)
        except Exception:
            pass

        # Find the history row
        await page.click(".menu-btn")
        await page.wait_for_timeout(500)
        rows = await page.query_selector_all(".history-row")
        print("history rows:", len(rows))
        if rows:
            # Click the row to replay
            await rows[0].click()
            await page.wait_for_timeout(2000)
            # Check messages replayed
            bot_tags = await page.query_selector_all(".msg-bot .bot-tag")
            print("bot tags after replay:", [await b.text_content() for b in bot_tags])
            # Check the answer text is present
            answers = await page.query_selector_all(".msg-bot .answer")
            print("answer count:", len(answers))
            for a in answers:
                t = await a.text_content()
                print("  answer snippet:", (t or "")[:80])
        print("errors:", errors[:5] if errors else "none")
        await browser.close()

asyncio.run(main())
