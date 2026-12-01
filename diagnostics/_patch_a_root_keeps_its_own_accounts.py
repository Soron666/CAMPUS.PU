"""A copy that is told where it lives keeps everything of its own.

``--root`` means "this installation has its own corpus, its own index
and its own account" -- a separate installation, with nothing to bring
across.  Without it, the accounts live in the one place on the machine
that every copy shares, so a connection the student made once is a
connection they keep.
"""

from __future__ import annotations

import pathlib

CONFIG = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\campus_pu\config.py"
)

EDITS: list[tuple[str, str]] = [
    (
        '''        root = _env("root")
        if root:
            settings.root = Path(root).resolve()
            settings.corpus_dir = settings.root / "corpus"
            settings.index_dir = settings.root / "index"
            settings.cache_dir = settings.root / ".cache"
            settings.legacy_accounts_db = settings.root / "data" / "accounts.db"
            settings.legacy_accounts_key = settings.root / "data" / "master.key"
''',
        '''        root = _env("root")
        if root:
            settings.root = Path(root).resolve()
            settings.corpus_dir = settings.root / "corpus"
            settings.index_dir = settings.root / "index"
            settings.cache_dir = settings.root / ".cache"
            # A copy that is told where it lives keeps everything of its
            # own -- the accounts as well -- so it is a separate
            # installation and there is nothing to bring across.
            settings.accounts_db = settings.root / "data" / "accounts.db"
            settings.accounts_key = settings.root / "data" / "master.key"
            settings.legacy_accounts_db = settings.root / "data" / "accounts.db"
            settings.legacy_accounts_key = settings.root / "data" / "master.key"
''',
    ),
    (
        '''                settings.cache_dir = settings.root / ".cache"
                settings.legacy_accounts_db = settings.root / "data" / "accounts.db"
                settings.legacy_accounts_key = settings.root / "data" / "master.key"
                continue
''',
        '''                settings.cache_dir = settings.root / ".cache"
                settings.accounts_db = settings.root / "data" / "accounts.db"
                settings.accounts_key = settings.root / "data" / "master.key"
                settings.legacy_accounts_db = settings.root / "data" / "accounts.db"
                settings.legacy_accounts_key = settings.root / "data" / "master.key"
                continue
''',
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if marker in text:
        print(f"{path.name}: already patched")
        return True
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if patch(CONFIG, EDITS, "A copy that is told where it lives") else 1)
