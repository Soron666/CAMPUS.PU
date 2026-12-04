import pathlib, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
from campus_pu.retrieval.hybrid import tokenize, content_tokens, _coverage
print("tokens of 'my marks 403 CSE403':", tokenize("my marks 403 CSE403"))
print("content of 'my marks 403':", content_tokens("my marks 403"))
print("content of 'my marks 403 CSE403':", content_tokens("my marks 403 CSE403"))
print("tokens of 'CSE403-17 Evaluations No.: 9; Id: 241000001':", tokenize("CSE403-17 Evaluations No.: 9; Id: 241000001"))
