from collections.abc import Callable

from .db import Database
from .sla import first_response_due, utc_now


STATUSES = {"open": "Open", "in_progress": "In progress", "waiting": "Waiting for customer", "resolved": "Resolved"}


def thread(db, ticket_id: int, *, public_only: bool = False) -> list[dict]:
    visibility = " AND visibility = 'public'" if public_only else ""
    return [dict(row) for row in db.execute(
        "SELECT author, visibility, body, created_at FROM messages WHERE ticket_id = ?" + visibility + " ORDER BY id",
        (ticket_id,),
    )]


def audit(db, ticket_id: int | None, user_id: int | None, event: str, detail: str) -> None:
    db.execute(
        "INSERT INTO audit_events(ticket_id, user_id, event, detail, created_at) VALUES (?, ?, ?, ?, ?)",
        (ticket_id, user_id, event, detail, utc_now().isoformat()),
    )


def append_message(database: Database, ticket_id: int, *, user_id: int | None, body: str, internal: bool, action_id: str,
                   on_insert: Callable | None = None) -> None:
    """Add one message. A retry with the same action ID is a no-op.

    ``on_insert(db)`` runs in the same transaction, only when a new message was stored.
    """
    cleaned = body.strip()
    if not 1 <= len(cleaned) <= 6000 or "\x00" in cleaned:
        raise ValueError("The message must have 1 to 6,000 characters.")
    if not action_id or len(action_id) > 90:
        raise ValueError("Reload the ticket before trying again.")
    author = "agent" if user_id else "customer"
    visibility = "internal" if internal else "public"
    timestamp = utc_now().isoformat()
    with database.connect(write=True) as db:
        old = db.execute("SELECT author, visibility, body, user_id FROM messages WHERE ticket_id = ? AND action_id = ?", (ticket_id, action_id)).fetchone()
        if old:
            if tuple(old) != (author, visibility, cleaned, user_id):
                raise ValueError("This action was already used. Reload the ticket to send another message.")
            return
        db.execute(
            "INSERT INTO messages(ticket_id, user_id, author, visibility, body, created_at, action_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (ticket_id, user_id, author, visibility, cleaned, timestamp, action_id),
        )
        if on_insert:
            on_insert(db)
        if internal:
            return
        if user_id:
            db.execute(
                "UPDATE tickets SET first_reply_at = COALESCE(first_reply_at, ?), "
                "status = CASE WHEN status = 'open' THEN 'in_progress' ELSE status END WHERE id = ?",
                (timestamp, ticket_id),
            )
        else:
            db.execute("UPDATE tickets SET status = 'in_progress' WHERE id = ? AND status IN ('waiting', 'resolved')", (ticket_id,))


def updated_deadline(ticket, urgency: str | None) -> str:
    return ticket["due_at"] if ticket["first_reply_at"] else first_response_due(ticket["created_at"], urgency)
