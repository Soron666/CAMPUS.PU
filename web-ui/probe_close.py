"""Probe: open account panel, close it, check scrim state."""
import asyncio, time
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:18136"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)[:300]))
        await page.goto(BASE, wait_until="networkidle")
        await page.wait_for_timeout(1500)
        email = f"probe-{int(time.time())}@pu.edu.bd"
        await page.click("section.gate .correction-row .mini-btn:not(.primary)")
        await page.wait_for_timeout(300)
        await page.fill("#gateName", "Probe")
        await page.fill("#gateEmail", email)
        await page.fill("#gatePassword", "hunter2hunter2")
        await page.click("#gateSignIn")
        await page.wait_for_timeout(2000)
        await page.click("#accountBtn")
        await page.wait_for_timeout(800)
        print("drawer before:", await page.query_selector(".drawer") is not None)
        await page.click(".drawer-head .icon-btn")
        await page.wait_for_timeout(600)
        print("drawer after:", await page.query_selector(".drawer") is not None)
        print("scrim after:", await page.query_selector(".scrim.on") is not None)
        await page.click(".menu-btn", timeout=5000)
        print("menu click ok")
        await page.wait_for_timeout(400)
        rows = await page.query_selector_all(".history-row")
        print("history rows:", len(rows))
        print("errors:", errors[:3])
        await browser.close()

asyncio.run(main())
