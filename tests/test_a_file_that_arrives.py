"""A file that arrives in a group is kept, and it is kept as what it is.

Three faults, each of them invisible from the outside, and each of them
enough to lose a file:

1. **A file inside a wrapper was not seen at all.**  A document with a
   caption, a message that disappears, an edited message: the file is one
   layer down.  The bridge looked at the top layer only, so such a
   message arrived with no words and no file -- and was dropped before
   anything was written down.

2. **A file without a name of its own was written without a type.**  The
   extension was asked of the mime type with the function that asks a
   file name, and "application/pdf" has no dot in it and no extension at
   all.  So every unnamed file was written with no extension, and the
   reader -- which works out what a file is from its extension -- read a
   photograph as if it were a page of text.  That noise was then saved
   into the corpus as the student's own material.

3. **A voice note was read as text.**  Reading a sound as text does not
   produce text: it produces noise.

The bridge's own functions are run by node here, the way the page's own
functions are run in the note test, so the test fails when the bridge's
behaviour changes and not only when this file changes.

Run:
    python run_tests.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from campus_pu.config import Settings

BRIDGE = (
    Path(__file__).resolve().parents[1]
    / "campus_pu"
    / "whatsapp_bridge"
    / "bridge.js"
)

#: The script that reads the bridge's own functions out of bridge.js and
#: runs them.  It is the same shape as the one the note test uses for the
#: page: the functions are taken from the file, not copied here.
RUNNER = r"""
const fs = require('fs');
const path = require('path');
const src = fs.readFileSync(process.argv[2], 'utf8');

function grabFn(name) {
  const s = src.indexOf('function ' + name + '(');
  if (s < 0) throw new Error('the function ' + name + ' is not there');
  let d = 0;
  let i = src.indexOf('{', s);
  for (; i < src.length; i++) {
    if (src[i] === '{') d++;
    else if (src[i] === '}') { d--; if (!d) break; }
  }
  return src.slice(s, i + 1);
}

function grabConst(name) {
  const s = src.indexOf('const ' + name + ' = ');
  if (s < 0) throw new Error('the constant ' + name + ' is not there');
  let d = 0;
  for (let i = s; i < src.length; i++) {
    const c = src[i];
    if (c === '(' || c === '[' || c === '{') d++;
    else if (c === ')' || c === ']' || c === '}') d--;
    else if (c === ';' && d <= 0) return src.slice(s, i + 1);
  }
  throw new Error('the constant ' + name + ' has no end');
}

const MEDIA_DIR = process.argv[4] || '';
const downloadedFiles = new Map();
"""


class TestTheBridgeSeesTheFile(unittest.TestCase):
    """The bridge finds the file a message carries, and names it."""

    def _run(self, cases: list[dict]) -> list[dict]:
        """Ask the bridge's own functions about these messages."""

        if not shutil.which("node"):
            self.skipTest("node is not on this machine")

        folder = Path(tempfile.mkdtemp(prefix="campus-pu-bridge-"))
        script = folder / "bridge_check.js"
        # The constants and the functions are taken out of the bridge
        # itself, so the test is about the bridge and not about a copy.
        text = RUNNER
        for name in ("KNOWN_EXTENSIONS", "MIME_EXTENSIONS", "WRAPPED_BODIES"):
            text += self._grab_const(name) + "\n"
        for name in (
            "bodyOf",
            "rawMediaOf",
            "mediaOf",
            "messageId",
            "extensionFor",
            "safeFileName",
        ):
            text += self._grab_fn(name) + "\n"
        text += (
            "const cases = JSON.parse(process.argv[3]);\n"
            "process.stdout.write(JSON.stringify(cases.map(function (c) {\n"
            "  const media = mediaOf(c.message);\n"
            "  return {\n"
            "    media: media,\n"
            "    name: safeFileName(\n"
            "      media ? media.fileName : '',\n"
            "      media ? media.mimetype : '',\n"
            "      c.message\n"
            "    ),\n"
            "  };\n"
            "})));\n"
        )
        script.write_text(text, encoding="utf-8")
        try:
            result = subprocess.run(
                [
                    "node",
                    str(script),
                    str(BRIDGE),
                    json.dumps(cases),
                    str(folder),
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        if result.returncode != 0:
            self.fail(f"the bridge's functions did not run: {result.stderr}")
        return json.loads(result.stdout)

    def _grab_fn(self, name: str) -> str:
        source = BRIDGE.read_text(encoding="utf-8")
        start = source.index(f"function {name}(")
        depth = 0
        index = source.index("{", start)
        for position in range(index, len(source)):
            if source[position] == "{":
                depth += 1
            elif source[position] == "}":
                depth -= 1
                if depth == 0:
                    return source[start : position + 1]
        raise AssertionError(f"the function {name} has no end")

    def _grab_const(self, name: str) -> str:
        source = BRIDGE.read_text(encoding="utf-8")
        start = source.index(f"const {name} = ")
        depth = 0
        for position in range(start, len(source)):
            char = source[position]
            if char in "([{":
                depth += 1
            elif char in ")]}":
                depth -= 1
            elif char == ";" and depth <= 0:
                return source[start : position + 1]
        raise AssertionError(f"the constant {name} has no end")

    def test_a_document_with_a_caption_is_found(self):
        """A document posted with a caption is inside a wrapper."""

        message = {
            "key": {"id": "3EB0CB5B0098176391E68B"},
            "message": {
                "documentWithCaptionMessage": {
                    "message": {
                        "documentMessage": {
                            "fileName": "CSE403 updated marks till mid.pdf",
                            "mimetype": "application/pdf",
                            "fileLength": 20481,
                            "mediaKey": "abc",
                            "directPath": "/v/t62",
                        }
                    }
                }
            },
        }
        found = self._run([{"message": message}])[0]
        self.assertIsNotNone(found["media"], "the document was not seen at all")
        self.assertEqual(found["media"]["kind"], "document")
        self.assertEqual(found["media"]["fileName"], "CSE403 updated marks till mid.pdf")
        self.assertEqual(found["media"]["length"], 20481)

    def test_a_plain_document_is_found(self):
        message = {
            "key": {"id": "3EB0CB5B0098176391E68B"},
            "message": {
                "documentMessage": {
                    "fileName": "CSE403 marks till mid.pdf",
                    "mimetype": "application/pdf",
                    "fileLength": 20481,
                }
            },
        }
        found = self._run([{"message": message}])[0]
        self.assertIsNotNone(found["media"])
        self.assertEqual(found["media"]["kind"], "document")

    def test_a_file_that_arrives_in_an_album_is_found(self):
        """An album's picture arrives inside `associatedChildMessage`."""

        message = {
            "key": {"id": "AC76271F5C30C1B36D9DE7876951CCD6"},
            "message": {
                "associatedChildMessage": {
                    "message": {
                        "imageMessage": {
                            "mimetype": "image/jpeg",
                            "fileLength": 106511,
                        }
                    }
                }
            },
        }
        found = self._run([{"message": message}])[0]
        self.assertIsNotNone(found["media"], "the picture in the album was not seen")
        self.assertEqual(found["media"]["kind"], "image")

    def test_a_file_keeps_the_name_it_was_sent_with(self):
        message = {
            "key": {"id": "3EB0CB5B0098176391E68B"},
            "message": {
                "documentMessage": {
                    "fileName": "CSE403 updated marks till mid.pdf",
                    "mimetype": "application/pdf",
                }
            },
        }
        found = self._run([{"message": message}])[0]
        self.assertEqual(
            found["name"],
            "CSE403 updated marks till mid.pdf",
            "the name the teacher gave the file was lost",
        )

    def test_a_file_with_no_name_of_its_own_keeps_its_type(self):
        """A file with no name is still a PDF on disk."""

        message = {
            "key": {"id": "3EB0CB5B0098176391E68B"},
            "message": {
                "documentMessage": {
                    "fileName": "",
                    "mimetype": "application/pdf",
                }
            },
        }
        found = self._run([{"message": message}])[0]
        self.assertTrue(
            found["name"].endswith(".pdf"),
            f"the file was written as {found['name']!r}, which says nothing about what it is",
        )

    def test_a_voice_note_is_written_as_a_voice_note(self):
        message = {
            "key": {"id": "A5B6FE5FE8EA17AC0BB2AFD0E3F3445E"},
            "message": {
                "audioMessage": {"mimetype": "audio/ogg; codecs=opus"},
            },
        }
        found = self._run([{"message": message}])[0]
        self.assertTrue(
            found["name"].endswith(".ogg"),
            f"the voice note was written as {found['name']!r}",
        )

    def test_a_picture_is_written_as_a_picture(self):
        message = {
            "key": {"id": "AC76271F5C30C1B36D9DE7876951CCD6"},
            "message": {"imageMessage": {"mimetype": "image/jpeg"}},
        }
        found = self._run([{"message": message}])[0]
        self.assertTrue(found["name"].endswith(".jpg"), found["name"])


class TestTheReaderKnowsTheType(unittest.TestCase):
    """The reader knows what a file is, and does not read a sound as text."""

    def test_a_voice_note_is_a_voice_note(self):
        from campus_pu.integrations import media as media_api

        self.assertEqual(media_api.media_kind("note.ogg"), "audio")
        self.assertEqual(media_api.media_kind("clip.mp4"), "video")
        self.assertEqual(media_api.media_kind("clip.mkv"), "video")

    def test_a_file_with_no_name_is_told_by_its_type(self):
        from campus_pu.integrations import media as media_api

        self.assertEqual(media_api.media_kind("marks", "application/pdf"), "pdf")
        self.assertEqual(media_api.media_kind("photo", "image/jpeg"), "image")
        self.assertEqual(media_api.media_kind("note", "audio/ogg; codecs=opus"), "audio")

    def test_a_voice_note_is_not_read_as_text(self):
        """Reading a sound as text produces noise, not text."""

        from campus_pu.integrations import media as media_api

        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "voice.ogg"
            path.write_bytes(b"OggS\x00\x02\x00\x00\x00" + bytes(range(256)) * 4)
            document = media_api.read_media(path)
        self.assertEqual(document.kind, "audio")
        self.assertEqual((document.text or "").strip(), "")
        self.assertIn("voice note", (document.note or "").lower())

    def test_the_safe_name_keeps_the_extension_of_the_type(self):
        """A mime type is not a file name, and it has no extension in it."""

        from campus_pu.integrations import media as media_api

        self.assertEqual(
            media_api.media_file_name("marks", media_type="application/pdf"), "marks.pdf"
        )
        self.assertEqual(
            media_api.media_file_name("photo", media_type="image/jpeg"), "photo.jpg"
        )
        self.assertEqual(
            media_api.media_file_name("note", media_type="audio/ogg"), "note.ogg"
        )

    def test_the_type_is_taken_from_the_log_when_the_name_says_nothing(self):
        """The bridge was told the type; the reader uses what it was told."""

        from campus_pu import media_memory
        from campus_pu.integrations import media as media_api

        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / "marks").write_bytes(b"%PDF-1.4 not really a pdf")
            document = media_api.read_media(
                folder / "marks", media_type="application/pdf"
            )
        self.assertEqual(document.kind, "pdf")
        self.assertTrue(callable(media_memory.remember_arrived))


class TestTheFileIsReadAsWhatItIs(unittest.TestCase):
    """A file that arrives is read with the reader that fits it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.media = self.root / "media"
        self.media.mkdir(parents=True, exist_ok=True)
        self.settings = Settings.from_env(
            root=self.root,
            corpus_dir=self.root / "corpus",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_voice_note_is_not_saved_into_the_corpus(self):
        """Noise must not become the student's own material."""

        from campus_pu import media_memory
        from campus_pu.knowledge import manual_dir

        (self.media / "voice.ogg").write_bytes(
            b"OggS\x00\x02\x00\x00\x00" + bytes(range(256)) * 8
        )
        results = media_memory.remember_arrived(self.settings, self.media)
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0].get("read"))
        documents = manual_dir(self.settings) / "documents"
        saved = list(documents.glob("whatsapp-media-*.md")) if documents.is_dir() else []
        self.assertEqual(saved, [], "a voice note was saved into the corpus as text")
