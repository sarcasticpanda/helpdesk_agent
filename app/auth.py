import hashlib
import hmac
import os
import secrets
import time

from .db import Database
from .labels import TEAMS


SESSION_COOKIE = "helpdesk_session"
SESSION_SECONDS = 8 * 3600
SCRYPT_COST = 16384  # Tests lower this in tests/conftest.py. Changing it invalidates stored hashes.


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def password_hash(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=SCRYPT_COST, r=8, p=1).hex()


def hashed_password(password: str) -> str:
    salt = secrets.token_hex(16)
    return f"{salt}:{password_hash(password, salt)}"


def verify_password(stored: str | None, password: str) -> bool:
    salt, hashed = stored.split(":") if stored else ("00" * 16, "00" * 64)
    return hmac.compare_digest(password_hash(password, salt), hashed) and stored is not None


CORE_ACCOUNTS = (
    # username, display name, role, owner, team roles
    ("admin", "Administrator", "admin", True, {}),
    ("agent", "Support agent", "agent", False, dict.fromkeys(TEAMS, "member")),
)
DEMO_ACCOUNTS = (
    ("security_lead", "Security lead", "agent", False, {"security": "lead"}),
    ("account_agent", "Account agent", "agent", False, {"account": "member"}),
)


def bootstrap_staff(database: Database, *, demo_accounts: bool = False) -> None:
    """Create the first accounts on an empty database.

    The first admin owns the installation. The demo agent works every queue.
    Demo team accounts show team-scoped access alongside the sample tickets.
    Passwords come from ``HELPDESK_<USERNAME>_PASSWORD`` or are generated into
    ``staff-setup.txt``, which is reused if the database is recreated.
    """
    with database.connect(write=True) as db:
        if db.execute("SELECT 1 FROM staff LIMIT 1").fetchone():
            return
        setup = database.path.with_name("staff-setup.txt")
        existing = {}
        if setup.exists():
            existing = dict(line.rstrip("\n").split(" ", 1) for line in setup.read_text(encoding="utf-8").splitlines() if " " in line)
        generated = []
        for username, name, role, owner, teams in CORE_ACCOUNTS + (DEMO_ACCOUNTS if demo_accounts else ()):
            password = os.getenv(f"HELPDESK_{username.upper()}_PASSWORD") or existing.get(username)
            if not password:
                password = secrets.token_urlsafe(18)
                generated.append(f"{username} {password}\n")
            user_id = db.execute(
                "INSERT INTO staff(username, password_hash, role, display_name, is_owner) VALUES (?, ?, ?, ?, ?)",
                (username, hashed_password(password), role, name, int(owner)),
            ).lastrowid
            db.executemany("INSERT INTO team_members(user_id, team, role) VALUES (?, ?, ?)", ((user_id, team, team_role) for team, team_role in teams.items()))
        if generated:
            fd = os.open(setup, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as stream:
                stream.writelines(generated)


def sign_in(database: Database, username: str, password: str) -> str | None:
    with database.connect() as db:
        user = db.execute("SELECT * FROM staff WHERE username = ? AND active = 1", (username,)).fetchone()
    # Hash even for unknown users so response time does not reveal valid usernames.
    if not verify_password(user["password_hash"] if user else None, password):
        return None
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with database.connect(write=True) as db:
        db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (digest(token), user["id"], now + SESSION_SECONDS))
    return token


def staff_record(db, user_id: int) -> dict | None:
    """The active staff member with their team roles, as routes and templates use it."""
    user = db.execute(
        "SELECT id, username, role, display_name, is_owner, must_change_password FROM staff WHERE id = ? AND active = 1", (user_id,),
    ).fetchone()
    if not user:
        return None
    teams = dict(db.execute("SELECT team, role FROM team_members WHERE user_id = ? ORDER BY team", (user_id,)).fetchall())
    return {**dict(user), "name": user["display_name"] or user["username"], "teams": teams}


def current_user(database: Database, token: str) -> dict | None:
    """Return the signed-in staff member for a session token, or None."""
    if not token:
        return None
    with database.connect() as db:
        session = db.execute("SELECT user_id FROM sessions WHERE token_hash = ? AND expires_at > ?", (digest(token), int(time.time()))).fetchone()
        return staff_record(db, session["user_id"]) if session else None


def end_sessions(db, user_id: int) -> None:
    db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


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


def rate_refund(database: Database, scope: str, client: str, *, seconds: int) -> None:
    """Take back one count from ``rate_allowed``, for an attempt that turned out fine, such as a correct password.

    Counting first and refunding later keeps the check atomic: parallel attempts can't all slip in under the limit.
    """
    now = int(time.time())
    with database.connect(write=True) as db:
        db.execute("UPDATE rate_limits SET hits = max(hits - 1, 0) WHERE bucket = ? AND window = ?",
                   (digest(scope + ":" + client), now - now % seconds))
