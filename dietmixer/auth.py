"""Authentication primitives: password hashing, sessions, CSRF, throttling.

Design (per the council's binding conditions):
- scrypt with a per-password random salt, constant-time verification.
- Opaque random session token; only its SHA-256 hash is stored.
- HttpOnly, SameSite=Lax cookie (Secure when configured).
- A per-session CSRF token checked on every state-changing request.
- Simple in-process login throttling (single-process household deployment).
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time

from . import db

SCRYPT_N = 2 ** 14
SCRYPT_R = 8
SCRYPT_P = 1
DKLEN = 32
SESSION_DAYS = 14
COOKIE_NAME = "dm_session"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N,
                        r=SCRYPT_R, p=SCRYPT_P, dklen=DKLEN)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${key.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, key_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        key = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex),
                            n=int(n), r=int(r), p=int(p), dklen=len(key_hex) // 2)
        return hmac.compare_digest(key.hex(), key_hex)
    except (ValueError, AttributeError):
        return False


def normalise_email(email: str) -> str:
    return (email or "").strip().lower()


def valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match(normalise_email(email)))


def password_problem(password: str) -> str | None:
    if len(password or "") < 8:
        return "Password must be at least 8 characters."
    if len(password) > 200:
        return "Password is too long."
    return None


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(con: sqlite3.Connection, user_id: str) -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    expires = (_dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(days=SESSION_DAYS))
    con.execute(
        "INSERT INTO sessions (id, user_id, token_hash, csrf_token, expires_at, created_at) VALUES (?,?,?,?,?,?)",
        (db.new_id(), user_id, _token_hash(token), csrf, expires.isoformat(timespec="seconds"), db.now_iso()),
    )
    return token, csrf


def get_session(con: sqlite3.Connection, token: str | None) -> dict | None:
    if not token:
        return None
    row = con.execute(
        """SELECT s.id AS session_id, s.csrf_token, s.expires_at, u.id AS user_id, u.email
           FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = ?""",
        (_token_hash(token),),
    ).fetchone()
    if row is None:
        return None
    try:
        expires = _dt.datetime.fromisoformat(row["expires_at"])
    except ValueError:
        return None
    if expires <= _dt.datetime.now(_dt.timezone.utc):
        con.execute("DELETE FROM sessions WHERE id = ?", (row["session_id"],))
        con.commit()
        return None
    return dict(row)


def delete_session(con: sqlite3.Connection, token: str | None) -> None:
    if not token:
        return
    con.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))


def rotate_sessions_for_user(con: sqlite3.Connection, user_id: str) -> None:
    """Revoke all existing sessions (used on password change / explicit logout-all)."""
    con.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def csrf_ok(session: dict | None, submitted: str | None) -> bool:
    if not session or not submitted:
        return False
    return hmac.compare_digest(session.get("csrf_token") or "", submitted)


def cleanup_expired(con: sqlite3.Connection) -> None:
    con.execute("DELETE FROM sessions WHERE expires_at <= ?",
                (_dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),))


class LoginThrottle:
    """Small in-memory throttler: N failures per key per window."""

    def __init__(self, limit: int = 8, window_seconds: int = 600):
        self.limit = limit
        self.window = window_seconds
        self._events: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> None:
        events = self._events.get(key, [])
        self._events[key] = [t for t in events if now - t < self.window]

    def blocked(self, key: str) -> bool:
        now = time.time()
        with self._lock:
            self._prune(key, now)
            return len(self._events.get(key, [])) >= self.limit

    def fail(self, key: str) -> None:
        now = time.time()
        with self._lock:
            self._prune(key, now)
            self._events.setdefault(key, []).append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)
