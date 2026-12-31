"""Test PUPA drag behavior matches old HTML version."""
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

        pos1 = await page.evaluate("""() => {
            const c = document.querySelector('.pupa');
            return { left: c.style.left, top: c.style.top, cls: c.className };
        }""")
        print("Initial position:", pos1)

        box = await pupa.bounding_box()
        print("Box:", box)
        cx = box["x"] + box["width"] / 2
        cy = box["y"] + box["height"] / 2

        await page.mouse.move(cx, cy)
        await page.mouse.down()
        await page.mouse.move(cx + 150, cy + 100, steps=10)
        await page.wait_for_timeout(500)
        await page.mouse.up()
        await page.wait_for_timeout(2000)

        pos2 = await page.evaluate("""() => {
            const c = document.querySelector('.pupa');
            return { left: c.style.left, top: c.style.top, cls: c.className };
        }""")
        print("Position after drag:", pos2)

        moved = pos2["left"] != pos1["left"] or pos2["top"] != pos1["top"]
        print("PUPA moved during drag:", moved)

        await page.wait_for_timeout(3000)
        pos3 = await page.evaluate("""() => {
            const c = document.querySelector('.pupa');
            return { left: c.style.left, top: c.style.top, cls: c.className };
        }""")
        print("Position after shake+walk home:", pos3)
        print("PUPA class after:", pos3.get("cls", ""))
        print("Errors:", errors[:5] if errors else "none")
        await browser.close()

asyncio.run(main())
