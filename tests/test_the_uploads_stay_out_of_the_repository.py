"""The uploads stay out of the repository.

The repository is public.  The student's uploads are their own files: a
marks sheet that carries the names and the marks of real students, an
exam routine, a viva notice, a presentation schedule, and a CV that
belongs to somebody else.  The student puts them into the corpus through
the app, and they are not kept in the repository -- and neither is
anything copied out of them.

Three things are guarded here:

  * **the built index** -- it holds the text of every document, uploads
    included, so it is a build output and not a source, and it is not
    tracked;
  * **the strings of the uploads** -- the guard holds their digests,
    because a guard that named them would put them straight back into
    the repository;
  * **the rows of a marks sheet** -- a row in the tree may only name one
    of the invented students the fixtures use.

Run:
    python run_tests.py
"""

from __future__ import annotations

import hashlib
import os
import re
import string
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: The official corpus: the university's own published pages.  They are
#: the project's data, and they carry the names of the university's
#: staff -- which is public, and which stays.
OFFICIAL = ("corpus/web/", "corpus/local/")

#: Each entry is the length of a string that came out of an upload and
#: the SHA-256 of that string.  The strings themselves are not here: a
#: guard that named them would put them back into the repository, and
#: the digests say the same thing without saying the thing.
FORBIDDEN = (
    (9, "72f7accda51019438a35e5e1d3291fdd44caafd8fc64b3dc42031951a38f4829"),
    (9, "ffff9eda20b9901683f3724a7c0aaa3ebb2287f6595a69645b365220534a5320"),
    (9, "4822f214d6525de34d38e8aff7f801f7262af32cceee966d4b7607ee05d205ba"),
    (22, "5495bd5ed35b5cb0cc41e6241ec05b09bd0f90efb1ba01399992e989a40c0c42"),
    (14, "e1e4b8a1db334ea1048a5aed3c01b6bb9e63faca05dcfab1cfbd81e0653f4f62"),
    (10, "2f13b99caefeac0a827af8b9619eb1be1da18bbed3e24c534159157b19e0c740"),
    (12, "d37361e91a5f2250c7ae00e7d4c4c07836bf1e05cd758b972afc8757e9a120c7"),
    (12, "f8075079606fb3412ce178e0f549f9b4cbd3cc6dbf151c39077c344755b4b7f4"),
    (14, "52aaaea60992b540de6fe4c94e51badc86f30b157d7f3f57293d93bf0bdca83f"),
    (9, "d8d0c6f0a56790844205e49b931d96e76bf6c99e8f4a70383748da5bed7f88a5"),
    (10, "b4fa784bb73437986112a65aeb2e50932b9867e1296fc1adaffead5382ec66d4"),
    (13, "db716b90aa18db41f4f7a31da7106eef184b72e3cb7622095c30c716c1b9e5b0"),
    (12, "1b17df3edabbe2d13b6a48cc58a5bd6d435e697ce3f764a4552cd1d7497eba5f"),
    (13, "a6ccb0425d9295005cc8402a9b6e4859e8e5a7b12c9b6359eaadd44ab2f2c4cf"),
    (6, "1e94715a35dad3b4510fbe46dccac1b97af75b9195cc310a564737c9476a2b15"),
    (6, "c7b5983333215d620056bd8302dcb027928a4a4baf5a925c58e1eb2f7c197f2b"),
    (6, "a9e925488c30dd3c373f77a25910c35ad8cecd2bc5e77ad25e8ed4394fa96b4f"),
    (6, "37559b6b92fcb21736a7639c6ac14716c7d00efd76f60d4f98ff5b798c5a57c0"),
    (6, "852523a030cc47180a74021fe10db030fadd39a3d7edf78e27d6d8186e3be57c"),
    (6, "7909f17b7fbd964b6a101b5547b48fc2dde491772a03f6f6743d039b85943cfc"),
    (6, "8b724a133a61b6f06bfc11f2c20f0d639a54f02e5e9f4f19bbcedfa8a10bc3d2"),
    (6, "8652cfbd28e031c95ca7eefe8e587745d948d1f4ae84c57c16c39f77598c6cc7"),
    (6, "66c654afe329540ec7124451ea6fe9f00719fac474e242a3095254ea68c62616"),
    (9, "d939fc639c0dc92699f73af83a3bf15bc1e93f8743c5c16dcde5cebd7e44d0cd"),
    (9, "b1d18df5e11f9536a609cb49530babcd5247503ffb2338bc6680f702b3b33dfd"),
    (9, "033411889c465b5cc6ce2ff1157f64ab7bb2727cc30d6268a82e1f21314c4d99"),
    (9, "4abd5ca2b6fcbe293ec472b194766bc83be49a6d5b350639eb349d41f41fdb47"),
    (9, "998a8ca97c8d2466335a8ed5a6b3989fdea6e91cbf3f499c5dc892e8b8ecbc1e"),
    (9, "d2aa39b0d1f0b7e0051112d231d8aa3545c6702fa84f2253a4fb7bf26255c3df"),
    (9, "ea403f373289921594e0a9d7543140b5e55a3ba8d3c2ea744582ca306ebd44a8"),
    (9, "fdf9941c571e042b08a4f17140d1518065eee7f319f8870b8a8d7d7d68732d71"),
    (9, "b2ef75d959564afb6baa5c2df488f17a49b1db74e14c1af924fea955d52f9b57"),
    (8, "5096b828c13ec71d876e76201944ec6cf756b718d4f3f817a9c4de44c08c58dd"),
    (8, "e279ad0bc757a734423d88200b8aeb60d94a5951a890f47a274645094459abbf"),
    (8, "e5b4c4438987f00fb4a12e63a74c886161c1666636a5e3df0de9d1aa501474ad"),
    (8, "5acb91b8966af3a50fd165e9b530c03749148be455982258f30b774ba5e841f2"),
)

#: The lengths the forbidden strings have.  A candidate of another
#: length cannot be one of them, so it is not hashed.
LENGTHS = {length for length, _digest in FORBIDDEN}

#: The students the fixtures use.  They are invented: no student of the
#: university has these ids, and no marks sheet names these people.
INVENTED_IDS = ("241000001", "241000002", "241000003")
INVENTED_NAMES = ("Rumana Haque", "Md. Imran Hossain", "Md. Sohan Islam")

#: A row of a marks sheet, and the id or the name it carries.  The
#: patterns are written with a space written as ``\s+`` so that the guard
#: does not match its own source.
ID_ROW = re.compile(r"\bId:\s*(\d{9,10})\b")
NAME_ROW = re.compile(r"Student\s+Name:\s*([^;\n]+)")

#: The files that are not text.
NOT_TEXT = (".png", ".jpg", ".jpeg", ".gif", ".npy", ".pyc", ".db", ".key")

#: The tree, read once: it is read by two of the tests, and it is large.
_TREE: list[tuple[str, str]] | None = None


def tracked_files() -> list[str]:
    """The files git keeps, as paths relative to the root."""

    out = subprocess.run(
        ["git", "ls-files"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return [line for line in out.stdout.splitlines() if line]


def is_official(rel: str) -> bool:
    """Whether the file is the university's own published pages."""

    return rel.startswith(OFFICIAL)


def is_binary(raw: bytes) -> bool:
    """Whether the file is binary: a file with a zero byte in it is."""

    return b"\x00" in raw[:8192]


def the_tree() -> list[tuple[str, str]]:
    """The text of every tracked file that is not the official corpus."""

    global _TREE
    if _TREE is not None:
        return _TREE

    pairs = []
    for rel in tracked_files():
        if is_official(rel):
            continue
        path = ROOT / rel
        if rel.lower().endswith(NOT_TEXT) or not path.is_file():
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if is_binary(raw):
            continue
        text = raw.decode("utf-8-sig", errors="replace")
        if text.strip():
            pairs.append((rel, text))
    _TREE = pairs
    return pairs


def candidates(line: str):
    """The runs of words in a line that could be a forbidden string.

    A name is written as words, so the run is the words put back
    together.  Each run is offered twice: as it stands, and with the
    punctuation taken off the ends -- because an id at the end of a
    sentence carries a full stop that is not part of it.

    The tree is large, so the length of a run is worked out by adding
    up the lengths of its words rather than by building the run: a run
    is only built when its length is one the forbidden strings have.
    """

    words = line.split()
    if not words:
        return

    # The first word of a forbidden string is short, and it either holds
    # a digit or it is a word like "Md." or "Room:".  A run that starts
    # with anything else cannot be one of them.
    starts = [
        index
        for index, word in enumerate(words)
        if len(word) <= 9
        and (word[0].isdigit() or word.startswith(("Md", "Mid", "Exam", "Room", "room")))
    ]
    if not starts:
        return

    bare = [word.strip(string.punctuation) for word in words]
    for start in starts:
        raw_length = 0
        bare_length = 0
        for count in range(1, 4):
            end = start + count
            if end > len(words):
                break
            raw_length += len(words[end - 1]) + 1
            bare_length += len(bare[end - 1]) + 1
            if raw_length in LENGTHS:
                yield " ".join(words[start:end])
            if bare_length in LENGTHS:
                trimmed = " ".join(bare[start:end])
                if trimmed != " ".join(words[start:end]):
                    yield trimmed


def digests() -> set[str]:
    return {digest for _length, digest in FORBIDDEN}


@unittest.skipUnless((ROOT / ".git").exists(), "not a git checkout")
class TestTheUploadsStayOutOfTheRepository(unittest.TestCase):
    """Nothing of the student's uploads is in the tree."""

    @unittest.skipUnless((ROOT / ".git").exists(), "not a git checkout")
    def test_the_built_index_is_not_tracked(self):
        """The index holds the text of every document, so it is not tracked.

        It is made by ``python -m campus_pu ingest`` and made again
        whenever the corpus changes: a build output, not a source.
        """

        tracked = tracked_files()
        self.assertEqual(
            [rel for rel in tracked if rel.startswith("index/")],
            [],
            "the built index is tracked and it holds the text of the uploads",
        )

    @unittest.skipUnless((ROOT / ".git").exists(), "not a git checkout")
    def test_the_built_index_is_ignored(self):
        """And it says so, so it is never added by accident."""

        ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("index/", ignored)

    def test_no_tracked_file_carries_a_string_of_an_upload(self):
        """Not one of them, in any file, in any form.

        The strings are held as digests, so the guard does not put back
        the thing it is guarding against.
        """

        wanted = digests()
        found = []
        for rel, text in the_tree():
            for number, line in enumerate(text.splitlines(), 1):
                for candidate in candidates(line):
                    digest = hashlib.sha256(candidate.encode("utf-8")).hexdigest()
                    if digest in wanted:
                        found.append("%s:%d" % (rel, number))
        self.assertEqual(
            found,
            [],
            "these lines carry something that came out of an upload: %s"
            % ", ".join(found[:10]),
        )

    def test_no_row_of_a_marks_sheet_names_a_real_student(self):
        """A row in the tree may only name one of the invented students."""

        wrong = []
        for rel, text in the_tree():
            for number, line in enumerate(text.splitlines(), 1):
                for match in ID_ROW.finditer(line):
                    if match.group(1) not in INVENTED_IDS:
                        wrong.append("%s:%d" % (rel, number))
                for match in NAME_ROW.finditer(line):
                    name = match.group(1).strip().strip("\"' ")
                    if name not in INVENTED_NAMES:
                        wrong.append("%s:%d" % (rel, number))
        self.assertEqual(
            wrong,
            [],
            "these lines carry a row of somebody's marks sheet: %s"
            % ", ".join(wrong[:10]),
        )

    def test_the_corpora_of_the_student_are_not_in_the_tree(self):
        """The uploads themselves are the student's, and they are not here."""

        tracked = tracked_files()
        self.assertEqual(
            [rel for rel in tracked if rel.startswith("corpus/manual/")],
            [],
            "the student's own uploads are tracked",
        )


if __name__ == "__main__":
    unittest.main()
