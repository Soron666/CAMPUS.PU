"""Look at what the probe page actually contains."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
text = (ROOT / "diagnostics" / "_pupa_probe.html").read_text(encoding="utf-8")

print("length:", len(text))
print("has pupa-torso:", "pupa-torso" in text)
print("has id=cat:", 'id="cat"' in text)
print("has pupa-cloth-coat:", "pupa-cloth-coat" in text)

i = text.find('id="cat"')
print("--- around id=cat ---")
print(repr(text[i - 60:i + 240]))

j = text.find("querySelector")
print("--- around querySelector ---")
print(repr(text[j - 120:j + 200]))
