"""Secrets at rest.

A student signs in with their own SIMS password so the assistant can
read their own records.  That password has to be kept somewhere, and
"somewhere" must not be a plain column in a database file.

This module stores a secret encrypted with a key that lives in a file
next to the database.  The construction is the standard one: a random
nonce, a keystream derived from HMAC-SHA256 in counter mode, and a
truncated HMAC tag over the ciphertext (encrypt-then-MAC).  No
third-party library is involved, which matters here because the whole
project runs on the standard library alone.

What this does *not* do, and why:

* It does not protect against an attacker who can read the key file.
  The key file is the master secret; anyone who has it has the
  passwords.  It is created with restrictive permissions and it never
  leaves the machine.
* It does not hide the fact that a secret exists.  A masked hint (the
  last four characters, or the first letter) is stored in the clear so
  the interface can say "signed in as saro•••" without the database
  being the only place that knows.

A secret that is never printed is the point.  `mask()` is the only way
this project shows a password to anybody, and it shows four characters
of a *username*, not the password at all.
"""

from __future__ import annotations

import hmac
import os
import secrets
from hashlib import sha256
from pathlib import Path

#: Bumped when the construction changes, so an old file is not read with
#: a new key derivation.
VERSION = b"campus-pu-secrets-v1"

_NONCE_BYTES = 16
_TAG_BYTES = 16


def _subkey(master: bytes, label: bytes) -> bytes:
    return hmac.new(master, VERSION + label, sha256).digest()


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(key, nonce + counter.to_bytes(8, "big"), sha256).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def load_or_create_master_key(path: Path) -> bytes:
    """The installation's master key, created on first use."""

    path = Path(path)
    if path.exists():
        data = path.read_bytes()
        if len(data) >= 32:
            return data
    key = secrets.token_bytes(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(key)
    try:
        os.chmod(path, 0o600)
    except OSError:  # pragma: no cover - Windows may refuse; the file is still local
        pass
    return key


def encrypt(plaintext: str, master: bytes) -> str:
    """Encrypt a secret for storage.  Returns base64 text."""

    import base64

    raw = plaintext.encode("utf-8")
    nonce = secrets.token_bytes(_NONCE_BYTES)
    enc_key = _subkey(master, b"encrypt")
    mac_key = _subkey(master, b"authenticate")
    stream = _keystream(enc_key, nonce, len(raw))
    cipher = bytes(a ^ b for a, b in zip(raw, stream))
    tag = hmac.new(mac_key, nonce + cipher, sha256).digest()[:_TAG_BYTES]
    return base64.b64encode(nonce + tag + cipher).decode("ascii")


def decrypt(token: str, master: bytes) -> str:
    """Decrypt a secret produced by :func:`encrypt`."""

    import base64

    try:
        blob = base64.b64decode(token.encode("ascii"))
    except Exception as error:  # noqa: BLE001 - a damaged value is not a crash
        raise ValueError("the stored secret is damaged") from error
    if len(blob) < _NONCE_BYTES + _TAG_BYTES:
        raise ValueError("the stored secret is damaged")
    nonce = blob[:_NONCE_BYTES]
    tag = blob[_NONCE_BYTES : _NONCE_BYTES + _TAG_BYTES]
    cipher = blob[_NONCE_BYTES + _TAG_BYTES :]
    mac_key = _subkey(master, b"authenticate")
    expected = hmac.new(mac_key, nonce + cipher, sha256).digest()[:_TAG_BYTES]
    if not hmac.compare_digest(tag, expected):
        raise ValueError("the stored secret does not match the key")
    enc_key = _subkey(master, b"encrypt")
    stream = _keystream(enc_key, nonce, len(cipher))
    return bytes(a ^ b for a, b in zip(cipher, stream)).decode("utf-8")


def mask(value: str, *, keep: int = 2) -> str:
    """Show enough of a value to recognise it and nothing more.

    ``soron.islam`` becomes ``so••••••••••m``.  A password is never
    masked and shown: the interface asks for it again instead.
    """

    value = (value or "").strip()
    if not value:
        return ""
    if len(value) <= keep * 2:
        return "•" * len(value)
    return value[:keep] + "•" * (len(value) - keep * 2) + value[-keep:]
