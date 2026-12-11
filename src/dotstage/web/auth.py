"""Admin password hashing (stdlib scrypt)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets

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
        # signatures of logged-out tokens -> their expiry; kept on disk so a restart doesn't revive them
        self.revoked_path = key_path.with_name("session.revoked")
        try:
            self.revoked: dict[str, int] = json.loads(self.revoked_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.revoked = {}

    def rotate(self) -> None:
        self.key = os.urandom(32)
        write_atomic(self.key_path, self.key, 0o600)

    def _sign(self, payload: str) -> str:
        return hmac.new(self.key, payload.encode(), hashlib.sha256).hexdigest()

    def issue(self, now: float) -> str:
        payload = f"{int(now) + SESSION_TTL}.{secrets.token_hex(8)}"  # random part: each login its own token
        return f"{payload}.{self._sign(payload)}"

    def valid(self, token: str | None, now: float) -> bool:
        if not token or "." not in token:
            return False
        payload, sig = token.rsplit(".", 1)  # payload "exp.random"; "exp" alone from before
        exp = payload.split(".", 1)[0]
        return (
            exp.isdigit()
            and hmac.compare_digest(sig, self._sign(payload))
            and int(exp) > now
            and sig not in self.revoked
        )

    def revoke(self, token: str | None, now: float) -> None:
        """Logout: this token stops working (a copied cookie too), other browsers stay logged in."""
        if not self.valid(token, now):
            return
        payload, sig = token.rsplit(".", 1)
        self.revoked = {s: e for s, e in self.revoked.items() if e > now}  # expired ones are invalid anyway
        self.revoked[sig] = int(payload.split(".", 1)[0])
        write_atomic(self.revoked_path, json.dumps(self.revoked).encode(), 0o600)
