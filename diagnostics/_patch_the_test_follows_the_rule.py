"""The note about a backend that failed is not a warning about the sources.

The rule changed: the reason a backend failed is kept **apart** from
the warnings about the sources, so that the interface can say it under
its own heading and not under "Check the sources".  One test looked for
it in the warnings, and that test follows the rule.

The file is LF, so it is patched with the bytes.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST = ROOT / "tests" / "test_supplied_fallback.py"

OLD = """        answer = assistant.ask("my class schedule", personal=context)
        self.assertFalse(answer.refused, answer.refusal_reason)
        self.assertIn("CSE403", answer.text)
        self.assertIn("backend failed", " ".join(answer.warnings))
"""

NEW = """        answer = assistant.ask("my class schedule", personal=context)
        self.assertFalse(answer.refused, answer.refusal_reason)
        self.assertIn("CSE403", answer.text)
        # The reason the backend failed is not a warning about the
        # sources: it is kept apart, so that the interface can say it
        # under its own heading.
        self.assertIn("backend failed", " ".join(answer.backend_notes))
        self.assertNotIn("backend failed", " ".join(answer.warnings))
"""


def main() -> None:
    data = TEST.read_bytes()
    old = OLD.encode("utf-8")
    new = NEW.encode("utf-8")
    if data.count(old) != 1:
        raise SystemExit("the piece to replace was found %d times" % data.count(old))
    TEST.write_bytes(data.replace(old, new))
    print("the test follows the rule")


if __name__ == "__main__":
    main()
