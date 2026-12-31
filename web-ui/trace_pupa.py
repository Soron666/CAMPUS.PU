"""Trace the idle timer: check if scheduleWalk is even running."""
import asyncio, json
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

        # Instrument: wrap setTimeout to count PUPA-related timers
        count = await page.evaluate("""() => {
            let before = window.__pupaTimers || 0;
            return before;
        }""")

        # Watch for 35 seconds, sampling state every second
        timeline = []
        for i in range(35):
            s = await page.evaluate("""() => {
                const c = document.querySelector('.pupa');
                return c ? { cls: c.className, left: c.style.left } : null;
            }""")
            timeline.append(s)
            await page.wait_for_timeout(1000)

        states = [s['cls'] if s else 'GONE' for s in timeline]
        print("states over 35s:")
        for i, s in enumerate(states):
            print(f"  {i}s: {s}")
        print("page errors:", errors[:5] if errors else "none")
        await browser.close()

asyncio.run(main())
