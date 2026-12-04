import pathlib
raw = pathlib.Path("AGENTS.md").read_bytes()
crlf = raw.count(b"\r\n")
print("AGENTS.md:", crlf, "CRLF,", raw.count(b"\n") - crlf, "LF")
