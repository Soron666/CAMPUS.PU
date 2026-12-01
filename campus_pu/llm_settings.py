"""The language-model choice the student makes in the interface.

A Gemini API key pasted into the page is kept here, encrypted with the
installation's master key, in ``data/llm.json`` -- the same ``data/``
folder as the SIMS passwords, which is never packaged or committed.
The key is never returned to the browser, not even in part.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .secrets import decrypt, encrypt, load_or_create_master_key


def _path(settings: Any) -> Path:
    return Path(settings.accounts_db).parent / "llm.json"


def migrate_saved_key(
    settings: Any,
    legacy_path: Path,
    legacy_key: Path,
) -> bool:
    """Bring the Gemini key of an older copy into the shared place.

    The key is encrypted with the master key, and the master key moves
    with the accounts -- so the key is read with the **old** master key
    and written again with the new one.  A student who pasted the key
    once should not have to paste it again for every copy.
    """

    legacy_path = Path(legacy_path)
    target = _path(settings)
    if not legacy_path.exists():
        return False
    try:
        if legacy_path.resolve() == target.resolve():
            return False
    except OSError:  # pragma: no cover
        pass
    try:
        data = json.loads(legacy_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return False
    stored = str(data.get("gemini_key", "") or "")
    if not stored:
        return False
    if saved_key(settings):
        # The shared place already has a key, and it is the one the
        # service is using.  A copy that starts later must not put an
        # older key in its place.
        return False
    plain = ""
    old_master = None
    legacy_key = Path(legacy_key)
    if legacy_key.exists():
        try:
            old_master = load_or_create_master_key(legacy_key)
        except Exception:  # noqa: BLE001
            old_master = None
    if old_master is not None:
        try:
            plain = decrypt(stored, old_master)
        except ValueError:
            plain = ""
    if not plain:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"gemini_key": encrypt(plain, _master(settings))}
    target.write_text(json.dumps(payload), encoding="utf-8")
    try:
        os.chmod(target, 0o600)
    except OSError:  # pragma: no cover
        pass
    return True


def normalize_key(raw: str) -> str:
    """The key as it should be stored.

    A key is pasted, and a pasted key is often not quite the key: it can
    carry the invisible byte order mark a Windows editor adds, or a
    newline that came along with the copy.  Both leave a key that looks
    right in the field and fails at the far end, so they are removed
    here instead of being passed on.

    Google issues two shapes of key -- the older ``AIza...`` one and the
    newer ``AQ....`` one -- and both are accepted.  The shape only
    matters for telling the student what they pasted.
    """

    text = (raw or "").replace("\ufeff", "").replace("\r", "").replace("\n", "")
    return text.strip()


def key_kind(key: str) -> str:
    """Which shape of Google key this is: 'AIza', 'AQ', or 'unknown'."""

    text = normalize_key(key)
    if text.startswith("AIza"):
        return "AIza"
    if text.startswith("AQ."):
        return "AQ"
    return "unknown"


def _master(settings: Any) -> bytes:
    return load_or_create_master_key(Path(settings.accounts_key))


def saved_key(settings: Any) -> str:
    """The key the student saved in the interface, or ''."""

    try:
        data = json.loads(_path(settings).read_text(encoding="utf-8"))
        return normalize_key(decrypt(str(data.get("gemini_key", "")), _master(settings)))
    except (OSError, ValueError, json.JSONDecodeError):
        return ""


def save_key(settings: Any, key: str) -> str:
    """Store the key, encrypted, and make it the one in use.

    Returns the key as it was stored.  An empty key is refused here
    rather than stored: a blank file that reads as "a key is saved" is
    worse than no file at all.
    """

    clean = normalize_key(key)
    if not clean:
        raise ValueError("No API key was given.")

    path = _path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"gemini_key": encrypt(clean, _master(settings))}
    path.write_text(json.dumps(payload), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:  # pragma: no cover
        pass
    apply(settings)
    return clean


def clear_key(settings: Any) -> None:
    try:
        _path(settings).unlink()
    except OSError:
        pass
    os.environ.pop("GEMINI_API_KEY", None)
    os.environ.pop("GOOGLE_GENERATIVE_AI_API_KEY", None)
    if getattr(settings, "llm_provider", "") == "gemini":
        settings.llm_provider = "auto"


def apply(settings: Any) -> bool:
    """Make a saved key the one in use.  True if there was one."""

    key = saved_key(settings)
    if not key:
        return False
    os.environ["GEMINI_API_KEY"] = key
    settings.llm_provider = "gemini"
    return True


def status(settings: Any) -> dict[str, Any]:
    from .llm.http_providers import gemini_keys, resolve_gemini_model

    return {
        "gemini_configured": bool(gemini_keys()),
        "gemini_saved_here": bool(saved_key(settings)),
        "provider": settings.llm_provider,
        "gemini_model": resolve_gemini_model(settings.llm_model),
    }
