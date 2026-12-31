"""Inspect the home/welcome screen for tabs and clickable chips."""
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
        await page.wait_for_timeout(2000)
        # Sign in
        email = f"home-{int(time.time())}@pu.edu.bd"
        await page.click("section.gate .correction-row .mini-btn:not(.primary)")
        await page.wait_for_timeout(300)
        await page.fill("#gateName", "Home")
        await page.fill("#gateEmail", email)
        await page.fill("#gatePassword", "hunter2hunter2")
        await page.click("#gateSignIn")
        await page.wait_for_timeout(1500)

        # List everything clickable on the welcome screen
        print("=== buttons on welcome ===")
        buttons = await page.query_selector_all(".welcome button, .capability-chip, .suggestion")
        print(f"count: {len(buttons)}")
        for b in buttons:
            print("  ", (await b.text_content())[:60], "|", await b.get_attribute("class"), "| id:", await b.get_attribute("id"))
        print("=== page errors ===", errors[:5])
        await browser.close()

asyncio.run(main())
