"""Seed the CAMPUS.PU corpus.

Two sources:

1.  The university's public website.  Only pages that are already public
    without a login are fetched, and every page is stored with the URL it
    came from and the time it was retrieved, so a citation can name the
    source.
2.  Local files that a student supplies -- the university information
    note, an assignment, a handbook PDF.

Usage:
    python scripts/seed_corpus.py [--max-pages 40] [--depth 2] [--delay 1.0]
"""

from __future__ import annotations

import argparse
import html as html_module
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

# The default Windows console is cp1252 and cannot represent Bangla,
# which the benchmark contains.  Reconfigure once, here, rather than
# sprinkling errors="ignore" through the code.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from campus_pu.util import now_iso, slugify, write_json  # noqa: E402

#: A data URI carrying a base64 payload -- an inline image.
_DATA_URI = re.compile(
    r"(data:[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]*;base64,)([A-Za-z0-9+/=\s]{200,})",
    re.MULTILINE,
)

USER_AGENT = "CAMPUS.PU corpus builder (academic project; contact: student@presidency.edu.bd)"

SEED_URLS = [
    "https://www.presidency.edu.bd/",
]

# Pages that a university assistant is asked about most often.  They are
# attempted first so that a partial crawl still produces a useful corpus.
PRIORITY_PATHS = [
    # -- academics: the part a CSE student asks about most --
    "/academics",
    "/academics/cse",
    "/academics/cse/curriculum",
    "/academics/cse/programs",
    "/academics/cse/notices",
    "/academics/cse/alumni",
    "/academics/cse/research",
    "/academics/cse/gallery",
    "/academics/cse/mou-partners",
    "/academics/programs",
    "/academics/eee",
    "/academics/eee/curriculum",
    "/academics/eee/programs",
    "/academics/eee/notices",
    "/academics/laws",
    "/academics/laws/curriculum",
    "/academics/laws/programs",
    "/academics/economics",
    "/academics/economics/curriculum",
    "/academics/english",
    "/academics/english/curriculum",
    "/clubs/programming-club",
    "/academics/calendar",
    "/academics/eee",
    "/academics/eee/curriculum",
    "/academics/civil",
    "/academics/civil/curriculum",
    "/academics/business-administration",
    "/academics/business-administration/curriculum",
    "/academics/law",
    "/academics/law/curriculum",
    "/academics/economics",
    "/academics/english",
    "/academics/certificate",
    # -- about --
    "/about",
    "/about/history",
    "/about/vision-mission",
    "/about/core-values",
    "/about/accreditation",
    "/about/ranking",
    "/about/chancellor",
    "/about/vice-chancellor",
    "/about/administration",
    "/about/board-of-trustees",
    "/about/syndicate",
    "/about/annual-report",
    "/about/policies",
    "/about/iqac",
    "/about/ugc",
    "/about/disclosure",
    # -- admissions --
    "/admissions",
    "/admissions/apply/apply-now",
    "/admissions/apply/requirements",
    "/admissions/apply/procedure",
    "/admissions/apply/academic-calendar",
    "/admissions/apply/faq",
    "/admissions/apply/tuition-fee",
    "/admissions/apply/scholarship",
    "/admissions/apply/programs",
    "/admissions/apply/credit-transfer",
    "/admissions/apply/admission-team",
    # -- administration --
    "/administration/registrar",
    "/administration/treasurer",
    "/administration/academic-council",
    "/administration/dean-of-faculties",
    "/administration/proctorial-body",
    # -- campus and services --
    "/student-portal",
    "/transport",
    "/careers",
    "/alumni",
    "/contact",
    "/notices",
    "/events",
    "/facilities",
    "/hostel",
    "/library",
    "/examination",
]

SKIP_EXTENSIONS = re.compile(r"\.(css|js|png|jpg|jpeg|gif|svg|ico|webp|woff2?|ttf|zip|mp4|mp3)$", re.I)

#: Official calendar PDFs are hosted on this university-owned asset domain.
OFFICIAL_PDF_HOSTS = frozenset({"pu.edu.bd"})
#: A linked file larger than this is not downloaded by the public-site crawler.
MAX_PDF_BYTES = 25 * 1024 * 1024


def fetch(url: str, timeout: float = 30.0) -> tuple[int, str]:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en,bn;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            charset = response.headers.get_content_charset() or "utf-8"
            return response.status, raw.decode(charset, errors="replace")
    except urllib.error.HTTPError as error:
        return error.code, ""
    except (urllib.error.URLError, OSError, ValueError):
        return 0, ""


def fetch_pdf(url: str, timeout: float = 30.0) -> tuple[int, bytes]:
    """Fetch a bounded, signature-checked public PDF.

    The university calendar page links to official PDFs on ``pu.edu.bd``.
    Treating a PDF URL as HTML silently lost the document, while fetching an
    unbounded body would let a malformed link consume the machine's disk.
    Only a PDF signature is accepted and the response is capped at 25 MiB.
    """

    if urlparse(url).scheme.lower() != "https" or not is_official_pdf_url(url):
        return 403, b""

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/pdf,application/octet-stream;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            geturl = getattr(response, "geturl", None)
            final_url = geturl() if callable(geturl) else getattr(response, "url", url)
            final_url = final_url or url
            if urlparse(final_url).scheme.lower() != "https" or not is_official_pdf_url(final_url):
                return 403, b""
            raw = response.read(MAX_PDF_BYTES + 1)
            if len(raw) > MAX_PDF_BYTES:
                return 413, b""
            if not raw.startswith(b"%PDF-"):
                return 415, b""
            return response.status, raw
    except urllib.error.HTTPError as error:
        return error.code, b""
    except (urllib.error.URLError, OSError, ValueError):
        return 0, b""


def extract_title(html: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    if not match:
        return ""
    title = re.sub(r"<[^>]+>", "", match.group(1))
    title = html_module.unescape(title)
    title = re.sub(r"\s+", " ", title).strip()
    # The site appends its own name to every title.  Keeping it would put
    # the same four words in every document title, which helps nobody.
    title = re.sub(r"\s*[|\u2013\u2014-]\s*Presidency University.*$", "", title).strip()
    return title[:160]


def extract_links(html: str, base: str) -> list[str]:
    links: list[str] = []
    for match in re.finditer(r"href\s*=\s*[\"']([^\"'#]+)[\"']", html, re.I):
        href = match.group(1).strip()
        if not href or href.lower().startswith(("mailto:", "javascript:", "tel:")):
            continue
        absolute = urljoin(base, href)
        parsed = urlparse(absolute)
        if parsed.scheme not in ("http", "https"):
            continue
        if SKIP_EXTENSIONS.search(parsed.path):
            continue
        links.append(absolute.split("#")[0])
    return links


def _normalized_host(value: str) -> str:
    """Return the hostname without a leading ``www.`` or port."""

    parsed = urlparse(value if "://" in value else f"//{value}")
    hostname = (parsed.hostname or "").lower()
    return hostname[4:] if hostname.startswith("www.") else hostname


def is_pdf_url(url: str) -> bool:
    """Whether a URL names a PDF by its path, not by its query string."""

    return urlparse(url).path.lower().endswith(".pdf")


def is_official_pdf_url(url: str) -> bool:
    """Whether a PDF is on the university's verified asset host."""

    return is_pdf_url(url) and _normalized_host(url) in OFFICIAL_PDF_HOSTS


def same_host(url: str, host: str) -> bool:
    return bool(_normalized_host(url)) and _normalized_host(url) == _normalized_host(host)


def allowed_crawl_url(url: str, host: str) -> bool:
    """Keep HTML on the seed host; allow only verified off-host PDF assets."""

    return same_host(url, host) or is_official_pdf_url(url)


def strip_inline_images(html: str) -> tuple[str, int]:
    """Remove base64 image payloads before the page is written.

    Two of the university's pages carry inline photographs worth 6 MB
    between them, as ``data:image/jpeg;base64,...`` in an ``<img src>``.
    The text extractor only reads what sits between the tags, so the
    payload contributes nothing to the corpus -- it is three megabytes
    of photograph that no question can ever retrieve.

    The marker is left in place so the page still reads as what it is,
    and so a reader of the corpus can see that something was there.
    ``diagnostics/check_strip_base64.py`` proves that the extracted text
    is byte-identical with and without the payloads.
    """

    count = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal count
        count += 1
        size = len(match.group(2))
        return f"{match.group(1)}[inline image removed by CAMPUS.PU, {size} chars]"

    return _DATA_URI.sub(replace, html), count


def save_page(html: str, url: str, out_dir: Path) -> tuple[Path, Path]:
    parsed = urlparse(url)
    slug = slugify(parsed.path.strip("/") or "home")
    slug = slug or "home"
    html_path = out_dir / f"{slug}.html"
    meta_path = out_dir / f"{slug}.html.meta.json"

    html, _removed = strip_inline_images(html)
    html_path.write_text(html, encoding="utf-8")
    write_json(
        meta_path,
        {
            "title": extract_title(html) or slug.replace("-", " ").title(),
            "url": url,
            "authority": "official",
            "publisher": "Presidency University",
            "source": "public website",
            "retrieved_at": now_iso(),
        },
    )
    return html_path, meta_path


def save_pdf(data: bytes, url: str, out_dir: Path) -> tuple[Path, Path]:
    """Save an official PDF with a provenance sidecar for the indexer."""

    if not data.startswith(b"%PDF-"):
        raise ValueError("the response is not a PDF")
    parsed = urlparse(url)
    path_text = unquote(parsed.path)
    slug = slugify(f"{parsed.netloc}-{path_text.strip('/')}")[:140] or "official-document"
    pdf_path = out_dir / f"pdf-{slug}.pdf"
    meta_path = out_dir / f"{pdf_path.name}.meta.json"
    title = re.sub(r"[_-]+", " ", Path(path_text).stem).strip()
    title = re.sub(r"\s+", " ", title)[:160] or "Official university PDF"
    pdf_path.write_bytes(data)
    write_json(
        meta_path,
        {
            "title": title,
            "url": url,
            "authority": "official",
            "publisher": "Presidency University",
            "source": "public website linked PDF",
            "retrieved_at": now_iso(),
        },
    )
    return pdf_path, meta_path


def crawl(max_pages: int, depth: int, delay: float, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    host = urlparse(SEED_URLS[0]).netloc

    queue: list[tuple[str, int]] = []
    for path in PRIORITY_PATHS:
        queue.append((urljoin(SEED_URLS[0], path), 0))
    for seed in SEED_URLS:
        queue.append((seed, 0))

    seen: set[str] = set()
    saved: list[str] = []
    failed: list[str] = []

    while queue and len(saved) < max_pages:
        url, level = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)

        if is_pdf_url(url):
            status, pdf_data = fetch_pdf(url)
            if status != 200 or not pdf_data:
                failed.append(f"{status or 'ERR'} {url}")
                continue
            path, _ = save_pdf(pdf_data, url, out_dir)
            html = ""
        else:
            status, html = fetch(url)
            if status != 200 or not html.strip():
                failed.append(f"{status or 'ERR'} {url}")
                continue
            path, _ = save_page(html, url, out_dir)

        saved.append(str(path))
        print(f"  [{len(saved):>3}/{max_pages}] {status} {url}")

        if level < depth and html:
            for link in extract_links(html, url):
                if link in seen or not allowed_crawl_url(link, host):
                    continue
                item = (link, level + 1)
                # Official PDFs are the source material the linked page is
                # pointing at, so do not let a long priority-page queue push
                # them past max_pages.
                if is_official_pdf_url(link):
                    queue.insert(0, item)
                else:
                    queue.append(item)

        if delay:
            time.sleep(delay)

    return {"saved": saved, "failed": failed}


def copy_local(out_dir: Path, source_dir: Path) -> list[str]:
    """Copy the locally supplied source files into the corpus.

    Two of the documents are not on the public web: a compiled overview
    of the university and a course handout the department handed out.
    They are copied in from a folder the operator points at
    (``--local-dir``, by default ``local_sources/`` beside the project).
    Nothing here names a particular computer.
    """

    sources = [
        (
            source_dir / "presidency_university_info.txt",
            "presidency-university-info.txt",
            {
                "title": "Presidency University: Campus, Faculties, Admission and CSE Faculty",
                "authority": "official",
                "publisher": "Presidency University",
                "notes": "Compiled university overview held by the project team.",
            },
        ),
        (
            source_dir / "CSE322_Assignment2_Soron_241000001.pdf",
            "CSE322-Assignment-2.pdf",
            {
                "title": "CSE322 Assignment 2",
                "authority": "official",
                "publisher": "Department of CSE, Presidency University",
                "notes": "An actual course handout, used to test page-level citation.",
            },
        ),
    ]

    # The handout is named after the student who handed it in -- the name
    # carries their id -- so the name is not written here.  The file is
    # found by the course code in it, and no student's id has to be in
    # the repository for the seed to work.
    handouts = sorted(source_dir.glob("CSE322_Assignment2_*.pdf"))
    if handouts:
        sources[1] = (
            handouts[0],
            "CSE322-Assignment-2.pdf",
            {
                "title": "CSE322 Assignment 2",
                "authority": "official",
                "publisher": "Department of CSE, Presidency University",
                "notes": "An actual course handout, used to test page-level citation.",
            },
        )

    out_dir.mkdir(parents=True, exist_ok=True)

    copied: list[str] = []
    for source, name, meta in sources:
        if not source.exists():
            print(f"  ! missing local source: {source}")
            continue
        target = out_dir / name
        target.write_bytes(source.read_bytes())
        write_json(
            out_dir / f"{name}.meta.json",
            {**meta, "retrieved_at": now_iso()},
        )
        copied.append(str(target))
        print(f"  + {target.name}")
    return copied


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the CAMPUS.PU corpus.")
    parser.add_argument("--max-pages", type=int, default=40)
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--out", default=str(ROOT / "corpus"))
    parser.add_argument("--skip-web", action="store_true", help="only copy local files")
    parser.add_argument(
        "--local-dir",
        default=str(ROOT / "local_sources"),
        help="folder holding the documents that are not on the public web",
    )
    args = parser.parse_args()

    out_dir = Path(args.out)

    print("Local sources")
    copy_local(out_dir / "local", Path(args.local_dir))

    if args.skip_web:
        return 0

    print(f"\nCrawling the public website (max {args.max_pages} pages)")
    result = crawl(args.max_pages, args.depth, args.delay, out_dir / "web")
    print(f"\nSaved {len(result['saved'])} pages, {len(result['failed'])} failed")
    for failure in result["failed"][:10]:
        print(f"  - {failure}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
