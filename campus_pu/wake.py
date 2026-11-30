"""The wake word.

This is the detector the JARVIS assistant uses: ``openwakeword``, a small
local model that listens for a phrase in a stream of microphone frames.
No network after the model is downloaded once, no key, no account.

The browser cannot run it -- a page cannot keep a model in memory and
listen properly -- so the microphone is streamed to the machine in small
frames and the machine decides.  The browser is told when the phrase was
heard, and only then does it open speech recognition for the question.

The phrase is **"Hey Jarvis"**, the phrase the JARVIS assistant answers
to.  It is the pretrained phrase that ships with the detector; a
different phrase needs a different model, and a model is a trained
artefact rather than a setting.

Nothing here is required.  Without the package the answer is "there is
no wake word on this machine", and the student presses the button.
"""

from __future__ import annotations

import importlib.util
import pathlib
from typing import Any

#: The phrase the detector listens for.
PHRASE = "Hey Jarvis"

#: The pretrained model that hears it.
MODEL = "hey_jarvis"

#: The score above which a frame counts as the phrase.
DEFAULT_THRESHOLD = 0.5

#: The detector's own rate, and the frame it wants.
SAMPLE_RATE = 16000
FRAME_SAMPLES = 1280


def available() -> bool:
    """Is the detector installed?"""

    return importlib.util.find_spec("openwakeword") is not None


def is_ready() -> bool:
    """Is the model on disk?

    The package ships the code but not the model: the model is a few
    megabytes and is fetched the first time the wake word is armed.
    """

    if not available():
        return False
    try:
        import openwakeword

        models = pathlib.Path(openwakeword.__file__).parent / "resources" / "models"
        return any(models.glob(f"{MODEL}*.onnx")) or any(models.glob(f"{MODEL}*.tflite"))
    except Exception:  # noqa: BLE001 - "not ready" is the honest answer
        return False


def download_models() -> tuple[bool, str]:
    """Fetch the model.  This is the one time the wake word needs the net.

    It is the same bargain as pulling a language model: one download,
    and then it runs on the machine with nothing else.
    """

    if not available():
        return False, "The wake-word detector is not installed on this machine."
    try:
        import openwakeword.utils as utils

        try:
            utils.download_models([MODEL])
        except TypeError:
            utils.download_models()  # an older signature downloads the default set
    except Exception as error:  # noqa: BLE001 - reported to the student
        return False, f"The wake-word model could not be downloaded: {error}"
    if is_ready():
        return True, "The wake-word model is ready."
    return False, "The wake-word model was downloaded but could not be loaded."


def capability() -> dict:
    """What the interface needs to know about the wake word."""

    ready = available()
    return {
        "available": ready,
        "phrase": PHRASE,
        "model": MODEL,
        "sample_rate": SAMPLE_RATE,
        "note": (
            "A local detector, listening for the phrase on this machine. "
            "The model is downloaded once, the first time it is armed."
            if ready
            else "No wake-word detector is installed here; use the button instead."
        ),
    }


class WakeDetector:
    """The detector, and the frames it has been fed.

    The frames arrive from the browser as little-endian signed 16-bit
    samples at 16 kHz.  The detector wants them in chunks of 1280, so
    they are buffered and the remainder is kept for the next frame.
    """

    def __init__(self, threshold: float = DEFAULT_THRESHOLD) -> None:
        import numpy as np
        import openwakeword

        self._np = np
        self._threshold = float(threshold)
        self._pending = None
        # The pretrained models are downloaded on first use.  Asking for
        # exactly one keeps the download small.
        self._model = openwakeword.Model(
            wakeword_models=[MODEL], inference_framework="onnx"
        )

    def feed(self, data: bytes) -> bool:
        """Feed one frame of audio.  True when the phrase was heard."""

        np = self._np
        if not data:
            return False

        samples = np.frombuffer(data, dtype=np.int16)
        if self._pending is not None:
            samples = np.concatenate([self._pending, samples])
        self._pending = None

        heard = False
        offset = 0
        while offset + FRAME_SAMPLES <= len(samples):
            chunk = samples[offset : offset + FRAME_SAMPLES]
            offset += FRAME_SAMPLES
            try:
                scores = self._model.predict(chunk)
            except Exception:  # noqa: BLE001 - a bad frame is not a crash
                continue
            # The detector answers with a mapping of model name to score;
            # an older build answers with a list of scores.  Both are
            # read the same way here.
            values = scores.values() if isinstance(scores, dict) else scores
            for value in values:
                try:
                    if float(value) >= self._threshold:
                        heard = True
                except (TypeError, ValueError):
                    continue

        if offset < len(samples):
            self._pending = samples[offset:]
        return heard
