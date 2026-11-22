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
from xml.etree import ElementTree

from ..util import read_text, stable_hash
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
        raw_pages = _load_pdf_text(path)
        pages = [
            Page(text=text.strip(), page=number)
            for number, text in enumerate(raw_pages, start=1)
            if text and text.strip()
        ]
        joined = "\n\n".join(p.text for p in pages)
        return LoadedDocument(
            text=joined,
            pages=pages,
            title=title or path.stem.replace("_", " "),
            source_type="pdf",
            page_count=len(raw_pages),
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
