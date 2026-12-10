"""Admin password hashing (stdlib scrypt)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os

from ..config import write_atomic

_N, _R, _P = 2**14, 8, 1  # ~16 MB, a few 100 ms on a Pi 3


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_b64, digest_b64 = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    digest = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt_b64), n=_N, r=_R, p=_P)
    return hmac.compare_digest(digest, base64.b64decode(digest_b64))


SESSION_TTL = 30 * 24 * 3600
COOKIE = "dotstage_session"
OLD_COOKIE = "pyxel_session"  # from before the rename: still accepted until it expires (30 days)


class Sessions:
    """Stateless signed session tokens. Rotating the key logs everyone out."""

    def __init__(self, key_path):
        self.key_path = key_path
        self.key = key_path.read_bytes() if key_path.exists() else b""
        if len(self.key) < 32:  # missing, or empty after a power cut: anyone could sign with b""
            self.rotate()

    def rotate(self) -> None:
        self.key = os.urandom(32)
        write_atomic(self.key_path, self.key, 0o600)

    def _sign(self, payload: str) -> str:
        return hmac.new(self.key, payload.encode(), hashlib.sha256).hexdigest()

    def issue(self, now: float) -> str:
        exp = str(int(now) + SESSION_TTL)
        return f"{exp}.{self._sign(exp)}"

    def valid(self, token: str | None, now: float) -> bool:
        if not token or "." not in token:
            return False
        exp, sig = token.split(".", 1)
        return (
            exp.isdigit()
            and hmac.compare_digest(sig, self._sign(exp))
            and int(exp) > now
        )
