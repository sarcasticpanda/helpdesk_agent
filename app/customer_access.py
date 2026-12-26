"""My tickets: one-time sign-in links and customer sessions.

A customer proves they read an address's email by opening a link sent to it.
The link opens a confirm page and only the button press uses it, because email
link scanners open every link they see. Tokens are stored as SHA-256 digests only.
"""

import secrets
import time

from .auth import digest
from .sla import utc_now


CUSTOMER_COOKIE = "deskline_customer"
CONFIRM_COOKIE = "deskline_confirm"
SESSION_SECONDS = 7 * 86400
CONFIRM_SECONDS = 30 * 60


def customer_csrf(token: str) -> str:
    """The form token for a signed-in customer's forms, tied to their session like the staff one."""
    return digest("customer-form:" + token)


def login_row(db, token: str):
    """The sign-in link for this token while it still works, without using it."""
    if not token or len(token) > 100:
        return None
    login = db.execute("SELECT * FROM customer_logins WHERE token_hash = ?", (digest(token),)).fetchone()
    if login is None or login["expires_at"] <= time.time() or (login["purpose"] == "sign_in" and login["used_at"]):
        return None
    return login


def use_login(db, token: str):
    """Use a sign-in link and return it, or None when it doesn't work.

    A sign_in link works once. A ticket link (from a reply email) works until it expires.
    """
    login = login_row(db, token)
    if login is None:
        return None
    marked = db.execute("UPDATE customer_logins SET used_at = COALESCE(used_at, ?) WHERE id = ? AND (purpose = 'ticket' OR used_at IS NULL)",
                        (utc_now().isoformat(), login["id"]))
    return login if marked.rowcount == 1 else None


def start_session(db, email: str) -> str:
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("DELETE FROM customer_sessions WHERE expires_at <= ?", (now,))
    db.execute("INSERT INTO customer_sessions(token_hash, email, created_at, expires_at) VALUES (?, ?, ?, ?)",
               (digest(token), email, utc_now().isoformat(), now + SESSION_SECONDS))
    return token


def end_session(db, token: str) -> None:
    db.execute("DELETE FROM customer_sessions WHERE token_hash = ?", (digest(token),))


def session_email(db, token: str) -> str | None:
    if not token or len(token) > 100:
        return None
    row = db.execute("SELECT email FROM customer_sessions WHERE token_hash = ? AND expires_at > ?", (digest(token), int(time.time()))).fetchone()
    return row["email"] if row else None


def customer_tickets(db, email: str) -> list[dict]:
    """The tickets written from this address, newest first, with the time of their last public message."""
    return [dict(row) for row in db.execute(
        "SELECT t.reference, t.subject, t.status, t.created_at, "
        "(SELECT max(m.created_at) FROM messages m WHERE m.ticket_id = t.id AND m.visibility = 'public') AS updated_at "
        "FROM tickets t WHERE t.email = ? COLLATE NOCASE AND t.source != 'sample' ORDER BY t.id DESC LIMIT 200",
        (email,),
    )]


def customer_ticket(db, email: str, reference: str):
    """One ticket written from this address, or None. Other addresses' tickets look like missing ones."""
    return db.execute(
        "SELECT * FROM tickets WHERE reference = ? AND email = ? COLLATE NOCASE AND source != 'sample'", (reference, email),
    ).fetchone()
