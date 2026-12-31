"""Browser regression for streaming question queueing in the React UI."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit

try:
    from playwright.async_api import async_playwright
except ImportError:  # The browser check is optional on machines without Playwright.
    async_playwright = None

ROOT = Path(__file__).resolve().parents[1]
WEB_UI = ROOT / "web-ui"
VITE_ENTRY = WEB_UI / "node_modules" / "vite" / "bin" / "vite.js"


def _available() -> bool:
    return async_playwright is not None and shutil.which("node") is not None and VITE_ENTRY.is_file()


@unittest.skipUnless(_available(), "Node, Vite, and Playwright are required for the React browser regression")
class ReactQueueBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            cls.port = sock.getsockname()[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        node = shutil.which("node")
        assert node is not None
        cls.server = subprocess.Popen(
            [node, str(VITE_ENTRY), "--host", "127.0.0.1", "--port", str(cls.port), "--strictPort"],
            cwd=WEB_UI,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            if cls.server.poll() is not None:
                raise RuntimeError("Vite exited before the UI test could connect")
            try:
                with urlopen(cls.base, timeout=1) as response:
                    if response.status == 200:
                        return
            except Exception:
                time.sleep(0.2)
        cls.server.terminate()
        cls.server.wait(timeout=5)
        raise RuntimeError("Vite did not become ready for the UI test")

    @classmethod
    def tearDownClass(cls) -> None:
        server = getattr(cls, "server", None)
        if server and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

    def test_streaming_send_control_queues_and_drains_in_order(self) -> None:
        async def run() -> None:
            first = "First queued regression question"
            second = "Second queued regression question"
            sent_questions: list[str] = []
            first_started = asyncio.Event()
            second_started = asyncio.Event()

            def response(text: str) -> str:
                events = [
                    ("meta", {"sources": []}),
                    ("delta", {"text": text}),
                    ("done", {"answer": {}}),
                ]
                return "".join(
                    f"event: {name}\ndata: {json.dumps(data)}\n\n"
                    for name, data in events
                )

            async def mock_api(route) -> None:
                request = route.request
                parsed_url = urlsplit(request.url)
                if parsed_url.netloc != f"127.0.0.1:{self.port}":
                    await route.abort()
                    return
                path = parsed_url.path
                method = request.method
                if path == "/me" and method == "GET":
                    await route.fulfill(json={"signed_in": True, "user": {"name": "Test Student", "email": "test@pu.edu.bd"}, "connectors": {}})
                elif path == "/health" and method == "GET":
                    await route.fulfill(json={"provider": "extractive", "model": "test", "indexed": True, "corpus": {"documents": 1, "chunks": 1}})
                elif path == "/api/pupa/capabilities" and method == "GET":
                    await route.fulfill(json={"capabilities": []})
                elif path == "/api/commands" and method == "GET":
                    await route.fulfill(json={"commands": []})
                elif path == "/chat/conversations" and method == "GET":
                    await route.fulfill(json={"conversations": []})
                elif path == "/chat" and method == "POST":
                    payload = json.loads(request.post_data or "{}")
                    question = payload.get("question", "")
                    sent_questions.append(question)
                    if len(sent_questions) == 1:
                        first_started.set()
                        # Keep the first turn open so the second draft is queued.
                        await asyncio.sleep(1.2)
                        answer = response("First answer arrived")
                    else:
                        second_started.set()
                        answer = response("Second answer arrived")
                    await route.fulfill(status=200, content_type="text/event-stream", body=answer)
                else:
                    await route.continue_()

            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=True)
                page = await browser.new_page()
                await page.route("**/*", mock_api)
                await page.goto(self.base, wait_until="domcontentloaded")
                composer = page.locator(".composer textarea")
                await composer.wait_for(state="visible")

                await composer.fill(first)
                await page.keyboard.press("Enter")
                await asyncio.wait_for(first_started.wait(), timeout=5)
                await page.get_by_role("button", name="Stop").wait_for(state="visible")

                await composer.fill(second)
                await page.get_by_role("button", name="Queue next question").click()
                status = page.locator(".composer-note [role='status']")
                await status.wait_for(state="visible")
                self.assertIn("1 question queued", await status.inner_text())
                self.assertEqual(sent_questions, [first])

                await asyncio.wait_for(second_started.wait(), timeout=8)
                await page.get_by_text("Second answer arrived").wait_for(state="visible", timeout=8000)
                self.assertEqual(sent_questions, [first, second])
                bubbles = await page.locator(".msg-user .bubble").all_text_contents()
                self.assertEqual(bubbles, [first, second])
                await browser.close()

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
