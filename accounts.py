"""Scout accounts: users, password hashes, and login sessions in the same SQLite file as memory.

* Passwords: hashlib.scrypt (N=2**14, r=8, p=1) with a random 16-byte salt per user. Only the salt and
  hash are stored; comparisons use hmac.compare_digest.
* Sessions: a random 256-bit token goes to the browser in an HttpOnly, SameSite=Strict cookie. Only its
  SHA-256 is stored, with an expiry, so a copy of the database cannot be used to log in.
* Login rate limit: repeated failures for one username or from one client are refused for a while.
* Account IDs ("u-" + 16 hex characters) are the memory namespace key: ("users", <account id>, "shopping").
  They never collide with the old demo shopper IDs (shopper-001...), so that data stays unattached.
"""
from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time

from db import as_bytes, blob, integrity_errors

SESSION_TTL = timedelta(days=7)
USERNAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@+-]{2,63}")
SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1, "dklen": 32}
LOGIN_WINDOW_SECONDS = 15 * 60
MAX_FAILURES_PER_USERNAME = 5
MAX_FAILURES_PER_CLIENT = 20


class AuthError(Exception):
    """A safe message for the login and signup forms."""


class RateLimited(AuthError):
    def __init__(self, retry_after):
        super().__init__("Too many failed sign-in attempts. Try again in a few minutes.")
        self.retry_after = retry_after


def utcnow():
    return datetime.now(timezone.utc)


def hash_password(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, **SCRYPT)


def token_digest(token):
    return hashlib.sha256(token.encode("ascii", "ignore")).hexdigest()


def initials(name):
    parts = [p for p in re.split(r"[\s._@+-]+", name) if p]
    return ("".join(p[0] for p in parts[:2]) or name[:2]).upper()


class AccountStore:
    def __init__(self, conn=None):
        # Memory-only mode gets a private in-memory database; persistence shares the app's SQLite file.
        self.conn = conn if conn is not None else sqlite3.connect(":memory:", check_same_thread=False)
        self.lock = threading.RLock()
        self.failures = defaultdict(deque)  # key -> failure timestamps (monotonic)
        # A fixed dummy hash, so an unknown username costs the same scrypt work as a wrong password.
        self._dummy = (b"\0" * 16, hash_password("not-a-password", b"\0" * 16))
        with self.lock:
            self.conn.execute("CREATE TABLE IF NOT EXISTS scout_users (id TEXT PRIMARY KEY, "
                              "username TEXT NOT NULL, display_name TEXT NOT NULL, "
                              f"password_salt {blob(self.conn)} NOT NULL, password_hash {blob(self.conn)} NOT NULL, created_at TEXT NOT NULL)")
            # Usernames are unique case-insensitively, on SQLite and Postgres alike.
            self.conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS scout_users_username_lower ON scout_users (lower(username))")
            self.conn.execute("CREATE TABLE IF NOT EXISTS scout_sessions (token_hash TEXT PRIMARY KEY, "
                              "user_id TEXT NOT NULL REFERENCES scout_users(id) ON DELETE CASCADE, "
                              "created_at TEXT NOT NULL, expires_at TEXT NOT NULL)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS scout_sessions_user ON scout_sessions(user_id)")
            self.conn.commit()

    # --- accounts
    def signup(self, username, password, display_name=None):
        username = (username or "").strip()
        if not USERNAME.fullmatch(username):
            raise AuthError("Use 3 to 64 letters, numbers, or . _ @ + - for the username or email.")
        if not 8 <= len(password or "") <= 256:
            raise AuthError("Use a password of at least 8 characters.")
        display_name = " ".join((display_name or "").split())[:60] or username.split("@")[0]
        salt = secrets.token_bytes(16)
        user = {"id": "u-" + secrets.token_hex(8), "username": username, "display_name": display_name,
                "created_at": utcnow().isoformat(timespec="seconds")}
        with self.lock:
            try:
                self.conn.execute("INSERT INTO scout_users VALUES (?,?,?,?,?,?)",
                                  (user["id"], username, display_name, salt, hash_password(password, salt), user["created_at"]))
                self.conn.commit()
            except integrity_errors(self.conn):
                raise AuthError("That username is already taken.") from None
        return self.public(user)

    def authenticate(self, username, password, client="local"):
        username = (username or "").strip()
        keys = ["user:" + username.lower(), "client:" + client]
        self._check_rate(keys)
        with self.lock:
            row = self.conn.execute("SELECT id, username, display_name, password_salt, password_hash, created_at "
                                    "FROM scout_users WHERE lower(username)=lower(?)", (username,)).fetchone()
        salt, expected = (as_bytes(row[3]), as_bytes(row[4])) if row else self._dummy
        ok = hmac.compare_digest(hash_password(password or "", salt), expected) and row is not None
        if not ok:
            self._fail(keys)
            raise AuthError("Wrong username or password.")
        self.failures.pop(keys[0], None)
        return self.public(dict(zip(["id", "username", "display_name"], row[:3]), created_at=row[5]))

    def _check_rate(self, keys):
        limits = {"user": MAX_FAILURES_PER_USERNAME, "client": MAX_FAILURES_PER_CLIENT}
        clock = time.monotonic()
        with self.lock:
            for key in keys:
                q = self.failures[key]
                while q and clock - q[0] > LOGIN_WINDOW_SECONDS:
                    q.popleft()
                if len(q) >= limits[key.split(":")[0]]:
                    raise RateLimited(int(LOGIN_WINDOW_SECONDS - (clock - q[0])) + 1)

    def _fail(self, keys):
        with self.lock:
            for key in keys:
                self.failures[key].append(time.monotonic())

    @staticmethod
    def public(user):
        return {"id": user["id"], "username": user["username"], "display_name": user["display_name"],
                "initials": initials(user["display_name"]), "created_at": user["created_at"]}

    # --- sessions
    def create_session(self, user_id, ttl=SESSION_TTL):
        token = secrets.token_urlsafe(32)
        created = utcnow()
        with self.lock:
            self.conn.execute("DELETE FROM scout_sessions WHERE expires_at <= ?", (created.isoformat(),))
            self.conn.execute("INSERT INTO scout_sessions VALUES (?,?,?,?)", (token_digest(token), user_id,
                              created.isoformat(timespec="seconds"), (created + ttl).isoformat(timespec="seconds")))
            self.conn.commit()
        return token

    def user_for_session(self, token):
        if not token or len(token) > 128:
            return None
        with self.lock:
            row = self.conn.execute("SELECT u.id, u.username, u.display_name, u.created_at, s.expires_at "
                                    "FROM scout_sessions s JOIN scout_users u ON u.id = s.user_id WHERE s.token_hash=?",
                                    (token_digest(token),)).fetchone()
            if row is None:
                return None
            if datetime.fromisoformat(row[4]) <= utcnow():
                self.conn.execute("DELETE FROM scout_sessions WHERE token_hash=?", (token_digest(token),))
                self.conn.commit()
                return None
        return self.public(dict(zip(["id", "username", "display_name", "created_at"], row[:4])))

    def end_session(self, token):
        if not token:
            return
        with self.lock:
            self.conn.execute("DELETE FROM scout_sessions WHERE token_hash=?", (token_digest(token),))
            self.conn.commit()
