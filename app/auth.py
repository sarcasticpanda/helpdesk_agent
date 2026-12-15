import hashlib
import hmac
import os
import secrets
import time

from .db import Database


SESSION_COOKIE = "helpdesk_session"
SESSION_SECONDS = 8 * 3600


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def password_hash(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()


def bootstrap_staff(database: Database) -> None:
    with database.connect(write=True) as db:
        if db.execute("SELECT 1 FROM staff LIMIT 1").fetchone():
            return
        setup = database.path.with_name("staff-setup.txt")
        if setup.exists():
            existing = dict(line.rstrip("\n").split(" ", 1) for line in setup.read_text(encoding="utf-8").splitlines())
        else:
            existing = {}
        generated = []
        for role in ("admin", "agent"):
            password = os.getenv(f"HELPDESK_{role.upper()}_PASSWORD") or existing.get(role)
            if not password:
                password = secrets.token_urlsafe(18)
                generated.append(f"{role} {password}\n")
            salt = secrets.token_hex(16)
            db.execute("INSERT INTO staff(username, password_hash, role) VALUES (?, ?, ?)", (role, f"{salt}:{password_hash(password, salt)}", role))
        if generated:
            fd = os.open(setup, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as stream:
                stream.writelines(generated)


def sign_in(database: Database, username: str, password: str) -> str | None:
    with database.connect() as db:
        user = db.execute("SELECT * FROM staff WHERE username = ?", (username,)).fetchone()
    salt, hashed = user["password_hash"].split(":") if user else ("00" * 16, "00" * 64)
    valid = hmac.compare_digest(password_hash(password, salt), hashed)
    if user is None or not valid:
        return None
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with database.connect(write=True) as db:
        db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (digest(token), user["id"], now + SESSION_SECONDS))
    return token


def current_user(database: Database, token: str):
    if not token:
        return None
    with database.connect() as db:
        return db.execute(
            "SELECT staff.id, username, role FROM staff JOIN sessions ON staff.id = sessions.user_id "
            "WHERE token_hash = ? AND expires_at > ?",
            (digest(token), int(time.time())),
        ).fetchone()


def csrf_token(token: str) -> str:
    return digest("staff-form:" + token)


def rate_allowed(database: Database, scope: str, client: str, *, limit: int, seconds: int) -> bool:
    now = int(time.time())
    window = now - now % seconds
    bucket = digest(scope + ":" + client)
    with database.connect(write=True) as db:
        db.execute("DELETE FROM rate_limits WHERE window < ?", (now - 86400,))
        row = db.execute(
            "INSERT INTO rate_limits VALUES (?, ?, 1) ON CONFLICT (bucket, window) "
            "DO UPDATE SET hits = hits + 1 RETURNING hits",
            (bucket, window),
        ).fetchone()
    return row["hits"] <= limit
