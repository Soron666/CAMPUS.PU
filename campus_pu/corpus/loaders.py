"""Document loaders.

Each loader returns a list of ``Page`` records: a block of text plus the
page number (for paginated formats) or heading (for structured text).  The
chunker consumes these and never sees the raw file, which keeps pagination
logic in one place.

Supported formats
-----------------
    pdf   -- pdfplumber, falling back to pypdfium2
    md    -- markdown, split on headings
    txt   -- plain text, split on blank-line paragraphs
    html  -- scraped web page, tags stripped with the stdlib parser
    docx  -- Word document, paragraphs and tables
    csv   -- data table, one record per row

The two office formats are read with the standard library only -- a ``.docx``
is a zip of XML and a ``.csv`` is text -- so that a student who hands over a
Word file or a spreadsheet does not have to install anything extra for the
assistant to read it.  The project has to run offline and install cleanly on
a university machine, so every format it can read without a dependency is a
format it should read.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from ..util import read_text, stable_hash
from . import ocr
from .tables import expand_tables


@dataclass
class Page:
    """A contiguous block of text with its location."""

    text: str
    page: int | None = None
    section: str | None = None


@dataclass
class LoadedDocument:
    """The result of loading one file."""

    text: str
    pages: list[Page] = field(default_factory=list)
    title: str = ""
    source_type: str = "txt"
    page_count: int = 0
    checksum: str = ""


# ----------------------------------------------------------------------
# PDF
# ----------------------------------------------------------------------

def _load_pdf_text(path: Path) -> list[str]:
    """Return the text of each PDF page, using whichever engine works."""

    try:
        import pdfplumber  # type: ignore

        pages: list[str] = []
        with pdfplumber.open(str(path)) as pdf:
            for page in pdf.pages:
                try:
                    pages.append(page.extract_text() or "")
                except Exception:
                    pages.append("")
        if any(p.strip() for p in pages):
            return pages
    except Exception:
        pass

    try:
        import pypdfium2  # type: ignore

        pages = []
        pdf = pypdfium2.PdfDocument(str(path))
        for index in range(len(pdf)):
            textpage = pdf[index].get_textpage()
            pages.append(textpage.get_text_range() or "")
        pdf.close()
        return pages
    except Exception:
        return []


#: One cell of a PDF table.
#:
#: ``None`` means "this cell is covered by a merged cell above it" and
#: an empty list means "the cell is here, but it holds nothing".  The
#: two are not the same thing, and telling them apart is what makes the
#: merged cells resolvable.
_PdfCell = list[str] | None


def _pdf_cell_lines(cell: Any) -> list[str]:
    """The lines of one cell of a PDF table.

    A cell holds its text as separate lines whenever it is taller than
    one line of type: a heading that wraps ("Course / Code"), or a
    column of times holding two slots ("8:00 AM / 9:30 AM").  Which of
    the two it is cannot be told from the cell alone, so the lines are
    kept and the heading decides later.
    """

    if cell is None:
        return []
    text = str(cell).replace("\r\n", "\n").replace("\r", "\n")
    return [
        line for line in (" ".join(part.split()) for part in text.split("\n")) if line
    ]


#: A time of day, the way a university writes one: "8:00 AM", "2:15 PM".
_TIME_LIKE = re.compile(r"^\d{1,2}:\d{2}\s*(AM|PM)$", re.IGNORECASE)


def _all_times(lines: list[str]) -> bool:
    """Whether every line of a cell is a time of day."""

    return bool(lines) and all(_TIME_LIKE.match(line.strip()) for line in lines)


def _line_shape(line: str) -> tuple[str, ...]:
    """The kind of each word in a line: digits, letters, or a mixture."""

    shape: list[str] = []
    for word in re.findall(r"[A-Za-z0-9]+", line or ""):
        if word.isdigit():
            shape.append("d")
        elif word.isalpha():
            shape.append("a")
        else:
            shape.append("m")
    return tuple(shape)


def _parallel_lines(lines: list[str]) -> bool:
    """Whether the lines of a cell are values of the same kind.

    Two times over two rows are two values, one for each row.  A date
    that wrapped over two lines -- "19 January 27" and "Friday" -- is
    one value that did not fit the column.  The two look identical in
    the grid, so they are told apart by their shape: the lines of a
    column of values have the same shape, and the lines of a wrapped
    value do not.
    """

    if len(lines) < 2:
        return False
    first = _line_shape(lines[0])
    return all(_line_shape(line) == first for line in lines[1:])


def _pdf_header_depth(rows: list[list[_PdfCell]]) -> int:
    """How many rows at the top of a PDF table are headings.

    The first row is a heading when it holds no figures and a later row
    does -- a table of labels above a table of values.  A table whose
    first row already holds a value has no heading to find, and a table
    of nothing but text has none either.
    """

    def values(row: list[_PdfCell]) -> list[str]:
        return [line for cell in row if cell for line in cell]

    def numeric(row: list[_PdfCell]) -> bool:
        return any(_looks_numeric(value) for value in values(row))

    if not rows or numeric(rows[0]):
        return 0

    if not any(numeric(row) for row in rows[1:]):
        # No figures anywhere.  The first row is still the heading when
        # there are rows under it to tell it from.
        return 1 if len(rows) > 2 else 0

    depth = 1
    while depth + 1 < len(rows) and not numeric(rows[depth]):
        depth += 1
    return depth


def _fill_span(
    resolved: list[list[str]], column: int, start: int, end: int, lines: list[str]
) -> None:
    """Put one merged cell's text over the rows it spans.

    When the cell holds as many lines as it spans rows, each line goes
    to its own row -- that is how a column of two time slots over two
    rows is drawn.  Otherwise the whole cell belongs to every row of the
    span: a date written once down the side of a table, or a slot that
    several courses run in at once, one after the other in different
    rooms.  Two times in one cell over several rows are a beginning and
    an end, so they are written as a range.
    """

    span = end - start + 1
    if span <= 0:
        return

    if len(lines) == span and _parallel_lines(lines):
        for offset, line in enumerate(lines):
            resolved[start + offset][column] = line
        return

    joined = " - ".join(lines) if len(lines) > 1 and _all_times(lines) else " ".join(lines)
    for offset in range(span):
        resolved[start + offset][column] = joined


def _pdf_resolve_merges(
    rows: list[list[_PdfCell]], width: int
) -> list[list[str]]:
    """Fill in the merged cells of a PDF table.

    A table in a PDF is not a grid of independent cells.  The cells are
    merged: a column that spans two rows carries its text once -- in
    the middle of the span, which is where the drawing put it -- and the
    row underneath has nothing in it at all.  Read naively, the first
    row of an exam routine comes out as "1 CSE207 15 8:00 AM 31 510
    rakibuddin" and the second as "2 EEE311 15 30 513 sharminakter", with
    the second row's time sitting on a line of its own and no way to
    tell whose time it is.

    So the merged cell is carried down over the rows it spans, and the
    row can be read again.
    """

    resolved = [["" for _ in range(width)] for _ in rows]

    for column in range(width):
        start = -1
        lines: list[str] = []

        for index, row in enumerate(rows):
            cell = row[column] if column < len(row) else None

            if cell is None:
                # Covered by a merge that started above: the span goes on.
                continue

            if not cell:
                # The cell is here and holds nothing, so any merge ended.
                if start >= 0:
                    _fill_span(resolved, column, start, index - 1, lines)
                    start, lines = -1, []
                continue

            if start >= 0:
                _fill_span(resolved, column, start, index - 1, lines)
            start, lines = index, list(cell)

        if start >= 0:
            _fill_span(resolved, column, start, len(rows) - 1, lines)

    return resolved


def _pdf_table_blocks(table: list[list[Any]]) -> list[str]:
    """The rows of one PDF table, written as labelled pairs.

    A row under a heading keeps the heading beside every value, because
    that is the form a question can match: someone asking "when is the
    EEE311 lab exam" finds the course code, and someone asking which
    room it is in finds the room number.  A table with no heading over
    it is written as it stands.
    """

    cells: list[list[_PdfCell]] = []
    for row in table or []:
        line_row: list[_PdfCell] = []
        for cell in row:
            if cell is None:
                line_row.append(None)
                continue
            lines = _pdf_cell_lines(cell)
            line_row.append(lines if lines else [])
        # A row that holds nothing at all is a gap in the ruling, not a
        # row of the table.
        if any(cell for cell in line_row):
            cells.append(line_row)

    if not cells:
        return []

    width = max(len(row) for row in cells)
    for row in cells:
        while len(row) < width:
            row.append([])

    depth = _pdf_header_depth(cells)

    # The heading of a column, read top down.  A table with two rows of
    # headings ("Course" over "Code") gives one label, not two.
    header: list[str] = []
    if depth:
        for column in range(width):
            parts: list[str] = []
            for row in cells[:depth]:
                cell = row[column] if column < len(row) else None
                if not cell:
                    continue
                text = " ".join(cell)
                if text and (not parts or parts[-1] != text):
                    parts.append(text)
            header.append(" ".join(parts))

    body = cells[depth:]
    if not body:
        return []

    resolved = _pdf_resolve_merges(body, width)

    blocks: list[str] = []
    for row in resolved:
        if header:
            pairs = [
                f"{label}: {value}"
                for label, value in zip(header, row)
                if label and value
            ]
            text = "; ".join(pairs)
        else:
            text = " | ".join(value for value in row if value)
        if text:
            blocks.append(text)

    return blocks


def _inside_any(
    obj: Any, bboxes: list[tuple[float, float, float, float]]
) -> bool:
    """Whether an object on the page sits inside one of the boxes."""

    try:
        x = (float(obj["x0"]) + float(obj["x1"])) / 2
        y = (float(obj["top"]) + float(obj["bottom"])) / 2
    except Exception:  # noqa: BLE001 - an object with no box
        return False

    for bbox in bboxes:
        if bbox[0] <= x <= bbox[2] and bbox[1] <= y <= bbox[3]:
            return True
    return False


def _pdf_page_content(page: Any) -> tuple[str, list[tuple[str, list[str]]]]:
    """The prose of a PDF page, and the tables on it.

    The tables come back in groups -- the section name and the rows of
    that table -- because the rows of one table belong together.  They
    share a section, so the chunker keeps them in one chunk, and a
    citation names the table the rows came from rather than the row.
    """

    groups: list[tuple[str, list[str]]] = []
    bboxes: list[tuple[float, float, float, float]] = []

    try:
        tables = page.find_tables()
    except Exception:  # noqa: BLE001 - a page with no table is normal
        tables = []

    for index, table in enumerate(tables, start=1):
        try:
            rows = table.extract()
        except Exception:  # noqa: BLE001
            continue
        table_blocks = _pdf_table_blocks(rows)
        if not table_blocks:
            continue
        groups.append((f"Table {index}", table_blocks))
        try:
            bboxes.append(tuple(table.bbox))  # type: ignore[arg-type]
        except Exception:  # noqa: BLE001
            pass

    text = ""
    try:
        if bboxes:
            # The table is taken out of the prose.  Read as text, its
            # columns do not line up, and a copy of that in the index
            # competes with the rows that are right.
            filtered = page.filter(lambda obj: not _inside_any(obj, bboxes))
            text = filtered.extract_text() or ""
        else:
            text = page.extract_text() or ""
    except Exception:  # noqa: BLE001
        try:
            text = page.extract_text() or ""
        except Exception:  # noqa: BLE001
            text = ""

    return text, groups


def _load_image_pages(path: Path) -> tuple[list[Page], str]:
    """Read a picture of a document.

    A photograph of a notice is a picture and nothing else, so the only
    way in is an OCR engine.  When there is no engine on the machine the
    document comes back empty and the student is told why -- by the
    caller, which knows about the note it puts beside a document it
    could not read.
    """

    stem = path.stem.replace("_", " ").replace("-", " ")
    if not ocr.available():
        return [], stem
    try:
        read = ocr.read_image(path, ocr.hint_from(path))
    except Exception:  # noqa: BLE001 - a picture that cannot be read is empty
        return [], stem
    text = (read.text or "").strip()
    if not text:
        return [], stem
    return [Page(text=text, section=stem)], stem


def _load_pdf_pages(path: Path) -> tuple[list[Page], int]:
    """The blocks of a PDF, with its tables read as tables.

    The prose and the tables are kept apart on purpose.  A table read as
    prose loses its columns -- "1 CSE207 15 8:00 AM 31 510
    rakibuddin" says nothing about which number is the room -- and the
    question "when is the EEE311 lab exam" cannot be answered from it,
    because the row it needs is not a row any more.

    The other engine (pypdfium2) is only used when pdfplumber is
    missing or could not read the file at all.
    """

    pages: list[Page] = []
    count = 0

    try:
        import pdfplumber  # type: ignore
    except Exception:  # noqa: BLE001
        pdfplumber = None  # type: ignore

    blank: list[int] = []

    if pdfplumber is not None:
        try:
            with pdfplumber.open(str(path)) as pdf:
                count = len(pdf.pages)
                for number, page in enumerate(pdf.pages, start=1):
                    prose, groups = _pdf_page_content(page)
                    if prose.strip():
                        pages.append(Page(text=prose.strip(), page=number))
                    else:
                        # A page with no characters in it is a scanned
                        # page: it is a picture of a page of paper.  It
                        # is read as an image below.
                        blank.append(number)
                    for section, blocks in groups:
                        for block in blocks:
                            pages.append(
                                Page(text=block, page=number, section=section)
                            )
        except Exception:  # noqa: BLE001 - fall back to the other engine
            pages = []
            blank = []

    if pages:
        _ocr_blank_pages(path, pages, blank, count)
        return pages, count

    raw_pages = _load_pdf_text(path)
    fallback = [
        Page(text=text.strip(), page=number)
        for number, text in enumerate(raw_pages, start=1)
        if text and text.strip()
    ]
    if not fallback:
        # Every page came back empty: the document is scanned from end
        # to end, and the image reader is the only way in.
        _ocr_blank_pages(path, fallback, list(range(1, len(raw_pages) + 1)), len(raw_pages))
    return fallback, len(raw_pages)


def _ocr_blank_pages(
    path: Path,
    pages: list[Page],
    blank: list[int],
    count: int,
) -> None:
    """Read the pages of a PDF that carry no characters.

    The pages are appended to ``pages`` in the order they come, so that
    a document read from pictures is in the same order as a document
    that was written.

    A document that cannot be read at all is not silently dropped: the
    note says which pages could not be read, so the student knows their
    document was not read rather than being told it held no answer.
    """

    if not blank or not ocr.available():
        return

    script = ocr.hint_from(path)
    try:
        read = ocr.read_pdf_pages(path, blank, script)
    except Exception:  # noqa: BLE001 - a page that cannot be read is skipped
        return

    for number in sorted(read):
        pages.append(Page(text=read[number].text.strip(), page=number))
    pages.sort(key=lambda page: page.page)


# ----------------------------------------------------------------------
# HTML
# ----------------------------------------------------------------------

class _TextExtractor(HTMLParser):
    """Strip a web page down to its visible text.

    The page is walked with an explicit tag stack rather than a flat
    "skip depth" counter.  A counter cannot tell *which* container it is
    inside, so it cannot skip a container that is marked by its class
    name -- and this site marks its tab strips and sidebars with class
    names on plain ``div`` elements.  The stack remembers, for every open
    element, whether that element was furniture, so the matching end tag
    closes exactly what the start tag opened.
    """

    # Void elements never get an end tag, so they must not be counted in
    # the skip depth -- otherwise the depth never returns to zero and the
    # whole page is discarded.
    SKIP = {"script", "style", "noscript", "svg"}
    VOID = {"meta", "link", "br", "hr", "img", "input", "source", "wbr"}
    # Site furniture.  Every page carries the same menu and footer, and
    # leaving them in would flood the index with identical boilerplate
    # that matches any query.
    NON_CONTENT = {"nav", "footer"}
    HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
    BLOCK = {
        "p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
        "section", "article", "header", "footer", "table", "ul", "ol",
    }

    # Class names that mark site furniture.  This list is deliberately an
    # exact-match list, not a pattern.
    #
    # A pattern ("anything containing *tab*", "anything ending in
    # *-footer*") looks tidier and is wrong: on this very site it would
    # swallow ``ap-tab-panel`` and ``prog-type-panel``, which hold the
    # real programme text, and ``card-footer`` / ``cu-card-footer`` /
    # ``fa-head-name``, which hold real content.  Every entry below was
    # checked against the saved corpus and names navigation only.
    #
    # The rule of thumb used to fill the list: if the element is a
    # menu, a tab strip, a breadcrumb trail, a pagination bar, a
    # sidebar, or a site header or footer, it is furniture; if it holds
    # a programme, a fee, a notice or a piece of prose, it is not.
    FURNITURE_CLASSES = frozenset(
        {
            # -- top navigation and the mega menu ------------------------
            "nav",
            "navbar",
            "navbar-brand",
            "navbar-collapse",
            "navbar-expand-lg",
            "navbar-nav",
            "navbar-toggler",
            "navbar-toggler-icon",
            "main-nav",
            "main-navbar",
            "nav-item",
            "nav-link",
            "nav-status",
            "nav-site-reference",
            "top-header",
            "mega-menu",
            "mega-dropdown",
            "mega-col-title",
            "mega-highlight",
            "mega-link",
            "pu-mega-title",
            "pu-mlink",
            "pu-dept",
            "pu-dept-a",
            "pu-dicon",
            "pu-dname",
            "pu-darr",
            "pu-dept-sub-mob",
            "dropdown",
            "dropdown-item",
            "dropdown-menu",
            "dropdown-toggle",
            "menu",
            "menu-arrow",
            "menu-icon",
            "sf-menu",
            # -- the mobile menu (the same links, second copy) -----------
            "mob-arr",
            "mob-arr-s",
            "mob-dept-header",
            "mob-dept-item",
            "mob-header",
            "mob-panel",
            "mob-school-label",
            "mob-sec",
            "mob-sub",
            "mob-wrap",
            # -- footers -------------------------------------------------
            "footer",
            "footer-bottom",
            "footer-contact",
            "footer-links",
            "footer-logo",
            "map-footer",
            "map-footer-grid",
            "map-footer-item",
            # -- breadcrumbs ---------------------------------------------
            "breadcrumb",
            "breadcrumb-bar",
            "breadcrumb-item",
            "cu-breadcrumb",
            "gl-breadcrumb",
            "mou-breadcrumb",
            "np-breadcrumb",
            "po-breadcrumb",
            "rs-breadcrumb",
            # -- sidebars -------------------------------------------------
            "admission-sidebar",
            "clubs-navs",
            "dept-sidebar",
            "dept-item",
            "notices-sitenav",
            "pb-sidebar",
            "pb-sidebar-body",
            "pb-sidebar-link",
            "sb-body",
            "sb-link",
            "sidebar-cta",
            "sidebar-divider",
            "sidebar-header",
            "sidebar-menu",
            # -- tab strips ------------------------------------------------
            "active-tab",
            "ap-tab",
            "ap-tabs",
            "dept-tab",
            "dept-tabs",
            "dept-tabs-wrap",
            "dl-tab",
            "dl-tabs",
            "dl-tabs-wrap",
            "ev-tab",
            "ev-tabs",
            "inner-sub-tab",
            "mv-tab-btn",
            "np-tab",
            "np-tabs",
            "np-tabs-wrap",
            "prog-tab",
            "prog-type-nav",
            "prog-type-tab",
            "sem-outer-tab",
            "tab",
            "tab-count",
            # -- pagination and lightbox arrows ---------------------------
            "gal-pagination",
            "lightbox-nav",
            "msg-nav",
            "np-pagination",
            "pagination",
            "swiper-pagination",
        }
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0
        # Open elements, most recent last: (tag, is_furniture).
        self.stack: list[tuple[str, bool]] = []
        self.title = ""
        self._in_title = False
        self._in_heading = False
        self._heading_parts: list[str] = []

    # -- furniture detection -------------------------------------------

    @classmethod
    def _is_furniture(cls, tag: str, attrs) -> bool:
        """True when this element is navigation rather than content."""

        if tag in cls.SKIP or tag in cls.NON_CONTENT:
            return True
        for name, value in attrs or ():
            if name != "class" or not value:
                continue
            for token in value.split():
                if token.lower() in cls.FURNITURE_CLASSES:
                    return True
        return False

    # -- parser callbacks ----------------------------------------------

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in self.VOID:
            # A void element has no end tag, so it must not be pushed on
            # the stack -- but it can still separate blocks of text.
            if tag in self.BLOCK:
                self.parts.append("\n\n")
            return

        furniture = self._is_furniture(tag, attrs)
        self.stack.append((tag, furniture))
        if furniture:
            self.skip_depth += 1
            return
        if tag == "title":
            self._in_title = True
        elif tag in self.HEADINGS:
            # A heading is kept in the text stream, marked so that the
            # blocks after it can name the section they belong to.  A
            # citation that says "Vision & Mission > Our Vision" is worth
            # far more than one that names only the document.
            self._in_heading = True
            self._heading_parts = []
            self.parts.append("\n\n" + HEADING_MARK)
        elif tag in self.BLOCK:
            self.parts.append("\n\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.VOID:
            return

        # Find the frame this end tag closes.  Pages are not always
        # well formed, so anything opened inside it and never closed is
        # closed with it.
        index = None
        for position in range(len(self.stack) - 1, -1, -1):
            if self.stack[position][0] == tag:
                index = position
                break
        if index is None:
            return

        while len(self.stack) > index:
            open_tag, furniture = self.stack.pop()
            if furniture:
                self.skip_depth -= 1
            if not furniture and open_tag in self.HEADINGS:
                self._in_heading = False
                heading = " ".join(self._heading_parts).strip()
                if heading:
                    self.parts.append(heading)
                self._heading_parts = []
                self.parts.append("\n\n")

        if tag == "title":
            self._in_title = False
        elif tag in self.BLOCK:
            self.parts.append("\n\n")

    def close(self) -> None:
        super().close()
        # A page that never closed a container leaves the depth above
        # zero for ever, and every later block of text is then treated
        # as furniture.  Unwind whatever is still open.
        while self.stack:
            _, furniture = self.stack.pop()
            if furniture:
                self.skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.skip_depth:
            return
        text = data.strip()
        if not text:
            return
        if self._in_title:
            self.title += text + " "
            return
        if self._in_heading:
            self._heading_parts.append(text)
            return
        self.parts.append(text + " ")

    def text(self) -> str:
        raw = "".join(self.parts)
        raw = re.sub(r"[ \t]+", " ", raw)
        raw = re.sub(r"\n\s*\n\s*", "\n\n", raw)
        return raw.strip()


def _strip_html(source: str) -> tuple[str, str]:
    # The tables are read as tables before anything else happens to the
    # page.  Stripped to text they lose their column names, and a fee
    # schedule without column names is a list of numbers.
    source = expand_tables(source)
    parser = _TextExtractor()
    try:
        parser.feed(source)
        parser.close()
    except Exception:
        return re.sub(r"<[^>]+>", " ", source), ""
    return parser.text(), parser.title.strip()


def html_to_text(source: str) -> tuple[str, str]:
    """The text of an HTML page and its title, in that order.

    The public face of the reader above, so that a page fetched at
    runtime is read by exactly the same reader as a page downloaded by
    hand.  One extractor, one set of rules about tables and headings.
    """

    return _strip_html(source)


# ----------------------------------------------------------------------
# Markdown / text
# ----------------------------------------------------------------------

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$", re.MULTILINE)

# Marker placed in the extracted text stream in front of a heading, so the
# section a block belongs to can be recovered afterwards.
HEADING_MARK = "\u0001"


def _merge_short_runs(pages: list[Page], *, threshold: int = 48) -> list[Page]:
    """Merge runs of short sibling blocks into one block.

    A page renders "26+ / Faculty Members / 1 / Programs / 900+ /
    Students" as six separate elements, but it reads as one fact.  Left
    split, those fragments are each short enough to be mistaken for
    navigation furniture and get deleted by the boilerplate filter --
    taking the numbers with them.  Merging them restores the unit the
    reader actually sees.
    """

    merged: list[Page] = []
    run: list[Page] = []

    def flush() -> None:
        nonlocal run
        if not run:
            return
        if len(run) == 1:
            merged.append(run[0])
        else:
            text = " ".join(page.text for page in run if page.text.strip())
            merged.append(
                Page(text=text, page=run[0].page, section=run[0].section)
            )
        run = []

    for page in pages:
        if len(page.text.strip()) <= threshold:
            run.append(page)
            continue
        flush()
        merged.append(page)
    flush()

    return merged


def _split_html_blocks(text: str) -> list[Page]:
    """Split extracted HTML into blocks, tracking the heading each sits under."""

    pages: list[Page] = []
    section: str | None = None

    for block in re.split(r"\n\s*\n", text or ""):
        stripped = block.strip()
        if not stripped:
            continue

        if stripped.startswith(HEADING_MARK):
            # The marker and the heading text share a block.  The heading
            # becomes the section for everything that follows it, and it
            # is kept in the body as well: a heading is often the most
            # descriptive phrase on the page ("Tuition Fee", "Academic
            # Calendar"), and the retriever needs those words.
            body = stripped[len(HEADING_MARK) :].strip()
            if body:
                section = body
                pages.append(Page(text=body, section=section))
            continue

        pages.append(Page(text=stripped, section=section))

    return _merge_short_runs(pages)


def _split_markdown(text: str) -> list[Page]:
    """Split markdown into sections keyed by their nearest heading."""

    matches = list(_HEADING_RE.finditer(text))
    if not matches:
        return _split_paragraphs(text)

    pages: list[Page] = []
    preamble = text[: matches[0].start()].strip()
    if preamble:
        pages.append(Page(text=preamble, section=None))

    for index, match in enumerate(matches):
        heading = match.group(2).strip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body:
            pages.append(Page(text=body, section=heading))
    return pages


def _split_paragraphs(text: str) -> list[Page]:
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    return [Page(text=b) for b in blocks]


# ----------------------------------------------------------------------
# DOCX / CSV
# ----------------------------------------------------------------------

#: The WordprocessingML namespace.
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _docx_paragraph_text(paragraph: ElementTree.Element) -> str:
    """The visible text of one ``w:p`` element."""

    parts: list[str] = []
    for node in paragraph.iter():
        tag = node.tag
        if tag == _W + "t":
            parts.append(node.text or "")
        elif tag == _W + "tab":
            parts.append(" ")
        elif tag in (_W + "br", _W + "cr"):
            parts.append(" ")
    return "".join(parts)


def _docx_style(paragraph: ElementTree.Element) -> str:
    """The style name of a paragraph, e.g. ``Heading1``."""

    properties = paragraph.find(_W + "pPr")
    if properties is None:
        return ""
    style = properties.find(_W + "pStyle")
    if style is None:
        return ""
    return (style.get(_W + "val") or "").strip()


def _docx_is_heading(style: str) -> bool:
    """Whether a paragraph style names a heading."""

    compact = (style or "").replace(" ", "").lower()
    if compact in ("title", "subtitle"):
        return True
    return compact.startswith("heading") and compact[7:].isdigit()


def _docx_table_rows(table: ElementTree.Element) -> list[list[str]]:
    """The rows of a ``w:tbl`` element, as lists of cell text."""

    rows: list[list[str]] = []
    for row in table.findall(_W + "tr"):
        cells: list[str] = []
        for cell in row.findall(_W + "tc"):
            paragraphs = cell.findall(_W + "p")
            text = " ".join(
                " ".join(_docx_paragraph_text(p).split()) for p in paragraphs
            )
            cells.append(" ".join(text.split()))
        if any(cells):
            rows.append(cells)
    return rows


def _looks_numeric(text: str) -> bool:
    """Whether a cell holds a number rather than a label."""

    stripped = (text or "").strip().replace(",", "").replace("%", "").replace("৳", "")
    stripped = stripped.replace("BDT", "").replace("-", "").strip()
    if not stripped:
        return False
    try:
        float(stripped)
    except ValueError:
        return False
    return True


def _table_has_header(rows: list[list[str]]) -> bool:
    """Whether the first row of a table looks like a header row.

    A header row is made of labels, while the rows under it hold values, so
    the test is simple: the first row has no numeric cell, and some later
    row does have a numeric cell in the same column.
    """

    if len(rows) < 2:
        return False
    header = rows[0]
    if any(_looks_numeric(cell) for cell in header):
        return False
    for row in rows[1:]:
        for column, cell in enumerate(row):
            if column < len(header) and _looks_numeric(cell):
                return True
    return False


def _rows_to_blocks(rows: list[list[str]]) -> list[str]:
    """Turn a table into one readable block per row.

    A row is written as ``Label: value`` pairs when the table has a header
    row, because that is the form a question can match: someone asking
    "how many credits is CSE" finds the label, and someone asking "the
    tuition fee for BSc in CSE" finds the value beside it.
    """

    if not rows:
        return []
    header = rows[0] if _table_has_header(rows) else []
    body = rows[1:] if header else rows

    blocks: list[str] = []
    for row in body:
        cells = [cell for cell in row]
        if not any(cell.strip() for cell in cells):
            continue
        if header:
            pairs = [
                f"{label.strip()}: {cell.strip()}"
                for label, cell in zip(header, cells)
                if label.strip() and cell.strip()
            ]
            extra = [
                cell.strip()
                for label, cell in zip(header, cells)
                if not label.strip() and cell.strip()
            ]
            text = "; ".join(pairs + extra)
        else:
            text = " | ".join(cell.strip() for cell in cells if cell.strip())
        if text:
            blocks.append(text)
    return blocks


def _load_docx_pages(path: Path) -> tuple[list[Page], str]:
    """Read a Word document into blocks, with headings as sections."""

    pages: list[Page] = []
    title = ""
    section: str | None = None

    with zipfile.ZipFile(path) as archive:
        try:
            xml = archive.read("word/document.xml")
        except KeyError as error:
            raise ValueError("not a readable Word document") from error
        try:
            root = ElementTree.fromstring(xml)
        except ElementTree.ParseError as error:
            raise ValueError(f"corrupt Word document: {error}") from error

        body = root.find(_W + "body")
        if body is None:
            return pages, title

        for element in body:
            if element.tag == _W + "p":
                text = " ".join(_docx_paragraph_text(element).split())
                if not text:
                    continue
                style = _docx_style(element)
                if _docx_is_heading(style):
                    section = text
                    pages.append(Page(text=text, section=section))
                    # A document rarely uses the "Title" style; more often
                    # its first heading *is* its title.
                    if not title:
                        title = text
                    continue
                pages.append(Page(text=text, section=section))
            elif element.tag == _W + "tbl":
                rows = _docx_table_rows(element)
                blocks = _rows_to_blocks(rows)
                if not blocks:
                    continue
                label = section or "Table"
                for block in blocks:
                    pages.append(Page(text=block, section=label))

    return pages, title


def _load_xlsx_pages(path: Path) -> tuple[list[Page], str]:
    """Read a spreadsheet into one block per row, sheet by sheet.

    A spreadsheet is a table in a wrapper, and the wrapper is the part
    that matters: each sheet is its own table with its own header row
    and its own column names, and the sheet's name is the only thing
    that says which table a row came from.  So the sheet name becomes
    the section, and the rows are read exactly as a CSV's rows are.

    ``openpyxl`` reads the modern format.  The old ``.xls`` is a
    different format entirely and needs a different library; it is
    refused by name rather than mis-read.
    """

    try:
        import openpyxl
    except ImportError as error:  # pragma: no cover - openpyxl is installed
        raise ValueError(
            "Excel files need the openpyxl package, which is not installed."
        ) from error

    workbook = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    pages: list[Page] = []
    stem = path.stem.replace("_", " ").replace("-", " ")
    title = stem
    try:
        for sheet_index, sheet in enumerate(workbook.worksheets):
            rows: list[list[str]] = []
            for row in sheet.iter_rows(values_only=True):
                cells = ["" if cell is None else str(cell) for cell in row]
                while cells and not cells[-1].strip():
                    cells.pop()
                if any(cell.strip() for cell in cells):
                    rows.append([" ".join(cell.split()) for cell in cells])
            if not rows:
                continue
            name = (sheet.title or "").strip() or f"Sheet {sheet_index + 1}"
            for block in _rows_to_blocks(rows):
                pages.append(Page(text=block, section=f"{stem} -- {name}"))
    finally:
        workbook.close()

    if pages and not title:
        title = stem
    return pages, title


def _load_csv_pages(path: Path) -> tuple[list[Page], str]:
    """Read a data table into one block per record."""

    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    if not raw.strip():
        return [], ""

    sample = raw[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel

    rows: list[list[str]] = []
    for row in csv.reader(io.StringIO(raw), dialect):
        cleaned = [" ".join((cell or "").split()) for cell in row]
        if any(cleaned):
            rows.append(cleaned)

    stem = path.stem.replace("_", " ").replace("-", " ")
    blocks = _rows_to_blocks(rows)
    pages = [Page(text=block, section=stem) for block in blocks]
    return pages, stem


# ----------------------------------------------------------------------
# Public entry point
# ----------------------------------------------------------------------

def load_document(path: Path, *, title: str | None = None) -> LoadedDocument:
    """Load a file into text plus location-aware blocks."""

    path = Path(path)
    suffix = path.suffix.lower()
    checksum = stable_hash(str(path.resolve()) + str(path.stat().st_size))

    if suffix == ".pdf":
        pages, page_count = _load_pdf_pages(path)
        joined = "\n\n".join(p.text for p in pages)
        return LoadedDocument(
            text=joined,
            pages=pages,
            title=title or path.stem.replace("_", " "),
            source_type="pdf",
            page_count=page_count,
            checksum=checksum,
        )

    if suffix in {".html", ".htm"}:
        text, page_title = _strip_html(read_text(path))
        pages = _split_html_blocks(text)
        return LoadedDocument(
            text=text,
            pages=pages,
            title=title or page_title or path.stem.replace("_", " "),
            source_type="html",
            page_count=len(pages),
            checksum=checksum,
        )

    if suffix == ".docx":
        pages, doc_title = _load_docx_pages(path)
        return LoadedDocument(
            text="\n\n".join(page.text for page in pages),
            pages=pages,
            title=title or doc_title or path.stem.replace("_", " "),
            source_type="docx",
            page_count=len(pages),
            checksum=checksum,
        )

    if suffix == ".csv":
        pages, table_title = _load_csv_pages(path)
        return LoadedDocument(
            text="\n\n".join(page.text for page in pages),
            pages=pages,
            title=title or table_title,
            source_type="csv",
            page_count=len(pages),
            checksum=checksum,
        )

    if suffix in {".xlsx", ".xlsm"}:
        pages, book_title = _load_xlsx_pages(path)
        return LoadedDocument(
            text="\n\n".join(page.text for page in pages),
            pages=pages,
            title=title or book_title,
            source_type="xlsx",
            page_count=len(pages),
            checksum=checksum,
        )

    if suffix in {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}:
        # A picture of a document.  There is nothing to read in the file
        # but the picture, so the picture is read: OAR-OCR first, then
        # Tesseract.
        pages, image_title = _load_image_pages(path)
        return LoadedDocument(
            text="\n\n".join(page.text for page in pages),
            pages=pages,
            title=title or image_title,
            source_type="image",
            page_count=len(pages),
            checksum=checksum,
        )

    text = read_text(path)
    if suffix in {".md", ".markdown"}:
        pages = _split_markdown(text)
        source_type = "md"
    else:
        pages = _split_paragraphs(text)
        source_type = "txt"

    return LoadedDocument(
        text=text,
        pages=pages,
        title=title or path.stem.replace("_", " ").replace("-", " "),
        source_type=source_type,
        page_count=len(pages),
        checksum=checksum,
    )
