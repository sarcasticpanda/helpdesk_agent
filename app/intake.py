import json
import re
import secrets
from dataclasses import asdict, dataclass

from .auth import digest
from .classification import Classifier
from .db import Database
from .routing import select_route
from .sla import first_response_due, utc_now
from .teams import on_ticket_created


EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


@dataclass(frozen=True)
class Submission:
    email: str
    subject: str
    body: str
    source: str = "web"
    external_id: str | None = None


@dataclass(frozen=True)
class Receipt:
    reference: str
    token: str | None
    queue: str


def validated_submission(email, subject, body, source="web", external_id=None) -> Submission:
    if not isinstance(email, str) or len(email.strip()) > 254 or not EMAIL.fullmatch(email.strip()):
        raise ValueError("Enter a valid email address.")
    if not isinstance(subject, str) or not 1 <= len(subject.strip()) <= 160 or "\x00" in subject:
        raise ValueError("The subject must have 1 to 160 characters.")
    if not isinstance(body, str) or not 1 <= len(body.strip()) or len(body) > 6000 or "\x00" in body:
        raise ValueError("The message must have 1 to 6,000 characters.")
    if source != "web" and (not isinstance(external_id, str) or not 1 <= len(external_id.strip()) <= 160 or "\x00" in external_id):
        raise ValueError("Each imported message needs a message_id of 1 to 160 characters.")
    return Submission(email.strip(), subject.strip(), body, source, external_id.strip() if external_id else None)


def create_ticket(database: Database, classifier: Classifier, submission: Submission) -> Receipt:
    prediction = classifier.predict(submission.subject, submission.body)
    with database.connect(write=True) as db:
        if submission.external_id:
            existing = db.execute(
                "SELECT reference, queue, email, subject, body FROM tickets JOIN messages ON tickets.id = messages.ticket_id "
                "WHERE source = ? AND external_id = ? ORDER BY messages.id LIMIT 1",
                (submission.source, submission.external_id),
            ).fetchone()
            if existing:
                if (existing["email"], existing["subject"], existing["body"]) != (submission.email, submission.subject, submission.body):
                    raise ValueError("This message_id already belongs to different content.")
                return Receipt(existing["reference"], None, existing["queue"])
        settings = db.execute("SELECT threshold, revision FROM routing_settings WHERE id = 1").fetchone()
        rules = [dict(rule) for rule in db.execute("SELECT * FROM routing_rules WHERE enabled = 1 ORDER BY priority, id")]
        decision = select_route(prediction, submission.subject, submission.body, rules, settings["threshold"])
        labels = decision.effective
        reference = f"HD-{secrets.token_hex(5).upper()}"
        token = secrets.token_urlsafe(32)
        created_at = utc_now().isoformat()
        cursor = db.execute(
            "INSERT INTO tickets(reference, access_hash, source, external_id, email, subject, language, script, "
            "category, urgency, prediction, initial_queue, queue, routing_reason, routing_revision, created_at, due_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (reference, digest(token), submission.source, submission.external_id, submission.email, submission.subject,
             labels.language, labels.script, labels.category, labels.urgency, json.dumps(asdict(prediction)),
             decision.queue, decision.queue, decision.reason, settings["revision"], created_at, first_response_due(created_at, labels.urgency)),
        )
        db.execute(
            "INSERT INTO messages(ticket_id, author, visibility, body, created_at) VALUES (?, 'customer', 'public', ?, ?)",
            (cursor.lastrowid, submission.body, created_at),
        )
        db.execute(
            "INSERT INTO audit_events(ticket_id, event, detail, created_at) VALUES (?, 'Received', ?, ?)",
            (cursor.lastrowid, decision.reason, created_at),
        )
        on_ticket_created(db, cursor.lastrowid, reference, decision.queue, asdict(labels), alert=submission.source != "sample")
    return Receipt(reference, token, decision.queue)
