"""The files the browser loads.

A page that looks right in the source can still fail in the browser, and
the two failures that happened here were both invisible to the test
suite: a stylesheet that was served with the wrong content type, and an
SVG that was not well-formed XML.

The second one is the interesting one.  An XML comment may not contain
a double hyphen, and the logo's comment did -- so the file was served
correctly, with the right status and the right content type, and the
browser refused to draw it and showed the alt text instead.  Nothing
in the service reported a problem.
"""

from __future__ import annotations

import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "campus_pu" / "api" / "web"


class TestWebAssets(unittest.TestCase):
    def test_the_three_files_are_there(self):
        for name in ("index.html", "styles.css", "app.js", "logo.svg"):
            self.assertTrue((WEB / name).exists(), name)

    def test_the_logo_is_well_formed_xml(self):
        # A browser refuses to draw an SVG that does not parse, and it
        # refuses silently -- the page loads, the image does not.
        try:
            ET.parse(WEB / "logo.svg")
        except ET.ParseError as error:
            self.fail(f"logo.svg is not well-formed XML: {error}")

    def test_the_logo_has_no_double_hyphen_in_its_comment(self):
        # The rule that broke it, checked directly so that the error
        # says what is wrong rather than where the parser gave up.
        text = (WEB / "logo.svg").read_text(encoding="utf-8")
        for comment in re.findall(r"<!--(.*?)-->", text, flags=re.S):
            self.assertNotIn("--", comment, "an XML comment may not contain '--'")

    def test_the_logo_is_the_projects_own_mark(self):
        # It must not be a copy of the university's trademark.  The
        # check is that it is drawn as vectors with a title that names
        # this project.
        text = (WEB / "logo.svg").read_text(encoding="utf-8")
        self.assertIn("<title>CAMPUS.PU</title>", text)
        self.assertIn("<svg", text)
        self.assertNotIn("base64", text)

    def test_the_page_links_the_logo(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn("/static/logo.svg", html)

    def test_the_page_loads_the_assets_the_service_serves(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for name in ("styles.css", "app.js"):
            self.assertIn(f"/static/{name}", html)

    def test_the_account_entry_points_exist(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for element_id in (
            "accountBtn",
            "sidebarAccount",
            "personalStrip",
            "personalChips",
        ):
            self.assertIn(f'id="{element_id}"', html, element_id)

    def test_the_javascript_knows_about_personal_citations(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        # A personal citation is [P1]; the verifier has to know it, and
        # so does the interface that draws it.
        self.assertIn(r"\[(S\d+|P\d+)\]", script)
        self.assertIn("personal", script)

    def test_the_stylesheet_carries_the_university_palette(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("--accent:", css)
        self.assertIn("#14467c", css)      # the university's deep blue
        self.assertIn("--brand-orange:", css)
        self.assertIn("#dd5928", css)      # the university's warm orange


if __name__ == "__main__":
    unittest.main()
