import io, re, pathlib
p = pathlib.Path("campus_pu/grounding/answerer.py")
text = p.read_text(encoding="utf-8")
old = "            signed_out=prepared.signed_out,\n"
new = "            signed_out=prepared.signed_out,\n            web_remembered=prepared.web_remembered,\n"
count = text.count(old)
text = text.replace(old, new)
p.write_text(text, encoding="utf-8", newline="")
print("replaced", count)
