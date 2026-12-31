"""Check queue behavior more carefully."""
import asyncio, time
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:18136"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto(BASE, wait_until="networkidle")
        await page.wait_for_timeout(1500)

        email = f"q-{int(time.time())}@pu.edu.bd"
        await page.click("section.gate .correction-row .mini-btn:not(.primary)")
        await page.wait_for_timeout(300)
        await page.fill("#gateName", "Q")
        await page.fill("#gateEmail", email)
        await page.fill("#gatePassword", "hunter2hunter2")
        await page.click("#gateSignIn")
        await page.wait_for_timeout(2000)

        # Send two questions quickly
        await page.fill(".composer textarea, .composer input[type=text]", "What is the tuition fee for CSE?")
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(200)
        await page.fill(".composer textarea, .composer input[type=text]", "Who is the chairman of the Department of Computer Science and Engineering?")
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(3000)

        # Check tags - if queued, the second should show "doing it" then stage
        tags = await page.query_selector_all(".msg-bot .bot-tag")
        print("tags right after second submit:")
        for t in tags:
            print("  tag:", await t.text_content())

        stages = await page.query_selector_all(".stage-text")
        print("stage texts:")
        for s in stages:
            print("  stage:", await s.text_content())

        await page.wait_for_timeout(20000)
        print("after waiting:")
        tags2 = await page.query_selector_all(".msg-bot .bot-tag")
        for t in tags2:
            print("  tag:", await t.text_content())
        await browser.close()

asyncio.run(main())
