"""The bundle excludes runtime state and every .env-style file."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from scripts import package


class TestPackagePrivacy(unittest.TestCase):
    def test_private_files_and_runtime_directories_never_enter_the_zip(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source"
            source.mkdir()
            output = root / "bundle.zip"
            (source / "keep.txt").write_text("public source", encoding="utf-8")
            for name in (".env", ".env.local", ".ENVrc", "master.key", "accounts.db"):
                (source / name).write_text("private", encoding="utf-8")
            for dirname in (".venv", ".venv-old-broken", "node_modules", "data", "index"):
                nested = source / dirname
                nested.mkdir()
                (nested / "private.txt").write_text("private", encoding="utf-8")
            manual = source / "corpus" / "manual"
            manual.mkdir(parents=True)
            (manual / "private-record.md").write_text("private", encoding="utf-8")

            with (
                mock.patch.object(package, "SRC", source),
                mock.patch.object(package, "OUT", output),
                mock.patch.object(package, "PROPOSAL", root / "missing-proposal.pdf"),
            ):
                self.assertEqual(package.main(), 0)

            with zipfile.ZipFile(output) as archive:
                names = archive.namelist()

        self.assertIn("CAMPUS.PU/keep.txt", names)
        lowered = [name.casefold() for name in names]
        self.assertFalse(any(Path(name).name.startswith(".env") for name in lowered), names)
        self.assertFalse(any(Path(name).name in {"master.key", "accounts.db"} for name in lowered), names)
        self.assertFalse(any(any(part == "index" for part in Path(name).parts) for name in lowered), names)
        self.assertFalse(any(name.startswith("campus.pu/corpus/manual/") for name in lowered), names)
        self.assertFalse(any(any(part.startswith(".venv") or part in {"node_modules", "data", "index"} for part in Path(name).parts) for name in lowered), names)
        self.assertFalse(any(name.startswith("campus.pu/corpus/manual/") for name in lowered), names)


if __name__ == "__main__":
    unittest.main()
