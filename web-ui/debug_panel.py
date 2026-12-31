"""Debug: click the account button and catch any React error."""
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
        email = f"dbg-{int(time.time())}@pu.edu.bd"
        await page.click("section.gate .correction-row .mini-btn:not(.primary)")
        await page.wait_for_timeout(300)
        await page.fill("#gateName", "Dbg")
        await page.fill("#gateEmail", email)
        await page.fill("#gatePassword", "hunter2hunter2")
        await page.click("#gateSignIn")
        await page.wait_for_timeout(2000)
        await page.click("#accountBtn")
        await page.wait_for_timeout(1200)
        drawer = await page.query_selector(".drawer")
        print("drawer present:", drawer is not None)
        if drawer:
            cls = await drawer.get_attribute("class")
            print("drawer class:", cls)
            body_text = (await page.text_content(".drawer-body") or "")[:200]
            print("drawer body:", body_text)
        print("page errors:", errors[:8])
        await browser.close()

asyncio.run(main())
