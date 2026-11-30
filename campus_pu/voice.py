"""Megha's voice.

Windows ships a speech synthesiser.  It is free, it needs no key, no
package and no network, and it is the same engine the JARVIS assistant
uses as its last resort -- so this is a port of something that already
works, not a new idea.

The browser can also speak by itself, through the Web Speech API, and on
a machine that is not Windows that is the only voice there is.  The
server voice is offered as well because it is the one that is genuinely
*local*: Chrome may fetch a voice from the cloud, and CAMPUS.PU does not
make a promise it cannot keep on every machine.

Nothing here is required for the assistant to work.  If there is no
voice, the answer is still an answer, on screen, with its sources.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

#: The script that does the work.  It ships beside this module.
SCRIPT = Path(__file__).resolve().parent / "sapi_speak.ps1"

#: How long the synthesiser may take for one answer.  A long answer on
#: a slow machine is a slow answer, and the student is waiting for the
#: words as well as the text.
TIMEOUT_SECONDS = 90

#: The longest text worth speaking.  An answer that runs to several
#: thousand characters is a document, not a sentence to say out loud.
MAX_CHARACTERS = 4000


class VoiceUnavailable(RuntimeError):
    """There is no local voice on this machine."""


def local_voice_available() -> bool:
    """Is there a voice this process can use without anything installed?"""

    if platform.system() != "Windows":
        return False
    if shutil.which("powershell") is None:
        return False
    return SCRIPT.exists()


def _powershell() -> str:
    """The PowerShell to run.

    ``pwsh`` is preferred when it is there, because it is the one that
    still exists on a machine that has moved on from Windows PowerShell.
    """

    for name in ("pwsh", "powershell"):
        found = shutil.which(name)
        if found:
            return found
    raise VoiceUnavailable("PowerShell was not found on this machine.")


def list_voices() -> list[dict]:
    """The voices Windows has installed.

    The names are what ``SelectVoice`` expects, so a student can pick
    one and have it used.  An empty list means there is no voice, or the
    list could not be read -- both are answered the same way.
    """

    if not local_voice_available():
        return []

    script = (
        "Add-Type -AssemblyName System.Speech\n"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
        "$s.GetInstalledVoices() | ForEach-Object {\n"
        "  $v = $_.VoiceInfo\n"
        "  Write-Output ($v.Name + '|' + $v.Gender + '|' + $v.Culture.Name)\n"
        "}\n"
        "$s.Dispose()\n"
    )
    try:
        result = subprocess.run(
            [_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
        )
    except Exception:  # noqa: BLE001 - the caller is told "no voice"
        return []

    voices: list[dict] = []
    for line in (result.stdout or "").splitlines():
        parts = line.strip().split("|")
        if len(parts) < 3 or not parts[0]:
            continue
        voices.append(
            {"name": parts[0], "gender": parts[1], "language": parts[2]}
        )
    return voices


def synthesise(text: str, voice: str = "") -> bytes:
    """Speak the text, and return the wave file.

    An empty result means the voice could not be produced.  The caller
    falls back to the browser's own voice rather than failing the
    answer, because the answer has already been written.
    """

    text = (text or "").strip()
    if not text:
        return b""
    if not local_voice_available():
        raise VoiceUnavailable("there is no local voice on this machine.")

    text = text[:MAX_CHARACTERS]

    workdir = Path(tempfile.mkdtemp(prefix="campus-pu-voice-"))
    wav = workdir / "voice.wav"
    try:
        result = subprocess.run(
            [
                _powershell(),
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(SCRIPT),
                str(wav),
                text,
            ]
            + ([voice] if voice else []),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
        )
        if result.returncode == 0 and wav.exists() and wav.stat().st_size:
            return wav.read_bytes()
    except subprocess.TimeoutExpired:
        return b""
    except Exception:  # noqa: BLE001 - a missing voice is not a crash
        return b""
    finally:
        # The wave file is a temporary.  It is deleted rather than left
        # in the temp folder for ever.
        try:
            if wav.exists():
                os.unlink(wav)
            workdir.rmdir()
        except OSError:
            pass
    return b""


# ---------------------------------------------------------------------------
# what is worth saying out loud
# ---------------------------------------------------------------------------

#: The citation labels, removed before speaking: "[S1]" is a mark for the
#: eye, and "source one" in the middle of a sentence is noise.  The
#: citations stay on the screen.  The space in front of the label goes
#: with it, so removing one does not leave a hole in the sentence.
_CITATION = re.compile(r"[ \t]*\[\s*[A-Z]\d+\s*\]")

#: The markdown the answers are written in.
_MARKDOWN = re.compile(r"(\*\*|__|\*|_|`|~~|^\s*[-*]\s+|^\s*#+\s*)", re.MULTILINE)

#: A URL, which nobody wants read out.
_URL = re.compile(r"https?://\S+")

#: A table row, which reads as noise.
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$", re.MULTILINE)


def speech_text(answer: str) -> str:
    """What the voice should say for an answer written on screen.

    The answer is written for reading: it has citations, tables and
    markdown.  Read aloud, those are noise.  So they are taken out here
    -- and only here.  What the student reads is unchanged.
    """

    text = answer or ""
    text = _TABLE_ROW.sub("", text)
    text = _CITATION.sub("", text)
    text = _URL.sub("", text)
    text = _MARKDOWN.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def capability() -> dict:
    """What the interface needs to know about the voice."""

    available = local_voice_available()
    return {
        "available": available,
        "engine": "windows-system-speech" if available else "",
        "voices": list_voices() if available else [],
        "note": (
            "A local voice, free and offline, on this machine."
            if available
            else "No local voice here; the browser will speak the answer instead."
        ),
    }
