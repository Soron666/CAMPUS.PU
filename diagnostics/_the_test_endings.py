import pathlib
for name in ("tests/test_supplied_fallback.py", "tests/test_a_file_that_arrives.py", "tests/test_personal.py", "tests/test_a_number_is_a_course.py"):
    raw = pathlib.Path(name).read_bytes()
    crlf = raw.count(b"\r\n")
    lf = raw.count(b"\n") - crlf
    print(f"{name}: {crlf} CRLF, {lf} LF")
