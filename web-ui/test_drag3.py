"""Comprehensive drag test matching old HTML exactly."""
import asyncio, time
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:18136"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)[:500]))
        await page.goto(BASE, wait_until="networkidle")
        await page.wait_for_timeout(3000)

        pupa = await page.query_selector(".pupa")
        assert pupa, "PUPA not found"

        box = await pupa.bounding_box()
        cx = box["x"] + box["width"] / 2
        cy = box["y"] + box["height"] / 2

        pos1 = await page.evaluate("() => { const c = document.querySelector('.pupa'); return { left: c.style.left, top: c.style.top, cls: c.className, bubble: document.querySelector('#pupaBubble')?.className, bubbleText: document.querySelector('#pupaBubbleText')?.textContent, tilt: getComputedStyle(c).getPropertyValue('--held-tilt') }; }")
        print("Initial:", pos1)

        # Drag UP off the floor
        await page.mouse.move(cx, cy)
        await page.mouse.down()
        await page.mouse.move(cx, cy - 200, steps=15)
        await page.wait_for_timeout(400)

        pos_drag = await page.evaluate("() => { const c = document.querySelector('.pupa'); return { left: c.style.left, top: c.style.top, cls: c.className, bubble: document.querySelector('#pupaBubble')?.className, bubbleText: document.querySelector('#pupaBubbleText')?.textContent, tilt: getComputedStyle(c).getPropertyValue('--held-tilt') }; }")
        print("During drag:", pos_drag)

        await page.mouse.up()
        await page.wait_for_timeout(300)

        pos_release = await page.evaluate("() => { const c = document.querySelector('.pupa'); return { left: c.style.left, top: c.style.top, cls: c.className, bubble: document.querySelector('#pupaBubble')?.className, bubbleText: document.querySelector('#pupaBubbleText')?.textContent }; }")
        print("After release:", pos_release)

        await page.wait_for_timeout(2500)
        pos_final = await page.evaluate("() => { const c = document.querySelector('.pupa'); return { left: c.style.left, top: c.style.top, cls: c.className, bubble: document.querySelector('#pupaBubble')?.className, bubbleText: document.querySelector('#pupaBubbleText')?.textContent }; }")
        print("After 2.5s:", pos_final)
        print("Errors:", errors[:5] if errors else "none")
        await browser.close()

asyncio.run(main())
