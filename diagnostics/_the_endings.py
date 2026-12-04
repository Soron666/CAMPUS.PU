import pathlib
for name in ("campus_pu/personal.py", "campus_pu/grounding/answerer.py"):
    raw = pathlib.Path(name).read_bytes()
    crlf = raw.count(b"\r\n")
    lf = raw.count(b"\n") - crlf
    print(f"{name}: {crlf} CRLF, {lf} LF")
