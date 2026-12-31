"""Debug: check console errors and conversation list after asking."""
import asyncio, time
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:18136"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)[:500]))
        page.on("console", lambda m: errors.append("console." + m.type + ": " + m.text[:300]) if m.type == "error" else None)
        await page.goto(BASE, wait_until="networkidle")
        await page.wait_for_timeout(1500)

        email = f"conv-db-{int(time.time())}@pu.edu.bd"
        await page.click("section.gate .correction-row .mini-btn:not(.primary)")
        await page.wait_for_timeout(300)
        await page.fill("#gateName", "Conv Debug")
        await page.fill("#gateEmail", email)
        await page.fill("#gatePassword", "hunter2hunter2")
        await page.click("#gateSignIn")
        await page.wait_for_timeout(2000)

        await page.fill(".composer textarea, .composer input[type=text]", "What is the tuition fee?")
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(15000)

        # Close drawer if open
        try:
            await page.click(".drawer-head .icon-btn", timeout=3000)
        except Exception:
            pass

        await page.click(".menu-btn")
        await page.wait_for_timeout(500)
        rows = await page.query_selector_all(".history-row")
        print("history rows:", len(rows))
        for row in rows:
            print("  row:", (await row.text_content())[:80])
        print("errors:", errors[:5])
        await browser.close()

asyncio.run(main())
