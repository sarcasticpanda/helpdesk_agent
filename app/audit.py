from .sla import utc_now


def audit(db, ticket_id: int | None, user_id: int | None, event: str, detail: str) -> None:
    """Record one history entry. ``ticket_id`` is None for settings and people changes."""
    db.execute(
        "INSERT INTO audit_events(ticket_id, user_id, event, detail, created_at) VALUES (?, ?, ?, ?, ?)",
        (ticket_id, user_id, event, detail, utc_now().isoformat()),
    )
