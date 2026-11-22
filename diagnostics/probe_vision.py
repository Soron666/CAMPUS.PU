"""What does the vision model make of a notice picture?"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campus_pu import vision  # noqa: E402
from campus_pu.config import Settings  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

settings = Settings.from_env()
print("host:", settings.ollama_host)
print("models:", vision.list_models(settings.ollama_host))
print("vision model:", vision.find_vision_model(settings.ollama_host))

picture = Path(__file__).resolve().parent / "shots" / "_verify_notice.png"
if not picture.exists():
    from PIL import Image, ImageDraw, ImageFont

    picture.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (1000, 420), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([10, 10, 990, 410], outline="black", width=5)
    try:
        title = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 34)
        big = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 34)
    except OSError:
        title = big = ImageFont.load_default()
    draw.text((50, 50), "DEPARTMENT OF COMPUTER SCIENCE AND ENGINEERING",
              fill="black", font=title)
    draw.text((50, 120), "PRESIDENCY UNIVERSITY", fill="black", font=title)
    draw.text((50, 200),
              "The CSE322 laboratory registration code is CSE-LAB-441.",
              fill="black", font=big)
    image.save(picture, "PNG")

reading = vision.read_image(picture, host=settings.ollama_host)
print("\nread   :", reading.read)
print("model  :", reading.model)
print("note   :", reading.note)
print("text   :", reading.text[:600])
print("meta   :", {k: v for k, v in reading.metadata.items() if k != "exif"})
