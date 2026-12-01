"""The Gemini key is moved once, before the model is chosen.

The service's own store no longer moves the key: that happens in
``create_app``, before the provider is picked, because the key is what
the provider is picked from.
"""

from __future__ import annotations

import pathlib

API = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\campus_pu\api\accounts.py"
)

EDITS: list[tuple[str, str]] = [
    (
        '''                try:
                    migrate_saved_key(
                        self.settings,
                        Path(self.settings.legacy_accounts_db).parent / "llm.json",
                        Path(self.settings.legacy_accounts_key),
                    )
                except Exception:  # noqa: BLE001
                    pass
''',
        '''''',
    ),
    (
        '''from ..llm_settings import migrate_saved_key
''',
        '''''',
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]]) -> bool:
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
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
    raise SystemExit(0 if patch(API, EDITS) else 1)
