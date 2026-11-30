"""Every module must be able to import what it names.

The package's own modules sit directly in ``campus_pu``, so a
``from .. import`` in one of them reaches *past* the top of the package
and raises an ImportError at the moment the line is reached -- which, in
a place that catches every exception, is a bug that never shows itself.

Two such lines existed, both in ``personal.py``: ``from ..commands
import Records`` and ``from ..commands import notices``.  They were
inside a ``try`` that swallowed every exception, so the commands that
depend on them -- the student's own classrooms, their WhatsApp groups,
their credit hours -- silently answered with nothing at all, and the
announcements said "I have nothing of yours yet" about an account with
everything connected.

The rule is checked here so that it cannot happen again, and the
resolver is exercised so that a broken import is caught by a test
rather than by a student wondering why their own record is empty.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "campus_pu"


class TestRelativeImports(unittest.TestCase):
    """No module may reach past the top of the package."""

    def test_no_module_reaches_past_the_top_of_the_package(self):
        offenders: list[str] = []
        for path in sorted(PACKAGE.rglob("*.py")):
            if path.name == "__init__.py":
                continue
            # How deep the module sits.  A module directly in the
            # package may use one dot; a module one folder down may
            # use two.
            depth = len(path.relative_to(PACKAGE).parts) - 1
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level > depth + 1:
                    offenders.append(
                        f"{path.relative_to(ROOT)}:{node.lineno} (level {node.level})"
                    )
        self.assertEqual(offenders, [])

    def test_the_package_imports_cleanly(self):
        """Every module of the package can be imported on its own."""

        import importlib

        for path in sorted(PACKAGE.rglob("*.py")):
            if path.name == "__init__.py":
                continue
            module = ".".join(path.relative_to(ROOT).with_suffix("").parts)
            with self.subTest(module=module):
                importlib.import_module(module)


class TestTheResolver(unittest.TestCase):
    """The resolver's own record must be readable."""

    def _resolver(self):
        import tempfile

        from campus_pu.accounts import AccountStore
        from campus_pu.personal import PersonalResolver

        folder = Path(tempfile.mkdtemp())
        store = AccountStore(folder / "accounts.db", master_key=folder / "master.key")
        user = store.create_user(
            name="Import Check", email="import-check@pu.edu.bd", password="hunter2hunter2"
        )
        return PersonalResolver(account_store=store, user=user)

    def test_the_commands_can_see_the_records(self):
        resolver = self._resolver()
        records = resolver.command_records()
        self.assertIsNotNone(records)
        self.assertIsInstance(records.unread_sources, list)

    def test_the_notices_can_be_computed(self):
        resolver = self._resolver()
        found = resolver.notices()
        self.assertIsInstance(found, list)


if __name__ == "__main__":
    unittest.main()
