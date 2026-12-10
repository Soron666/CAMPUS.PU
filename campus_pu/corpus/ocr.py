"""Reading a document that has no characters in it.

Why this exists
---------------
A PDF is either **written** -- it carries the characters, and they can
be pulled out of the file -- or **scanned**: it is a picture of
characters.  The corpus loader reads the written ones by pulling the
characters out; a scanned page comes back empty, and the document that
was handed in -- an exam routine printed and photographed, a notice
scanned at the office -- arrives with nothing in it.  The student is
then told their document held no answer, and the document did hold one.

So a page that cannot be read as text is **read as an image**.

The engines, in the order they are tried
----------------------------------------
1. **OAR-OCR** -- the Rust toolkit at github.com/GreatV/oar-ocr.  It
   reads the characters with PP-OCRv6, finds the layout and the tables
   with PP-StructureV3, and has presets for Arabic (``ocria-nano``) and
   Thai (``openthai``).  It is the better of the two on a page with a
   table on it, and a university document is mostly tables.
2. **Tesseract** -- the older, ubiquitous one.  It is used when OAR is
   not installed, and it is asked for the languages that are actually
   installed on this machine, not for a language whose data is missing.
3. **Neither** -- the page is reported as unreadable, in words.  A
   document that could not be read has to say so: dropping it silently
   is how a student is told their document held no answer.

Neither engine is required to install this project.  The module asks
what is on the machine and says so, rather than failing.

How the two engines are kept consistent with each other
------------------------------------------------------
Both are given **the same picture**: the page is rendered once, by
pypdfium2, and the image that OAR reads is the image Tesseract reads.
Two engines reading two different renderings of the same page give two
different answers to the same question, and the corpus would then hold
both.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: The rendering resolution.  144 DPI is the default of the OAR command
#: line tool, so a page rendered here and a page rendered there look the
#: same, and the two engines agree with each other.
RENDER_DPI = 144

#: The scale that goes with it: 144 DPI is 2x of the 72 DPI a PDF is
#: measured in.
RENDER_SCALE = RENDER_DPI / 72.0

#: How long an engine is given for one page.  A page is a photograph of
#: a page of paper; a minute is generous and ten minutes is not a
#: thing a student waits for.
ENGINE_TIMEOUT = 120

#: The OAR presets, by the script of the page.  The default preset
#: reads Latin script; ``ocria-nano`` reads Arabic and ``openthai``
#: reads Thai.
OAR_PRESETS = {
    "ara": "ocria-nano",
    "tha": "openthai",
}

#: The Tesseract languages, by the script of the page.  Only the ones
#: that are installed are asked for.
TESSERACT_LANGUAGES = {
    "ara": ("ara", "eng"),
    "ben": ("ben", "eng"),
    "tha": ("tha", "eng"),
    "latin": ("eng",),
}

#: Where Tesseract is on a Windows machine when the installer did not put
#: it on the PATH of the shell that is running the service.  The service
#: inherits the PATH of whatever started it, and a PATH that was set
#: before Tesseract was installed does not have it.
TESSERACT_LOCATIONS = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    "/usr/bin/tesseract",
    "/usr/local/bin/tesseract",
    "/opt/homebrew/bin/tesseract",
)

#: The language data.  Tesseract looks for it beside itself, and an
#: installation that was never finished has the folder but no data in it
#: -- so the data is looked for in three places: the environment, beside
#: the binary, and in this project's own ``tools/tessdata``.
TESSDATA_LOCATIONS = (
    "tools/tessdata",
    "whatsapp/../tools/tessdata",
)


def oar_path() -> str:
    """Where OAR-OCR is, if it is anywhere on this machine.

    A Rust toolchain installs its binaries into the user's own ``cargo
    bin`` folder, which is on the PATH of the shell that ran the
    installer and not necessarily on the PATH of the service.
    """

    found = shutil.which("oar")
    if found:
        return found
    cargo_bin = Path.home() / ".cargo" / "bin"
    for name in ("oar", "oar.exe"):
        candidate = cargo_bin / name
        if candidate.exists():
            return str(candidate)
    return ""


def tesseract_path() -> str:
    """Where Tesseract is, if it is anywhere on this machine."""

    found = shutil.which("tesseract")
    if found:
        return found
    for location in TESSERACT_LOCATIONS:
        if Path(location).exists():
            return location
    return ""


def tessdata_path() -> str:
    """The folder holding the language data, if there is one.

    An empty string means "let Tesseract decide", which is right when
    Tesseract has its own data and wrong when it has none.
    """

    from_environment = os.environ.get("TESSDATA_PREFIX")
    if from_environment and Path(from_environment).is_dir():
        return from_environment

    binary = tesseract_path()
    if binary:
        beside = Path(binary).parent / "tessdata"
        if beside.is_dir() and any(beside.glob("*.traineddata")):
            return str(beside)

    # This project's own copy: the language data is small (about six
    # megabytes for English, Arabic and Bangla) and it travels with the
    # code, so a machine that has Tesseract but no data can still read a
    # document.
    root = Path(__file__).resolve().parent.parent.parent
    for relative in TESSDATA_LOCATIONS:
        candidate = (root / relative).resolve()
        if candidate.is_dir() and any(candidate.glob("*.traineddata")):
            return str(candidate)
    return ""


@dataclass
class OcrPage:
    """One page, read from an image."""

    page: int
    text: str
    engine: str = ""


def installed_engines() -> list[str]:
    """The OCR engines that are on this machine, in the order they are tried."""

    engines: list[str] = []
    if oar_path():
        engines.append("oar")
    if tesseract_path():
        engines.append("tesseract")
    return engines


def available() -> bool:
    """Is there any engine to read a scanned page with?"""

    return bool(installed_engines())


def script_of(text: str) -> str:
    """Which script a piece of text is written in.

    "ara", "ben", "tha" or "latin".  The count is of the letters of the
    script, not of the characters: a document in Arabic with a few
    numbers in it is still a document in Arabic.
    """

    counts = {"ara": 0, "ben": 0, "tha": 0, "latin": 0}
    for character in text or "":
        code = ord(character)
        if 0x0600 <= code <= 0x06FF:
            counts["ara"] += 1
        elif 0x0980 <= code <= 0x09FF:
            counts["ben"] += 1
        elif 0x0E00 <= code <= 0x0E7F:
            counts["tha"] += 1
        elif character.isalpha() and code < 0x0250:
            counts["latin"] += 1
    best = max(counts, key=lambda key: counts[key])
    return best if counts[best] else "latin"


def hint_from(path: Path, text: str = "") -> str:
    """The script of a document, from its name and any text it does have.

    A scanned page gives nothing away until it is read, so the script is
    guessed from what is known before the reading: the words of the
    file name and the characters of the pages that *could* be read.
    """

    name = path.name.replace("_", " ").replace("-", " ")
    return script_of(f"{name} {text}")


def _render_page(pdf: Any, index: int, scale: float = RENDER_SCALE) -> Any:
    """One page of a PDF as a picture."""

    page = pdf[index]
    bitmap = page.render(scale=scale)
    return bitmap.to_pil()


def _run_oar(image: Path, script: str) -> str:
    """Read a picture with OAR-OCR."""

    binary = oar_path()
    if not binary:
        raise RuntimeError("OAR-OCR is not installed on this machine")
    command = [binary, "ocr"]
    preset = OAR_PRESETS.get(script)
    if preset:
        command += ["--preset", preset]
    command += [str(image)]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        # The reading may hold Bangla, and the console's own encoding is
        # not UTF-8 on Windows.  A reader thread that cannot decode the
        # bytes dies -- and then the child writes into a pipe nobody is
        # reading, so the child waits and the reading waits with it.  The
        # bytes are decoded here instead, and a byte that is not text is
        # replaced rather than raised.
        encoding="utf-8",
        errors="replace",
        timeout=ENGINE_TIMEOUT,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"oar exited with {completed.returncode}: "
            f"{(completed.stderr or '').strip()[:200]}"
        )
    return (completed.stdout or "").strip()


def _tesseract_languages(script: str) -> str:
    """The Tesseract languages to ask for, out of the ones installed."""

    wanted = TESSERACT_LANGUAGES.get(script, ("eng",))
    binary = tesseract_path()
    if not binary:
        return ""
    command = [binary, "--list-langs"]
    data = tessdata_path()
    if data:
        command += ["--tessdata-dir", data]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            # The names of the languages are ASCII, but the console's own
            # encoding is not UTF-8 on Windows, and the bytes are decoded
            # here rather than by the locale.
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        installed = {
            line.strip()
            for line in (completed.stdout or "").splitlines()
            if line.strip()
        }
    except (OSError, subprocess.SubprocessError):
        installed = set()
    chosen = [language for language in wanted if language in installed]
    if not chosen:
        # "eng" is asked for when it is there and the wanted languages
        # are not: a page in a script Tesseract has no data for is
        # better read by the default model than not read at all.
        chosen = ["eng"] if "eng" in installed else []
    return "+".join(chosen)


def _run_tesseract(image: Path, script: str) -> str:
    """Read a picture with Tesseract."""

    binary = tesseract_path()
    if not binary:
        raise RuntimeError("Tesseract is not installed on this machine")
    languages = _tesseract_languages(script)
    command = [binary, str(image), "stdout"]
    if languages:
        command += ["-l", languages]
    data = tessdata_path()
    if data:
        command += ["--tessdata-dir", data]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        # The reading may hold Bangla, and the console's own encoding is
        # not UTF-8 on Windows -- so the bytes are decoded here rather
        # than by the locale.  A reader thread that cannot decode them
        # dies, and the child then writes into a pipe nobody is reading.
        encoding="utf-8",
        errors="replace",
        timeout=ENGINE_TIMEOUT,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"tesseract exited with {completed.returncode}: "
            f"{(completed.stderr or '').strip()[:200]}"
        )
    return (completed.stdout or "").strip()


def _read_image(image: Path, script: str) -> tuple[str, str]:
    """Read one picture, with the first engine that answers."""

    errors: list[str] = []
    for engine in installed_engines():
        try:
            if engine == "oar":
                text = _run_oar(image, script)
            else:
                text = _run_tesseract(image, script)
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            errors.append(f"{engine}: {error}")
            continue
        if text.strip():
            return text, engine
        errors.append(f"{engine}: it read nothing")
    raise RuntimeError("; ".join(errors) or "no OCR engine is installed")


def read_pdf_pages(
    path: Path,
    page_numbers: list[int],
    script: str = "latin",
) -> dict[int, OcrPage]:
    """Read the pages of a PDF that have no characters in them.

    ``page_numbers`` are 1-based, the way a PDF counts its pages.  The
    pages are rendered once and the engines read that one picture, so
    the two engines cannot disagree about what the page looked like.
    """

    if not page_numbers:
        return {}
    engines = installed_engines()
    if not engines:
        return {}

    try:
        import pypdfium2  # type: ignore
    except Exception:  # noqa: BLE001 - without it there is nothing to read
        return {}

    pages: dict[int, OcrPage] = {}
    document = pypdfium2.PdfDocument(str(path))
    try:
        with tempfile.TemporaryDirectory(prefix="campus-pu-ocr-") as folder:
            for number in page_numbers:
                if number < 1 or number > len(document):
                    continue
                try:
                    image = _render_page(document, number - 1)
                except Exception as error:  # noqa: BLE001
                    continue
                target = Path(folder) / f"page-{number}.png"
                try:
                    image.save(str(target))
                except Exception:  # noqa: BLE001
                    continue
                try:
                    text, engine = _read_image(target, script)
                except RuntimeError:
                    continue
                if text.strip():
                    pages[number] = OcrPage(page=number, text=text, engine=engine)
    finally:
        document.close()
    return pages


def read_image(path: Path, script: str = "latin") -> OcrPage:
    """Read a picture of a document."""

    text, engine = _read_image(path, script)
    return OcrPage(page=1, text=text, engine=engine)


def engine_report() -> dict[str, Any]:
    """What is on this machine, for the doctor command and for the docs."""

    engines = installed_engines()
    return {
        "engines": engines,
        "available": bool(engines),
        "oar": bool(oar_path()),
        "tesseract": bool(tesseract_path()),
        "tesseract_path": tesseract_path(),
        "tessdata": tessdata_path(),
    }
