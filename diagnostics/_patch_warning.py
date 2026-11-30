"""Say the right thing about why the record was quoted.

The fallback said "the model backend failed" even when the model had
merely asked a question back.  The student is owed the truth: the
backend failed is a different thing from the model asking a question,
and only one of them is anybody's fault.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
TARGET = ROOT / "campus_pu" / "grounding" / "answerer.py"

OLD_SIG = '''    def _record_fallback(
        self, prepared: PreparedAnswer, error: str = ""
    ) -> Answer | None:'''

NEW_SIG = '''    def _record_fallback(
        self, prepared: PreparedAnswer, error: str = "", note: str = ""
    ) -> Answer | None:'''

OLD_WARN = '''            warnings=[
                "The model backend failed, so your own record is quoted "
                "instead of an answer written from it."
            ]
            + ([f"The model backend failed: {error}"] if error else []),'''

NEW_WARN = '''            warnings=[
                note
                or (
                    "The model backend failed, so your own record is quoted "
                    "instead of an answer written from it."
                )
            ]
            + ([f"The model backend failed: {error}"] if error else []),'''

OLD_SERVICE = '''                if prepared.service_question:
                    service = self._record_fallback(prepared)
                    if service is not None:
                        service.warnings.append(
                            "The model did not answer, so the messages of your "
                            "own service are quoted instead."
                        )
                        return service'''

NEW_SERVICE = '''                if prepared.service_question:
                    service = self._record_fallback(
                        prepared,
                        note=(
                            "The model asked a question back instead of "
                            "answering, so the messages of your own service are "
                            "quoted instead."
                        ),
                    )
                    if service is not None:
                        return service'''


def main() -> int:
    text = TARGET.read_text(encoding="utf-8")
    if "note: str = \"\"" in text:
        print("already patched")
        return 0
    for old, new in ((OLD_SIG, NEW_SIG), (OLD_WARN, NEW_WARN), (OLD_SERVICE, NEW_SERVICE)):
        if old not in text:
            print("NOT FOUND:", old.splitlines()[0][:70])
            return 1
        text = text.replace(old, new, 1)
    TARGET.write_text(text, encoding="utf-8")
    print("patched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
