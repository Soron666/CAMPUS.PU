"""Regression check: replay sources are collapsed rows, not one dense inline block."""
import asyncio, time
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:18136"
checks = []

def check(label, ok, detail=""):
    checks.append((label, bool(ok)))
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f" -- {detail}" if detail else ""))

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)[:300]))
        await page.goto(BASE, wait_until="networkidle")
        await page.wait_for_timeout(1200)

        email = f"source-replay-{int(time.time())}@pu.edu.bd"
        await page.click("section.gate .correction-row .mini-btn:not(.primary)")
        await page.wait_for_timeout(250)
        await page.fill("#gateName", "Source Replay")
        await page.fill("#gateEmail", email)
        await page.fill("#gatePassword", "hunter2hunter2")
        await page.click("#gateSignIn")
        await page.wait_for_timeout(1500)

        await page.fill(".composer textarea", "What is the tuition fee for the BSc in CSE programme?")
        await page.keyboard.press("Enter")
        await page.wait_for_selector(".msg-bot .sources", timeout=45000)
        await page.wait_for_timeout(10000)

        box = await page.query_selector(".msg-bot .sources")
        cls = await box.get_attribute("class") if box else ""
        header = await page.query_selector(".msg-bot .sources-head")
        check("answer has a Sources toggle", header is not None, cls or "no sources")
        check("replayed/source list starts collapsed", box is not None and " open" not in (cls or ""), cls or "")
        drawer = await page.query_selector(".drawer")
        check("receiving sources does not open the detail drawer", drawer is None)
        if header:
            await header.click()
            await page.wait_for_timeout(250)
        opened = await page.query_selector(".msg-bot .sources.open")
        rows = await page.query_selector_all(".msg-bot .sources.open .source-row")
        check("expanding reveals one old-style source row per source", opened is not None and len(rows) > 0, f"{len(rows)} rows")
        inline_cites = await page.query_selector_all(".msg-bot .sources .cite")
        check("source rows no longer use inline citation-chip markup", len(inline_cites) == 0, f"{len(inline_cites)} inline chips")
        if rows:
            row_text = (await rows[0].text_content() or "").strip()
            check("each row has label/title/snippet fields", await rows[0].query_selector(".src-label") is not None and await rows[0].query_selector(".src-title") is not None and await rows[0].query_selector(".src-snip") is not None, row_text[:100])
            await rows[0].click()
            await page.wait_for_timeout(400)
            drawer = await page.query_selector(".drawer.open")
            check("clicking one source opens its detail drawer", drawer is not None)
        check("page has no JavaScript errors", len(errors) == 0, "; ".join(errors[:2]))

        await browser.close()
    failed = [label for label, ok in checks if not ok]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} passed")
    if failed:
        print("Failed:", ", ".join(failed))
        raise SystemExit(1)

asyncio.run(main())
