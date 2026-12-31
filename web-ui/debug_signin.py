"""Debug the sign-in in the browser."""
import asyncio, time
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:18136"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        page.on("console", lambda m: print("CONSOLE", m.type, m.text[:200]))
        page.on("pageerror", lambda e: print("PAGEERROR", str(e)[:300]))
        page.on("requestfailed", lambda r: print("REQFAIL", r.url, r.failure))
        await page.goto(BASE, wait_until="networkidle")
        await page.wait_for_timeout(1000)
        email = f"debug-{int(time.time())}@pu.edu.bd"
        # Use the signup mode
        await page.click("section.gate .correction-row .mini-btn:not(.primary)")
        await page.wait_for_timeout(300)
        await page.fill("#gateName", "Debug Student")
        await page.fill("#gateEmail", email)
        await page.fill("#gatePassword", "hunter2hunter2")
        async with page.expect_response(lambda r: "/signup" in r.url or "/login" in r.url, timeout=15000) as resp_info:
            await page.click("#gateSignIn")
        resp = await resp_info.value
        print("RESP", resp.status, resp.url)
        body = await resp.text()
        print("BODY", body[:300])
        await page.wait_for_timeout(1500)
        gate = await page.query_selector("section.gate")
        print("GATE still there:", gate is not None)
        err = await page.text_content(".account-message")
        print("GATE ERROR:", err)
        name = await page.text_content("#sidebarName")
        print("SIDEBAR NAME:", name)
        await browser.close()

asyncio.run(main())
