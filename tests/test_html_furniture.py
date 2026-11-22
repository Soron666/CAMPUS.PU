"""Site furniture must be skipped -- but only site furniture.

The HTML loader used to recognise furniture by tag name alone, so it
skipped ``<nav>`` and ``<footer>`` and nothing else.  This site marks its
tab strips and sidebars with class names on plain ``div`` elements, so the
menu ended up inside the answer:

    BSc in CSE   BSc in CSE (Weekend)   BSc in CSE (Evening)   Tuition Fee

Adding a class rule is dangerous in the other direction: a rule one token
too wide deletes real content silently, and the loss only shows up later
as a question the assistant can no longer answer.  So the rule here is an
exact list, and these tests pin both halves of it -- the navigation goes,
the content stays.
"""

from __future__ import annotations

import unittest

from campus_pu.corpus.loaders import _TextExtractor, load_document


class _FakeFile:
    """Just enough of a path for the loader to read."""

    def __init__(self, source: str) -> None:
        self._source = source

    def read_text(self, encoding: str = "utf-8") -> str:
        return self._source

    @property
    def name(self) -> str:
        return "page.html"

    @property
    def suffix(self) -> str:
        return ".html"


def _text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    return parser.text()


class TestFurnitureIsSkipped(unittest.TestCase):
    def test_a_tab_strip_is_skipped(self):
        html = (
            '<div class="prog-type-nav">'
            '<a class="prog-type-tab">BSc in CSE</a>'
            '<a class="prog-type-tab">Tuition Fee</a>'
            "</div>"
            "<h2>Programmes</h2><p>The BSc CSE programme is 140 credits.</p>"
        )

        text = _text(html)

        self.assertNotIn("BSc in CSE", text)
        self.assertNotIn("Tuition Fee", text)
        self.assertIn("140 credits", text)

    def test_a_nav_element_is_skipped(self):
        html = "<nav><a href='/'>Home</a><a href='/about'>About</a></nav><p>Real content.</p>"

        text = _text(html)

        self.assertNotIn("Home", text)
        self.assertNotIn("About", text)
        self.assertIn("Real content.", text)

    def test_a_sidebar_of_links_is_skipped(self):
        html = (
            '<div class="pb-sidebar-card">'
            '<div class="pb-sidebar-header">About University</div>'
            '<div class="pb-sidebar-body">'
            '<a class="pb-sidebar-link">History &amp; Heritage</a>'
            '<a class="pb-sidebar-link">Vision &amp; Mission</a>'
            "</div></div>"
            "<p>Vision &amp; Mission: to be a centre of excellence.</p>"
        )

        text = _text(html)

        self.assertNotIn("History & Heritage", text)
        self.assertIn("centre of excellence", text)

    def test_a_breadcrumb_trail_is_skipped(self):
        html = (
            '<div class="breadcrumb-bar"><ul class="breadcrumb">'
            '<li class="breadcrumb-item">Home</li>'
            '<li class="breadcrumb-item">Admissions</li>'
            "</ul></div><p>Admission requirements.</p>"
        )

        text = _text(html)

        self.assertNotIn("Admissions", text)
        self.assertIn("Admission requirements.", text)

    def test_a_script_block_is_skipped(self):
        html = "<script>var x = 1;</script><p>Kept.</p>"

        self.assertNotIn("var x", _text(html))

    def test_a_style_block_is_skipped(self):
        html = "<style>.a{color:red}</style><p>Kept.</p>"

        self.assertNotIn("color:red", _text(html))


class TestContentIsKept(unittest.TestCase):
    def test_a_tab_panel_holds_content_and_is_kept(self):
        # ``ap-tab-panel`` names a container of real content.  A pattern
        # rule ("anything with *tab* in it") would swallow this.
        html = (
            '<div class="ap-tabs"><button class="ap-tab">Undergraduate</button></div>'
            '<div class="ap-tab-panel"><h3>Undergraduate Programmes</h3>'
            "<p>BSc in CSE, BSS in Economics.</p></div>"
        )

        text = _text(html)

        self.assertIn("Undergraduate Programmes", text)
        self.assertIn("BSc in CSE, BSS in Economics.", text)
        self.assertNotIn("Undergraduate", text.split("BSc in CSE")[0].split("\n\n")[-1])

    def test_a_card_footer_holds_content_and_is_kept(self):
        html = '<div class="card"><div class="card-footer">Published 12 March 2026</div></div>'

        self.assertIn("Published 12 March 2026", _text(html))

    def test_a_sidebar_card_holding_facts_is_kept(self):
        # The "Quick Info" card on this site's pages holds the address,
        # the phone number and the email address.  Those are facts.
        html = (
            '<div class="pb-sidebar-card"><div class="p-4">'
            '<div>Location</div><div>House 11/A, Road 92, Gulshan-2</div>'
            '<div>Phone</div><div>+880 1766554433</div>'
            "</div></div>"
        )

        text = _text(html)

        self.assertIn("Gulshan-2", text)
        self.assertIn("1766554433", text)

    def test_a_programme_panel_is_kept(self):
        html = (
            '<div class="prog-type-panel active">'
            '<div class="prog-name">Bachelor of Science in Computer Science</div>'
            "<p>140-credit UGC approved undergraduate programme.</p>"
            "</div>"
        )

        text = _text(html)

        self.assertIn("140-credit", text)
        self.assertIn("Bachelor of Science", text)

    def test_a_table_inside_a_page_is_still_read_as_a_table(self):
        html = (
            '<div class="prog-type-nav"><a class="prog-type-tab">Tuition Fee</a></div>'
            "<table><tr><th>Program</th><th>Total Fee (BDT)</th></tr>"
            "<tr><td>BSc in CSE</td><td>747,800/-</td></tr></table>"
        )

        parser = _TextExtractor()
        from campus_pu.corpus.tables import expand_tables

        parser.feed(expand_tables(html))
        parser.close()
        text = parser.text()

        self.assertIn("Program: BSc in CSE", text)
        self.assertIn("Total Fee (BDT): 747,800/-", text)
        self.assertNotIn("Tuition Fee", text)


class TestTheStackSurvivesBadMarkup(unittest.TestCase):
    def test_an_unclosed_furniture_container_does_not_eat_the_page(self):
        # Pages are not always well formed.  If the end tag never comes,
        # the depth must still fall back to zero, or the whole document is
        # discarded and the university disappears from the index.
        html = '<div class="prog-type-nav"><a class="prog-type-tab">Tuition Fee</a><p>After the nav.</p>'

        parser = _TextExtractor()
        parser.feed(html)
        parser.close()

        self.assertEqual(parser.skip_depth, 0)

    def test_a_stray_end_tag_does_not_break_the_page(self):
        html = "<p>First.</p></div><p>Second.</p>"

        text = _text(html)

        self.assertIn("First.", text)
        self.assertIn("Second.", text)

    def test_a_heading_inside_a_skipped_container_does_not_leak(self):
        html = (
            '<div class="dept-tabs-wrap"><h3 class="dept-tab">Faculty</h3></div>'
            "<h2>Real Section</h2><p>Text under it.</p>"
        )

        text = _text(html)

        self.assertNotIn("Faculty", text)
        self.assertIn("Real Section", text)
        self.assertIn("Text under it.", text)


class TestLoadedPages(unittest.TestCase):
    def test_a_page_is_loaded_through_the_public_entry_point(self):
        source = (
            '<html><head><title>Tuition Fee</title></head><body>'
            '<div class="prog-type-nav"><a class="prog-type-tab">Tuition Fee</a></div>'
            "<h1>Tuition Fee</h1><p>Per credit fee is 4,700/- BDT.</p>"
            "</body></html>"
        )

        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fee.html"
            path.write_text(source, encoding="utf-8")
            loaded = load_document(path)

        self.assertIn("4,700/-", loaded.text)
        self.assertEqual(loaded.title, "Tuition Fee")


if __name__ == "__main__":
    unittest.main()
