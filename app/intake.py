import json
import logging
import re
import secrets
from dataclasses import asdict, dataclass

from .audit import audit
from .auth import digest
from .classification import Classifier
from .db import Database
from .errors import Invalid
from .events import emit
from .routing import load_policy, select_route
from .sla import first_response_due, utc_now
from .teams import on_ticket_created


LOGGER = logging.getLogger("helpdesk")
EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


@dataclass(frozen=True)
class Submission:
    email: str
    subject: str
    body: str
    source: str = "web"
    external_id: str | None = None
    # The integration the ticket came in through (see app/integrations.py). Its external_id is unique per connection.
    connection_id: int | None = None


@dataclass(frozen=True)
class Receipt:
    reference: str
    token: str | None
    queue: str
    language: str | None = None


class ReusedMessageId(Invalid):
    """An imported message_id that already belongs to a ticket with different content."""

    def __init__(self, queue: str):
        super().__init__("This message_id already belongs to different content.")
        self.queue = queue  # lets the importer's view hide the conflict when they can't open that ticket


def validated_submission(email, subject, body, source="web", external_id=None) -> Submission:
    if not isinstance(email, str) or len(email.strip()) > 254 or not EMAIL.fullmatch(email.strip()):
        raise Invalid("Enter a valid email address.")
    if not isinstance(subject, str) or not 1 <= len(subject.strip()) <= 160 or "\x00" in subject:
        raise Invalid("The subject must have 1 to 160 characters.")
    if not isinstance(body, str) or not 1 <= len(body.strip()) or len(body) > 6000 or "\x00" in body:
        raise Invalid("The message must have 1 to 6,000 characters.")
    if source != "web" and (not isinstance(external_id, str) or not 1 <= len(external_id.strip()) <= 160 or "\x00" in external_id):
        raise Invalid("Each imported message needs a message_id of 1 to 160 characters.")
    return Submission(email.strip(), subject.strip(), body, source, external_id.strip() if external_id else None)


def create_ticket(database: Database, classifier: Classifier, submission: Submission) -> Receipt:
    prediction = classifier.predict(submission.subject, submission.body)
    with database.connect(write=True) as db:
        if submission.external_id:
            # An import's id is unique per source; a connection's id is unique within that connection.
            where, key = (("source = ? AND external_id = ?", submission.source) if submission.connection_id is None
                          else ("connection_id = ? AND connection_external_id = ?", submission.connection_id))
            existing = db.execute(
                "SELECT reference, queue, email, subject, body FROM tickets JOIN messages ON tickets.id = messages.ticket_id "
                f"WHERE {where} ORDER BY messages.id LIMIT 1",
                (key, submission.external_id),
            ).fetchone()
            if existing:
                if (existing["email"], existing["subject"], existing["body"]) != (submission.email, submission.subject, submission.body):
                    raise ReusedMessageId(existing["queue"])
                return Receipt(existing["reference"], None, existing["queue"])
        policy = load_policy(db)
        decision = select_route(prediction, submission.subject, submission.body, policy.rules, policy.threshold)
        labels = decision.effective
        reference = f"HD-{secrets.token_hex(5).upper()}"
        token = secrets.token_urlsafe(32)
        created_at = utc_now().isoformat()
        # tickets.external_id keeps import and sample ids; a connection's own id has its own column.
        import_id, connection_ref = (submission.external_id, None) if submission.connection_id is None else (None, submission.external_id)
        cursor = db.execute(
            "INSERT INTO tickets(reference, access_hash, source, external_id, email, subject, language, script, "
            "category, urgency, prediction, initial_queue, queue, routing_reason, routing_revision, created_at, due_at, "
            "connection_id, connection_external_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (reference, digest(token), submission.source, import_id, submission.email, submission.subject,
             labels.language, labels.script, labels.category, labels.urgency, json.dumps(asdict(prediction)),
             decision.queue, decision.queue, decision.reason, policy.revision, created_at, first_response_due(created_at, labels.urgency),
             submission.connection_id, connection_ref),
        )
        db.execute(
            "INSERT INTO messages(ticket_id, author, visibility, body, created_at) VALUES (?, 'customer', 'public', ?, ?)",
            (cursor.lastrowid, submission.body, created_at),
        )
        audit(db, cursor.lastrowid, None, "Received", decision.reason)
        on_ticket_created(db, cursor.lastrowid, reference, decision.queue, asdict(labels), alert=submission.source != "sample")
        if submission.source != "sample":
            emit(db, "ticket.created", cursor.lastrowid, source=submission.source, token=token)
    if submission.source != "sample":
        LOGGER.info("ticket created reference=%s source=%s queue=%s language=%s urgency=%s", reference, submission.source,
                    decision.queue, labels.language or "-", labels.urgency or "-")
    return Receipt(reference, token, decision.queue, labels.language)
