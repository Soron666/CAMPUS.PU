"""React Markdown source tests.

Validates the TypeScript Markdown renderer directly, not the minified bundle.
Run with: python -m pytest tests/test_react_markdown.py -v
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKDOWN_TS = ROOT / "web-ui" / "src" / "utils" / "markdown.ts"


def _run_node(script: str) -> str:
    """Execute a Node snippet that imports the compiled TS via tsx/ts-node."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".mjs", delete=False) as f:
        f.write(script)
        path = f.name
    try:
        for cmd in (["npx", "tsx", path], ["npx", "ts-node", "--esm", path]):
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30, cwd=ROOT)
            if res.returncode == 0:
                return res.stdout.strip()
        # If both fail, return stderr for debugging
        return "ERROR: " + res.stderr.strip()
    finally:
        Path(path).unlink(missing_ok=True)


def _markdown_module():
    return """
import { renderAnswer, renderMarkdown, escapeHtml, decorateCitations } from './web-ui/src/utils/markdown.ts';
globalThis.__MARKDOWN__ = { renderAnswer, renderMarkdown, escapeHtml, decorateCitations };
"""


class ReactMarkdownTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (shutil.which("npx") and (ROOT / "web-ui" / "package.json").exists()):
            raise unittest.SkipTest("Node toolchain not available")

    def test_escape_html(self):
        out = _run_node(_markdown_module() + """
const { escapeHtml } = globalThis.__MARKDOWN__;
console.log(JSON.stringify(escapeHtml('<script>alert(1)</script>'));
""")
        self.assertEqual(out, '"&lt;script&gt;alert(1)&lt;/script&gt;"')

    def test_pipe_table_renders(self):
        md = "| Item | Fee |\n|---|---:|\n| Per credit | 500 |"
        out = _run_node(_markdown_module() + f"""
const { renderMarkdown } = globalThis.__MARKDOWN__;
console.log(JSON.stringify(renderMarkdown({json.dumps(md)})));
""")
        print("TABLE OUT:", out[:200])
        self.assertIn("<table", out)
        self.assertIn("<th", out)
        self.assertIn("Per credit", out)
        self.assertIn("500", out)
        self.assertIn('style="text-align:right"', out)

    def test_sentence_with_pipe_stays_sentence(self):
        md = "The fee is 500 | 600 BDT in total."
        out = _run_node(_markdown_module() + f"""
const { renderMarkdown } = globalThis.__MARKDOWN__;
console.log(JSON.stringify(renderMarkdown({json.dumps(md)})));
""")
        self.assertNotIn("<table", out)
        self.assertIn("<p>", out)
        self.assertIn("500 | 600", out)

    def test_model_html_is_escaped(self):
        md = "**<script>alert(1)</script>**"
        out = _run_node(_markdown_module() + f"""
const { renderAnswer } = globalThis.__MARKDOWN__;
console.log(JSON.stringify(renderAnswer({json.dumps(md)})));
""")
        self.assertNotIn("<script>", out)
        self.assertIn("&lt;script&gt;", out)
        self.assertIn("<strong>", out)

    def test_s_citation_decorated(self):
        md = "Answer [S1] more."
        out = _run_node(_markdown_module() + f"""
const { renderAnswer } = globalThis.__MARKDOWN__;
console.log(JSON.stringify(renderAnswer({json.dumps(md)})));
""")
        self.assertIn('<button class="cite" data-label="S1">[S1]</button>', out)

    def test_p_citation_decorated(self):
        md = "Answer [P1] more."
        out = _run_node(_markdown_module() + f"""
const { renderAnswer } = globalThis.__MARKDOWN__;
console.log(JSON.stringify(renderAnswer({json.dumps(md)})));
""")
        self.assertIn('<button class="cite" data-label="P1">[P1]</button>', out)

    def test_relative_link_same_tab(self):
        md = "See [the page](/about)"
        out = _run_node(_markdown_module() + f"""
const { renderAnswer } = globalThis.__MARKDOWN__;
console.log(JSON.stringify(renderAnswer({json.dumps(md)})));
""")
        self.assertIn('href="/about"', out)
        self.assertNotIn('target="_blank"', out)

    def test_external_link_new_tab(self):
        md = "See [Google](https://google.com)"
        out = _run_node(_markdown_module() + f"""
const { renderAnswer } = globalThis.__MARKDOWN__;
console.log(JSON.stringify(renderAnswer({json.dumps(md)})));
""")
        self.assertIn('href="https://google.com"', out)
        self.assertIn('target="_blank"', out)
        self.assertIn('rel="noopener noreferrer"', out)

    def test_code_block_escapes_and_not_decorated(self):
        md = "```\nconst x = '<tag>';\n```"
        out = _run_node(_markdown_module() + f"""
const { renderAnswer } = globalThis.__MARKDOWN__;
console.log(JSON.stringify(renderAnswer({json.dumps(md)})));
""")
        self.assertIn("<pre><code>", out)
        self.assertIn("&lt;tag&gt;", out)
        self.assertNotIn('class="cite"', out)


if __name__ == "__main__":
    unittest.main()
