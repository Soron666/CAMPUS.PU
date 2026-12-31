"""Test PUPA drag: drag off floor, verify shake and walk home."""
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

        # Record initial position
        pos1 = await page.evaluate("() => { const c = document.querySelector('.pupa'); return { left: c.style.left, top: c.style.top, cls: c.className }; }")
        print("Initial:", pos1)

        # Drag her UP by 200px (off the floor lane)
        await page.mouse.move(cx, cy)
        await page.mouse.down()
        await page.mouse.move(cx, cy - 200, steps=10)
        await page.wait_for_timeout(300)
        
        # Check she moved and is in 'held' state
        pos_drag = await page.evaluate("() => { const c = document.querySelector('.pupa'); return { left: c.style.left, top: c.style.top, cls: c.className }; }")
        print("During drag:", pos_drag)

        await page.mouse.up()
        await page.wait_for_timeout(500)
        
        pos_after = await page.evaluate("() => { const c = document.querySelector('.pupa'); return { left: c.style.left, top: c.style.top, cls: c.className }; }")
        print("Immediately after release:", pos_after)

        # Wait for shake + walk home
        await page.wait_for_timeout(3000)
        pos_final = await page.evaluate("() => { const c = document.querySelector('.pupa'); return { left: c.style.left, top: c.style.top, cls: c.className }; }")
        print("Final (after 3s):", pos_final)
        print("Errors:", errors[:5] if errors else "none")
        await browser.close()

asyncio.run(main())
