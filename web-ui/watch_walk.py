"""Watch PUPA walk: sample her position and class every 500ms for 30s."""
import asyncio
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:18136"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto(BASE, wait_until="networkidle")
        await page.wait_for_timeout(3000)  # let the opening finish

        samples = []
        for i in range(60):
            data = await page.evaluate("""() => {
                const c = document.querySelector('.pupa');
                if (!c) return null;
                return { left: c.style.left, top: c.style.top, cls: c.className };
            }""")
            if data:
                samples.append(data)
            await page.wait_for_timeout(500)

        positions = [(s['left'], s['top']) for s in samples]
        distinct = set(positions)
        walked_states = [s for s in samples if 'is-walking ' in s['cls'] + ' ' or s['cls'].endswith('is-walking')]
        poses = set()
        for s in samples:
            for part in s['cls'].split():
                if part.startswith('is-') and part not in ('is-everyday', 'is-entering', 'is-facing-left', 'is-facing-right'):
                    poses.add(part)

        print("distinct positions:", len(distinct))
        print("positions seen:", sorted(distinct)[:8])
        print("walking samples:", len(walked_states))
        print("poses taken:", sorted(poses))
        ok = len(distinct) >= 2
        print("PUPA MOVES:", "YES" if ok else "NO")
        await browser.close()
        raise SystemExit(0 if ok else 1)

asyncio.run(main())
