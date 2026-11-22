"""Reading a picture.

A notice, a timetable or a result sheet photographed on a phone is a
document like any other, and the student wants to hand it over the way
they hand over a PDF.  The problem is that reading text out of a
picture is a different job from reading a document: it needs a model
that can see.

So this module does three things, in this order:

1. **ask a model that can see.**  If Ollama has a vision model
   installed -- ``moondream`` is the small one -- the picture is sent
   to it and what it reads becomes the document's text.
2. **say what the picture is** if no model can see it.  The format, the
   size, the date the camera recorded, the place it was taken: that is
   not the text in the picture, and it is not offered as if it were.
3. **never pretend.**  If the text could not be read, the door says so
   and says what would fix it.  A document that was copied in and
   cannot be read is worse than one that was refused, because the
   student cannot tell the difference between an answer and a silence.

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

#: The models that can see, best first for a CPU.  ``moondream`` is the
#: small one -- about 1.7 GB and it runs on a laptop -- and the rest are
#: here so that a machine that already has one of them uses it.
VISION_MODELS = (
    "moondream",
    "moondream:latest",
    "llama3.2-vision",
    "llava",
    "llava:latest",
    "minicpm-v",
    "bakllava",
    "granite3.2-vision",
)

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


def list_models(host: str = "http://127.0.0.1:11434", timeout: float = 5.0) -> list[str]:
    """The models Ollama has."""

    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError):
        return []
    return [str(entry.get("name", "")) for entry in body.get("models", [])]


def find_vision_model(host: str = "http://127.0.0.1:11434") -> str:
    """The installed model that can see, if there is one.

    The list of vision models is a list of *names*, and the names in
    Ollama are not standardised, so the list is matched in order of
    preference and a model that turns out not to support pictures is
    caught by the error the server returns.
    """

    installed = list_models(host)
    lowered = [name.lower() for name in installed]
    for wanted in VISION_MODELS:
        for name, low in zip(installed, lowered):
            if low == wanted or low.startswith(wanted.split(":")[0]):
                return name
    return ""


def describe_with_model(
    path: Path,
    model: str,
    host: str = "http://127.0.0.1:11434",
    timeout: float = 300.0,
) -> tuple[str, str]:
    """What the model reads out of the picture.

    Returns the text and a note.  A model that cannot see raises
    nothing: the caller decides what to do about it.
    """

    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    payload = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "user", "content": TRANSCRIBE_PROMPT, "images": [encoded]}
            ],
            "stream": False,
            "options": {"temperature": 0.0, "num_predict": 400},
            "keep_alive": "10m",
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{host}/api/chat", data=payload, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:200]
        return "", f"the model could not read the picture ({detail})"
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as error:
        return "", f"the model server could not be reached ({error})"
    text = str(body.get("message", {}).get("content", "")).strip()
    return text, ""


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


def read_image(
    path: Path,
    host: str = "http://127.0.0.1:11434",
    model: str = "",
) -> ImageReading:
    """Read what can be read out of a picture."""

    path = Path(path)
    reading = ImageReading()
    reading.metadata = image_metadata(path)
    reading.description = describe_file(path)

    chosen = model or find_vision_model(host)
    if not chosen:
        reading.note = (
            "No model on this machine can read a picture. Install one with "
            "'ollama pull moondream' -- about 1.7 GB -- and the text in "
            "the picture becomes a document the assistant can cite."
        )
        return reading

    text, problem = describe_with_model(path, chosen, host)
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
