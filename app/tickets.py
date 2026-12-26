"""Ticket conversations and the staff settings workflow.

Domain functions take an open connection. The caller owns the transaction, so an
action, its history entries, and its notifications commit together.
"""

import hashlib
import secrets
from dataclasses import dataclass

from .audit import audit
from .auth import digest
from .errors import Invalid
from .events import emit
from .labels import LABELS, QUEUES, STATUSES
from .sla import first_response_due, utc_now
from .teams import pending_approval_teams, team_member_ids, team_name, transfer, warn_orphaned_approvals
from .text import clean_text

MAX_MESSAGE = 6000
MAX_REASON = 400


def thread(db, ticket_id: int, *, public_only: bool = False) -> list[dict]:
    """The conversation, oldest first. The staff view also names the staff member who wrote each message;
    the customer view (``public_only``) never carries staff names."""
    if public_only:
        query = "SELECT id, author, visibility, body, created_at FROM messages WHERE ticket_id = ? AND visibility = 'public' ORDER BY id"
    else:
        query = (
            "SELECT m.id, m.author, m.visibility, m.body, m.created_at, COALESCE(NULLIF(s.display_name, ''), s.username) AS author_name "
            "FROM messages m LEFT JOIN staff s ON s.id = m.user_id WHERE m.ticket_id = ? ORDER BY m.id"
        )
    return [dict(row) for row in db.execute(query, (ticket_id,))]


def append_message(db, ticket_id: int, *, user_id: int | None, body: str, internal: bool, action_id: str) -> bool:
    """Add one message and return True, or return False for a retry of the same action.

    A public staff reply starts the first-response record once. A customer
    follow-up reopens a waiting or resolved ticket.
    """
    cleaned = clean_text(body, multiline=True)
    if not 1 <= len(cleaned) <= MAX_MESSAGE:
        raise Invalid("The message must have 1 to 6,000 characters.")
    if not action_id or len(action_id) > 90:
        raise Invalid("Reload the ticket before trying again.")
    author = "agent" if user_id else "customer"
    visibility = "internal" if internal else "public"
    old = db.execute("SELECT author, visibility, body, user_id FROM messages WHERE ticket_id = ? AND action_id = ?", (ticket_id, action_id)).fetchone()
    if old:
        if tuple(old) != (author, visibility, cleaned, user_id):
            raise Invalid("This action was already used. Reload the ticket to send another message.")
        return False
    timestamp = utc_now().isoformat()
    message_id = db.execute(
        "INSERT INTO messages(ticket_id, user_id, author, visibility, body, created_at, action_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (ticket_id, user_id, author, visibility, cleaned, timestamp, action_id),
    ).lastrowid
    if internal:
        return True
    if user_id:
        db.execute(
            "UPDATE tickets SET first_reply_at = COALESCE(first_reply_at, ?), "
            "status = CASE WHEN status = 'open' THEN 'in_progress' ELSE status END WHERE id = ?",
            (timestamp, ticket_id),
        )
    else:
        previous = db.execute("SELECT status FROM tickets WHERE id = ?", (ticket_id,)).fetchone()[0]
        if previous in ("waiting", "resolved"):
            db.execute("UPDATE tickets SET status = 'in_progress' WHERE id = ?", (ticket_id,))
            audit(db, ticket_id, None, "Reopened by customer", f"{STATUSES[previous]} → {STATUSES['in_progress']}. The customer sent a new message.")
            emit(db, "ticket.status_changed", ticket_id, previous=previous, status="in_progress", user_id=None)
    emit(db, "message.public", ticket_id, author=author, body=cleaned, message_id=message_id, user_id=user_id)
    return True


def follow_up_recipients(db, ticket) -> set[int]:
    """Who hears about a customer follow-up: the assignee, or the owning team when nobody holds the ticket."""
    if ticket["assignee_id"]:
        return {ticket["assignee_id"]}
    return team_member_ids(db, ticket["queue"])


def updated_deadline(ticket, urgency: str | None) -> str:
    """Recalculate the first-response deadline from intake time until the first reply freezes it."""
    return ticket["due_at"] if ticket["first_reply_at"] else first_response_due(ticket["created_at"], urgency)


SETTINGS_FIELDS = ("queue", "status", *LABELS)


def settings_version(ticket) -> str:
    """A short fingerprint of the fields the settings forms edit, to catch stale browser tabs."""
    return hashlib.sha256("|".join(str(ticket[field]) for field in SETTINGS_FIELDS).encode()).hexdigest()[:16]


@dataclass(frozen=True)
class SettingsChange:
    queue: str
    status: str
    labels: dict  # language, script, category, urgency; None means uncertain
    review_choice: str  # "", "handoff", "receiving" (the receiving team should have had it first), or a queue key
    reason: str
    version: str = ""  # settings_version() when the form was rendered; empty skips the check


def route_review(ticket, change: SettingsChange, moved: bool) -> str | None:
    """The queue the agent judged right for the initial route, or None when the save records no review.

    A handoff is an operational transfer and records nothing, and so does a blank
    answer, except when a ticket leaves Triage, where intake put it: that move is
    the routing decision.
    """
    if change.review_choice in QUEUES:
        return change.review_choice
    leaving_triage = ticket["queue"] == ticket["initial_queue"] == "triage"
    if moved and (change.review_choice == "receiving" or (not change.review_choice and leaving_triage)):
        return change.queue
    return None


def update_settings(db, staff: dict, ticket, change: SettingsChange) -> None:
    """Apply a queue, status, and label change with its routing review and history.

    Moving the queue is a transfer. A transfer or a route review needs a reason.
    A ticket can't be resolved while another team's approval is pending. A save
    that changes nothing, such as a double-clicked button, is accepted as it is.
    """
    labels = change.labels
    unchanged = (change.queue, change.status, labels) == (ticket["queue"], ticket["status"], {key: ticket[key] for key in LABELS})
    if unchanged and change.review_choice not in QUEUES:
        return
    if change.version and change.version != settings_version(ticket):
        raise Invalid("Someone changed this ticket after you opened it. Check the current values and try again.")
    if change.queue not in QUEUES or change.status not in STATUSES:
        raise Invalid("Choose a valid queue and status.")
    if change.review_choice and change.review_choice not in QUEUES and change.review_choice not in ("handoff", "receiving"):
        raise Invalid("Choose a valid route review.")
    if set(labels) != set(LABELS) or not labels["script"] or any(value and value not in LABELS[key] for key, value in labels.items()):
        raise Invalid("Choose valid ticket labels.")
    reason = clean_text(change.reason)
    if len(reason) > MAX_REASON:
        raise Invalid("The reason must fit in 400 characters.")
    moved = change.queue != ticket["queue"]
    review = route_review(ticket, change, moved)
    if (moved or review) and not reason:
        raise Invalid("Enter a reason for the transfer or route review.")
    if change.status == "resolved" and ticket["status"] != "resolved":
        # A transfer withdraws the receiving team's request (see transfer), so only other teams hold it up.
        waiting = [team for team in pending_approval_teams(db, ticket["id"]) if team != change.queue]
        if waiting:
            raise Invalid(f"Wait for the {' and '.join(team_name(team) for team in waiting)} to decide before resolving.")

    if moved:
        # Clear an assignee outside the new team before the queue changes, so the
        # database never holds an assignee who can't work the ticket.
        transfer(db, staff, ticket, change.queue, reason)
        audit(db, ticket["id"], staff["id"], "Queue changed", f"{QUEUES[ticket['queue']]} → {QUEUES[change.queue]}. {reason}")
    db.execute(
        "UPDATE tickets SET queue = ?, status = ?, language = ?, script = ?, category = ?, urgency = ?, due_at = ? WHERE id = ?",
        (change.queue, change.status, *(labels[key] for key in LABELS), updated_deadline(ticket, labels["urgency"]), ticket["id"]),
    )
    if moved:
        warn_orphaned_approvals(db, staff["id"], ticket_id=ticket["id"])
    if review:
        db.execute(
            "INSERT INTO routing_reviews(ticket_id, user_id, expected_queue, reason, created_at) VALUES (?, ?, ?, ?, ?)",
            (ticket["id"], staff["id"], review, reason, utc_now().isoformat()),
        )
        audit(db, ticket["id"], staff["id"], "Initial route reviewed", f"Expected {QUEUES[review]}. {reason}")
    if change.status != ticket["status"]:
        audit(db, ticket["id"], staff["id"], "Status changed", f"{STATUSES[ticket['status']]} → {STATUSES[change.status]}")
        emit(db, "ticket.status_changed", ticket["id"], previous=ticket["status"], status=change.status, user_id=staff["id"])
    if any(ticket[key] != value for key, value in labels.items()):
        audit(db, ticket["id"], staff["id"], "Labels updated", ", ".join(LABELS[key].get(value, "Uncertain") for key, value in labels.items()))


def renew_access_link(db, staff: dict, ticket) -> str:
    """Replace the customer's private link and return the new token. The old link stops working."""
    token = secrets.token_urlsafe(32)
    db.execute("UPDATE tickets SET access_hash = ? WHERE id = ?", (digest(token), ticket["id"]))
    audit(db, ticket["id"], staff["id"], "Private link renewed", "A new customer access link was issued.")
    emit(db, "ticket.link_renewed", ticket["id"], token=token, user_id=staff["id"])
    return token
