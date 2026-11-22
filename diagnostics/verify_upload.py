"""Does a picture really become a document the assistant can cite?

The claim the upload door makes about a picture is not "it accepts a
PNG".  It is: *a photograph of a notice becomes something the
assistant can read and cite*.  Those are different claims and only the
second one is worth anything, so this script tests the second one.

It makes a picture that contains readable text -- a notice, drawn with
Pillow -- and then puts it through the same door the browser uses:

    POST /knowledge/upload  (multipart)

and then checks three things:

1. the door says the picture was read, and by what;
2. the *reading* is in the corpus, and the picture is kept beside it;
3. the assistant can find the reading by asking about what is written
   in the picture.

The third is the one that matters.  A reading that is stored but never
retrieved is not a document; it is a file.

The script cleans up after itself, before and after, because material
left in the corpus changes the retrieval surface and quietly
invalidates the next measurement.
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campus_pu.config import Settings  # noqa: E402
from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.knowledge import list_knowledge, wait_for_reindex  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402

BASE = "http://127.0.0.1:8099"
NOTICE_TITLE = "Verify upload picture notice"
NOTICE_TEXT = "The CSE322 laboratory registration code is CSE-LAB-441."


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  -- {detail}" if detail else ""))
    return ok


def make_picture(path: Path) -> bool:
    """A picture of a notice, with words in it.

    The words are drawn with a real font at a real size.  Pillow's
    built-in font is about eleven pixels tall, and a model asked to
    read that reports -- correctly -- that there is no text in the
    picture.
    """

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("  Pillow is not installed; the picture cannot be made.")
        return False

    def font(size: int):
        for candidate in (
            Path(r"C:\Windows\Fonts\arialbd.ttf"),
            Path(r"C:\Windows\Fonts\arial.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ):
            if candidate.exists():
                try:
                    return ImageFont.truetype(str(candidate), size)
                except OSError:
                    continue
        return ImageFont.load_default()

    image = Image.new("RGB", (1000, 420), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([10, 10, 990, 410], outline="black", width=5)
    draw.text((50, 50), "DEPARTMENT OF COMPUTER SCIENCE AND ENGINEERING",
              fill="black", font=font(34))
    draw.text((50, 120), "PRESIDENCY UNIVERSITY", fill="black", font=font(30))
    draw.text((50, 200), NOTICE_TEXT, fill="black", font=font(34))
    image.save(path, "PNG")
    return True


def upload(path: Path) -> dict:
    """Post the picture through the browser's door."""

    boundary = "----campus-pu-verify-upload"
    body = b""
    for name, value in (
        ("title", NOTICE_TITLE),
        ("source", "the notice on the laboratory door"),
    ):
        body += (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n"
        ).encode("utf-8")
    body += (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="notice.png"\r\n'
        "Content-Type: image/png\r\n\r\n"
    ).encode("utf-8")
    body += path.read_bytes()
    body += f"\r\n--{boundary}--\r\n".encode("utf-8")

    request = urllib.request.Request(
        f"{BASE}/knowledge/upload",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.loads(response.read().decode("utf-8"))


def purge() -> int:
    removed = 0
    for item in list_knowledge(Settings.from_env()):
        if item.title != NOTICE_TITLE:
            continue
        meta = item.path.with_name(item.path.name + ".meta.json")
        # The picture is named in the sidecar, so the sidecar has to be
        # read *before* it is deleted -- otherwise the picture is left
        # behind and the next run measures a corpus with a stray file in
        # it.
        original = ""
        if meta.exists():
            try:
                original = str(
                    json.loads(meta.read_text(encoding="utf-8")).get("original_file", "")
                )
            except (OSError, ValueError):
                original = ""
        if original:
            picture = item.path.parent / original
            if picture.exists():
                picture.unlink()
                removed += 1
        for path in (item.path, meta):
            if path.exists():
                path.unlink()
                removed += 1
    return removed


def main() -> int:
    settings = Settings.from_env()
    purge()

    picture = Path(settings.root) / "diagnostics" / "shots" / "_verify_notice.png"
    picture.parent.mkdir(parents=True, exist_ok=True)
    if not make_picture(picture):
        return 1

    print("\n-- uploading a picture through the door --")
    try:
        body = upload(picture)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:200]
        check("the picture is accepted", False, detail)
        return 1
    except (urllib.error.URLError, OSError) as error:
        check("the server is reachable", False, str(error))
        return 1

    item = body.get("item", {})
    check(
        "the door says the picture was read",
        "read" in str(body.get("message", "")).lower(),
        str(body.get("message", ""))[:120],
    )
    check(
        "the reading is a document, and it is the student's",
        item.get("kind") == "image" and item.get("authority") == "supplied",
        f"kind={item.get('kind')} authority={item.get('authority')}",
    )
    check(
        "the reading says what was read out of the picture",
        "picture" in str(item.get("notes", "")).lower(),
        str(item.get("notes"))[:120],
    )

    print("\n-- waiting for the index --")
    wait_for_reindex(300)

    print("\n-- is the reading in the index, and can it be found? --")
    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)

    # The check is on the *reading*, found by its own words.  It is
    # deliberately not a check on the code: a small vision model reads
    # the shape of the writing and gets most of it, but it does not get
    # every character right.  Two runs of the same picture produced
    # "CSE322 laboratory registration code is CSE-LAB-441" as
    # "CSSE-232 Laboratory Registration Code is CSSE-Lab-41" and as
    # "Deptment of Computer Science and Engineer Presidencity
    # University The CSSE-Lab-41 The CSSE-Lab-41".
    #
    # So a picture is a *way in* for a document the assistant can cite,
    # not a way of getting an exact string.  For a registration code
    # that has to be right, the student types it -- and the document
    # says which model read the picture, so nobody is misled about
    # where the text came from.
    reading_path = Path(str(item.get("path") or ""))
    reading_text = reading_path.read_text(encoding="utf-8") if reading_path.exists() else ""
    # The middle of the document is the reading itself: the first line
    # says which picture it came from, and the last says which model
    # read it.
    middle = [
        line
        for line in reading_text.splitlines()
        if line.strip() and not line.startswith("The text read from") and not line.startswith("(Read by")
    ]
    reading_body = " ".join(middle)

    # The query is built from the *distinctive* words of the reading.
    # A query made of common words -- "computer science engineering
    # university" -- is answered by the department's own pages, which is
    # the right answer to that question and the wrong test of this one.
    # What has to hold is that the reading is in the index and that it
    # can be found by the words that are only in it.
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]{5,}", reading_body)
    distinctive = next((t for t in tokens if any(c.isdigit() for c in t)), None)
    if distinctive is None:
        distinctive = tokens[0] if tokens else ""

    result = retriever.search(distinctive or "Presidency University")
    found = any(
        distinctive.lower() in " ".join(hit.chunk.text.lower().split())
        for hit in result.hits
    ) if distinctive else False
    check(
        "the reading is retrievable",
        found,
        f"{len(result.hits)} hits for {distinctive!r}",
    )
    check(
        "the reading names the model that read the picture",
        "read by" in reading_text.lower(),
        reading_text.strip().splitlines()[-1][:80] if reading_text.strip() else "",
    )

    print("\n-- cleaning up --")
    removed = purge()
    check("the test material is gone", removed >= 2, f"removed {removed} file(s)")
    if picture.exists():
        picture.unlink()

    return 0 if found else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
