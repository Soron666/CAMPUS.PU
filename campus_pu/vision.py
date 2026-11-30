"""Reading a picture.

A notice, a timetable or a result sheet photographed on a phone is a
document like any other, and the student wants to hand it over the way
they hand over a PDF.  The problem is that reading text out of a
picture is a different job from reading a document: it needs a model
that can see.

So this module does three things, in this order:

1. **ask a model that can see.**  Google's Gemini reads printed and
   Bangla text far better than anything else available, so the picture
   is sent to it and what it reads becomes the document's text.  It is
   the only model that reads pictures here: there is no local vision
   model any more.
2. **say what the picture is** if no model can see it.  The format, the
   size, the date the camera recorded, the place it was taken: that is
   not the text in the picture, and it is not offered as if it were.
3. **never pretend.**  If the text could not be read, the door says so
   and says what would fix it -- a Gemini API key.  A document that was
   copied in and cannot be read is worse than one that was refused,
   because the student cannot tell the difference between an answer and
   a silence.

The standard library cannot read a picture.  Pillow can -- it is
installed -- and it is used here for the metadata, and for nothing
else.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: What to ask a vision model.  The wording matters: a model asked to
#: "describe" an image writes a paragraph about it, and a model asked to
#: transcribe writes the text, which is what a document needs.
TRANSCRIBE_PROMPT = (
    "Transcribe every piece of text you can see in this image, exactly as "
    "it appears: headings, labels, table headings, every number, every "
    "date. Write it as plain lines of text, keeping the reading order. "
    "If the image contains no text at all, describe what it shows in one "
    "or two sentences."
)


@dataclass
class ImageReading:
    """What could be read out of a picture."""

    #: The text, which becomes the document.
    text: str = ""
    #: True when a model actually read the picture.
    read: bool = False
    #: What the picture is, whatever was read out of it.
    description: str = ""
    #: The model that did the reading, if one did.
    model: str = ""
    #: Why the text could not be read, if it could not.
    note: str = ""
    #: Anything the file itself carries.
    metadata: dict[str, Any] = field(default_factory=dict)


# ----------------------------------------------------------------------
# the model
# ----------------------------------------------------------------------


def describe_with_gemini(
    path: Path,
    api_key: str,
    model: str = "",
    timeout: float = 120.0,
) -> tuple[str, str]:
    """What Google's Gemini reads out of the picture.

    Gemini is the only model that reads pictures here.  It reads
    printed and Bangla text far better than the small local vision
    models did, which matters for a scanned notice.  Returns the text
    and a note.

    The models are tried in turn, exactly as the text path does: a key
    that may not use one model -- because it was retired, or because
    this key's tier has no capacity for it -- still gets its picture
    read by the next one.
    """

    from .llm.http_providers import (
        GEMINI_MODEL_FALLBACKS,
        _error_detail,
        _model_refused,
        _model_thinks,
        resolve_gemini_model,
    )

    mime = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".bmp": "image/bmp",
    }.get(Path(path).suffix.lower(), "image/png")
    encoded = base64.b64encode(Path(path).read_bytes()).decode("ascii")

    candidates: list[str] = []
    for name in [resolve_gemini_model(model), *GEMINI_MODEL_FALLBACKS]:
        if name not in candidates:
            candidates.append(name)

    def payload_for(name: str, thinking: bool) -> dict[str, Any]:
        generation: dict[str, Any] = {
            "temperature": 0.0,
            "maxOutputTokens": 4096,
        }
        # The thinking field is only sent to the models that understand
        # it; the flash-lite models answer a request carrying it with
        # "invalid argument".
        if thinking:
            generation["thinkingConfig"] = {"thinkingBudget": 0}
        return {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": TRANSCRIBE_PROMPT},
                        {"inline_data": {"mime_type": mime, "data": encoded}},
                    ],
                }
            ],
            "generationConfig": generation,
        }

    def send(name: str, payload: dict[str, Any]) -> tuple[str, int, str]:
        """The text read out of the picture, or the code and the reason."""

        request = urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{name}:generateContent",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            return "", error.code, _error_detail(error)
        except (urllib.error.URLError, OSError, ValueError) as error:
            return "", 0, f"Gemini could not be reached ({error})"
        parts: list[str] = []
        for candidate in data.get("candidates", []) or []:
            for part in candidate.get("content", {}).get("parts", []) or []:
                text = part.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())
        return "\n".join(parts), 0, ""

    last = ""
    for name in candidates:
        text, code, detail = send(name, payload_for(name, _model_thinks(name)))
        if code == 400:
            # The model refused the thinking field.  Ask again without it.
            text, code, detail = send(name, payload_for(name, False))
        if code == 0:
            return text, ""
        last = (
            f"Gemini could not read the picture (HTTP {code}: {detail})"
            if code
            else detail
        )
        if not _model_refused(last):
            return "", last
    return "", last


# ----------------------------------------------------------------------
# the file itself
# ----------------------------------------------------------------------


def image_metadata(path: Path) -> dict[str, Any]:
    """What the file says about itself.

    Pillow reads the size, the format and the EXIF block, and the EXIF
    block often carries the date the picture was taken and, sometimes,
    where it was taken.  None of that is the text in the picture, and it
    is never presented as if it were.
    """

    info: dict[str, Any] = {}
    try:
        from PIL import Image, ExifTags
    except ImportError:
        return {"note": "Pillow is not installed, so nothing was read from the file."}
    try:
        with Image.open(path) as image:
            info["format"] = image.format or path.suffix.lstrip(".").upper()
            info["width"] = image.width
            info["height"] = image.height
            info["mode"] = image.mode
            exif = image.getexif()
            if exif:
                tags = {}
                for key, value in exif.items():
                    name = ExifTags.TAGS.get(key, str(key))
                    if isinstance(value, bytes):
                        continue
                    tags[name] = str(value)[:120]
                if tags:
                    info["exif"] = tags
    except Exception as error:  # noqa: BLE001 - a broken file is reported
        info["error"] = str(error)[:200]
    return info


def describe_file(path: Path) -> str:
    """A sentence describing the file, for the case where it is all
    there is."""

    info = image_metadata(path)
    parts: list[str] = []
    if info.get("format"):
        parts.append(f"a {info['format']} picture")
    if info.get("width") and info.get("height"):
        parts.append(f"{info['width']} by {info['height']} pixels")
    exif = info.get("exif") or {}
    if exif.get("DateTime"):
        parts.append(f"taken on {exif['DateTime']}")
    if exif.get("Model"):
        parts.append(f"on a {exif['Model']}")
    if not parts:
        return f"an image file ({path.suffix.lstrip('.')})"
    return ", ".join(parts)


# ----------------------------------------------------------------------
# the whole job
# ----------------------------------------------------------------------


def read_image(path: Path, model: str = "") -> ImageReading:
    """Read what can be read out of a picture.

    Gemini is the only model that reads pictures, so the reading needs
    a Gemini API key.  Without one there is nothing to read with, and
    the reading says exactly that rather than pretending an empty
    answer is an answer.  ``model`` names the Gemini model to use; an
    empty value means the configured one.
    """

    path = Path(path)
    reading = ImageReading()
    reading.metadata = image_metadata(path)
    reading.description = describe_file(path)

    from .llm.http_providers import gemini_keys, resolve_gemini_model

    keys = gemini_keys()
    if not keys:
        reading.note = (
            "Reading a picture needs a Gemini API key (GEMINI_API_KEY). "
            "Without one there is no model that can see the page, so all "
            "that is written down is what the file says about itself -- "
            "and the text in the picture does not become a document the "
            "assistant can cite."
        )
        return reading

    chosen = resolve_gemini_model(model)
    text, problem = describe_with_gemini(path, keys[0], model=chosen)
    if problem:
        reading.note = problem
        return reading
    if not text.strip():
        reading.note = (
            f"{chosen} read the picture but found no text in it. "
            + reading.description
            + "."
        )
        return reading

    reading.text = text.strip()
    reading.read = True
    reading.model = chosen
    return reading
