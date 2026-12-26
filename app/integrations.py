"""Integrations: connection keys for the JSON API, and signed webhooks that pass replies back.

An admin adds a connection for each outside system (a website chat box, a WhatsApp or
Telegram bot, an email forwarder, a mobile app). The connection's API key is shown once
and only its digest is stored. With the key, the system creates tickets and adds customer
messages through ``/api/v1`` (see app/routes/api.py), and it only ever sees its own tickets.

When an agent sends a public reply, or the status changes, on a ticket that came in through
a connection with a webhook address, a listener queues a delivery in the same transaction.
The ``webhooks`` background job sends it as a signed JSON POST and retries with backoff.
Payloads carry customer-visible text only: never internal notes or staff names.
"""

import hashlib
import hmac
import json
import logging
import secrets
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import httpx

from .audit import audit
from .auth import digest
from .background import job
from .errors import Invalid, NotFound
from .events import listen
from .sla import utc_now
from .text import clean_text


LOGGER = logging.getLogger("helpdesk")
KEY_PREFIX = "dsk_"
SECRET_PREFIX = "whsec_"
SHOWN_PREFIX = 12  # "dsk_" and 8 more characters: enough to tell keys apart, far too little to use
MAX_NAME = 60
MAX_URL = 500
LAST_USED_EVERY = timedelta(minutes=1)

BATCH = 20
LEASE = timedelta(seconds=60)  # longer than one attempt can take, so another process never sends the same row twice
TIMEOUT_SECONDS = 10.0
BACKOFF = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=30), timedelta(hours=2), timedelta(hours=6))
MAX_ATTEMPTS = len(BACKOFF) + 1
USER_AGENT = "Deskline-Webhooks/1.2"

# Ticket events that become webhook events. A public message counts only when an agent wrote it.
WEBHOOK_EVENTS = {"message.public": "ticket.replied", "ticket.status_changed": "ticket.status_changed"}
TICKET_FIELDS = ("reference", "status", "queue", "category", "urgency", "language")


# Connections -----------------------------------------------------------------

def connection_row(db, connection_id: int, *, active: bool = True):
    row = db.execute("SELECT * FROM connections WHERE id = ?", (connection_id,)).fetchone()
    if row is None:
        raise NotFound("This connection could not be found.")
    if active and row["revoked_at"]:
        raise Invalid("This connection is revoked. Add a new connection instead.")
    return row


def create_connection(db, staff: dict, name: str) -> tuple[int, str]:
    """Add a connection and return its id and API key. The key is never stored, so this is the only time it exists in full."""
    name = clean_text(name)
    if not 1 <= len(name) <= MAX_NAME:
        raise Invalid("Enter a name of 1 to 60 characters.")
    if db.execute("SELECT 1 FROM connections WHERE name = ?", (name,)).fetchone():
        raise Invalid("A connection with this name already exists. Choose another name.")
    key = KEY_PREFIX + secrets.token_urlsafe(32)
    connection_id = db.execute(
        "INSERT INTO connections(name, key_prefix, key_hash, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
        (name, key[:SHOWN_PREFIX], digest(key), staff["id"], utc_now().isoformat()),
    ).lastrowid
    audit(db, None, staff["id"], "Connection added", name)
    LOGGER.info("connection added id=%s user=%s", connection_id, staff["username"])
    return connection_id, key


def revoke_connection(db, staff: dict, connection_id: int) -> str:
    """Stop a connection's key working at once. Its waiting webhook deliveries are not sent. Returns its name."""
    row = connection_row(db, connection_id, active=False)
    if not row["revoked_at"]:
        db.execute("UPDATE connections SET revoked_at = ? WHERE id = ?", (utc_now().isoformat(), connection_id))
        stop_pending(db, connection_id, "The connection was revoked.")
        audit(db, None, staff["id"], "Connection revoked", row["name"])
        LOGGER.info("connection revoked id=%s user=%s", connection_id, staff["username"])
    return row["name"]


def stop_pending(db, connection_id: int, reason: str) -> None:
    db.execute("UPDATE webhook_deliveries SET status = 'failed', last_error = ? WHERE connection_id = ? AND status = 'pending'",
               (reason, connection_id))


def valid_webhook_url(value: str) -> str:
    url = value.strip() if isinstance(value, str) else ""
    if len(url) > MAX_URL:
        raise Invalid("Use a webhook address of up to 500 characters.")
    if any(ch.isspace() for ch in url) or clean_text(url) != url:
        raise Invalid("Enter the webhook address without spaces.")
    try:
        parts = urlsplit(url)
        parts.port  # noqa: B018  (raises ValueError for a port that isn't a number)
    except ValueError:
        raise Invalid("Enter a full webhook address, such as https://example.com/deskline.") from None
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise Invalid("Enter a full webhook address that starts with https:// or http://.")
    if parts.username or parts.password:
        raise Invalid("Leave the user name and password out of the webhook address. Check the signature instead.")
    return url


def set_webhook(db, staff: dict, connection_id: int, url: str) -> str | None:
    """Save or clear the webhook address.

    Returns a new signing secret when this made one, so the page can show it once. Changing
    the address keeps the current secret. Clearing it removes the secret too, and waiting
    deliveries are not sent.
    """
    row = connection_row(db, connection_id)
    if not url.strip():
        if row["webhook_url"]:
            db.execute("UPDATE connections SET webhook_url = NULL, webhook_secret = NULL WHERE id = ?", (connection_id,))
            stop_pending(db, connection_id, "The webhook address was removed.")
            audit(db, None, staff["id"], "Webhook removed", row["name"])
        return None
    url = valid_webhook_url(url)
    secret = row["webhook_secret"] or SECRET_PREFIX + secrets.token_urlsafe(32)
    db.execute("UPDATE connections SET webhook_url = ?, webhook_secret = ? WHERE id = ?", (url, secret, connection_id))
    if url != row["webhook_url"]:
        audit(db, None, staff["id"], "Webhook address set", f"{row['name']}: {urlsplit(url).hostname}")
    return None if row["webhook_secret"] else secret


def replace_secret(db, staff: dict, connection_id: int) -> str:
    """Make a new signing secret. The old one stops working for the next delivery."""
    row = connection_row(db, connection_id)
    if not row["webhook_url"]:
        raise Invalid("Add a webhook address first. The secret is made with it.")
    secret = SECRET_PREFIX + secrets.token_urlsafe(32)
    db.execute("UPDATE connections SET webhook_secret = ? WHERE id = ?", (secret, connection_id))
    audit(db, None, staff["id"], "Webhook secret replaced", row["name"])
    return secret


def authenticate(db, key: str) -> dict | None:
    """The active connection this API key belongs to, or None. Records when it was last used, at most once a minute."""
    if not isinstance(key, str) or not key.startswith(KEY_PREFIX) or len(key) > 200:
        return None
    row = db.execute("SELECT * FROM connections WHERE key_hash = ? AND revoked_at IS NULL", (digest(key),)).fetchone()
    if row is None:
        return None
    now = utc_now()
    stale = (now - LAST_USED_EVERY).isoformat()
    if not row["last_used_at"] or row["last_used_at"] <= stale:
        db.execute("UPDATE connections SET last_used_at = ? WHERE id = ? AND (last_used_at IS NULL OR last_used_at <= ?)",
                   (now.isoformat(), row["id"], stale))
    return dict(row)


def connection_name(db, connection_id: int | None) -> str | None:
    if connection_id is None:
        return None
    row = db.execute("SELECT name FROM connections WHERE id = ?", (connection_id,)).fetchone()
    return row["name"] if row else None


def list_connections(db) -> list[dict]:
    """Every connection, active ones first, with its creator and how many deliveries wait or failed."""
    return [dict(row) for row in db.execute(
        "SELECT c.id, c.name, c.key_prefix, c.webhook_url, c.created_at, c.last_used_at, c.revoked_at, "
        "COALESCE(NULLIF(s.display_name, ''), s.username) AS created_by_name, "
        "(SELECT COUNT(*) FROM webhook_deliveries d WHERE d.connection_id = c.id AND d.status = 'pending') AS pending, "
        "(SELECT COUNT(*) FROM webhook_deliveries d WHERE d.connection_id = c.id AND d.status = 'failed') AS failed, "
        "(SELECT COUNT(*) FROM tickets t WHERE t.connection_id = c.id) AS tickets "
        "FROM connections c LEFT JOIN staff s ON s.id = c.created_by ORDER BY c.revoked_at IS NOT NULL, c.name COLLATE NOCASE"
    )]


def recent_deliveries(db, limit: int = 50) -> list[dict]:
    return [dict(row) for row in db.execute(
        "SELECT d.id, d.event, d.status, d.attempts, d.last_status_code, d.last_error, d.created_at, d.sent_at, d.next_attempt_at, "
        "c.name AS connection, c.revoked_at IS NULL AND c.webhook_url IS NOT NULL AS can_send, t.reference "
        "FROM webhook_deliveries d JOIN connections c ON c.id = d.connection_id JOIN tickets t ON t.id = d.ticket_id "
        "ORDER BY d.id DESC LIMIT ?", (limit,),
    )]


def retry_delivery(db, staff: dict, delivery_id: int) -> None:
    """Send a failed delivery once more, as soon as the job next runs."""
    row = db.execute(
        "SELECT d.status, c.name, c.revoked_at, c.webhook_url FROM webhook_deliveries d JOIN connections c ON c.id = d.connection_id "
        "WHERE d.id = ?", (delivery_id,),
    ).fetchone()
    if row is None:
        raise NotFound("This delivery could not be found.")
    if row["status"] != "failed":
        raise Invalid("Only failed deliveries can be sent again.")
    if row["revoked_at"]:
        raise Invalid("This connection is revoked, so its deliveries can't be sent.")
    if not row["webhook_url"]:
        raise Invalid(f"Add a webhook address to {row['name']} first.")
    db.execute("UPDATE webhook_deliveries SET status = 'pending', next_attempt_at = ? WHERE id = ?", (utc_now().isoformat(), delivery_id))
    audit(db, None, staff["id"], "Webhook delivery retried", f"{row['name']}: delivery {delivery_id}")


# Webhook events ----------------------------------------------------------------

def ticket_fields(ticket) -> dict:
    """The ticket as a connection sees it: no customer email, internal notes, or staff names."""
    return {**{field: ticket[field] for field in TICKET_FIELDS}, "external_id": ticket["connection_external_id"]}


@listen
def queue_webhook(db, event: str, ticket_id: int, **data) -> None:
    """Queue a delivery for an agent's public reply or a status change on a ticket from a connection with a webhook."""
    kind = WEBHOOK_EVENTS.get(event)
    if kind is None or (event == "message.public" and data.get("author") != "agent"):
        return
    ticket = db.execute(
        "SELECT t.* FROM tickets t JOIN connections c ON c.id = t.connection_id "
        "WHERE t.id = ? AND c.revoked_at IS NULL AND c.webhook_url IS NOT NULL", (ticket_id,),
    ).fetchone()
    if ticket is None:
        return
    now = utc_now().isoformat()
    event_id = f"evt_{uuid.uuid4().hex}"
    payload = {"id": event_id, "event": kind, "occurred_at": now, "ticket": ticket_fields(ticket)}
    if kind == "ticket.replied":
        message = db.execute("SELECT body, created_at FROM messages WHERE id = ? AND ticket_id = ? AND visibility = 'public'",
                             (data["message_id"], ticket_id)).fetchone()
        if message is None:
            return
        payload["message"] = {"body": message["body"], "created_at": message["created_at"]}
    else:
        payload["previous_status"] = data["previous"]
    db.execute(
        "INSERT INTO webhook_deliveries(event_id, connection_id, ticket_id, event, payload, next_attempt_at, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (event_id, ticket["connection_id"], ticket_id, kind, json.dumps(payload, ensure_ascii=False, separators=(",", ":")), now, now),
    )


# Delivery ----------------------------------------------------------------------

def signature(secret: str, timestamp: str, body: bytes) -> str:
    """``sha256=`` and the hex HMAC-SHA256 of ``{timestamp}.{body}``, keyed with the whole secret."""
    return "sha256=" + hmac.new(secret.encode("utf-8"), timestamp.encode("ascii") + b"." + body, hashlib.sha256).hexdigest()


def http_client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=False)


# Tests swap this for a client on an httpx.MockTransport.
client_factory: Callable[[], httpx.Client] = http_client


def claim(database, now: datetime):
    """Take the next due delivery and lease it, so a second process running this job skips it while it is being sent."""
    with database.connect(write=True) as db:
        row = db.execute(
            "SELECT d.*, c.webhook_url, c.webhook_secret, c.revoked_at FROM webhook_deliveries d JOIN connections c ON c.id = d.connection_id "
            "WHERE d.status = 'pending' AND d.next_attempt_at <= ? ORDER BY d.next_attempt_at, d.id LIMIT 1",
            (now.isoformat(),),
        ).fetchone()
        if row is not None:
            db.execute("UPDATE webhook_deliveries SET next_attempt_at = ? WHERE id = ?", ((now + LEASE).isoformat(), row["id"]))
        return row


def send(client: httpx.Client, row, now: datetime) -> tuple[int | None, str | None]:
    """POST one delivery. Returns the receiver's status code (None if there was no answer) and an error, or None when it took it."""
    body = row["payload"].encode("utf-8")
    timestamp = str(int(now.timestamp()))
    headers = {
        "Content-Type": "application/json", "User-Agent": USER_AGENT,
        "X-Deskline-Event": row["event"], "X-Deskline-Delivery": row["event_id"], "X-Deskline-Timestamp": timestamp,
        "X-Deskline-Signature": signature(row["webhook_secret"], timestamp, body),
    }
    try:
        # Only the status matters, so the response body is never read.
        with client.stream("POST", row["webhook_url"], content=body, headers=headers) as response:
            code = response.status_code
    except httpx.TimeoutException:
        return None, "No answer within 10 seconds."
    except httpx.HTTPError as exc:
        return None, f"Could not connect: {str(exc)[:160] or type(exc).__name__}."
    except Exception as exc:  # a malformed address that slipped past validation must not stop the job
        return None, f"Could not send: {type(exc).__name__}."
    if 200 <= code < 300:
        return code, None
    if 300 <= code < 400:
        return code, f"The receiver answered {code}, a redirect. Webhooks don't follow redirects, so use the final address."
    return code, f"The receiver answered {code}."


def record(database, row, code: int | None, error: str | None, now: datetime) -> str:
    """Save one attempt's result and return the new status."""
    attempts = row["attempts"] + 1
    with database.connect(write=True) as db:
        if error is None:
            db.execute("UPDATE webhook_deliveries SET status = 'sent', attempts = ?, last_status_code = ?, last_error = NULL, sent_at = ? "
                       "WHERE id = ?", (attempts, code, now.isoformat(), row["id"]))
            return "sent"
        if attempts >= MAX_ATTEMPTS:
            db.execute("UPDATE webhook_deliveries SET status = 'failed', attempts = ?, last_status_code = ?, last_error = ? WHERE id = ?",
                       (attempts, code, error, row["id"]))
            return "failed"
        db.execute("UPDATE webhook_deliveries SET attempts = ?, last_status_code = ?, last_error = ?, next_attempt_at = ? WHERE id = ?",
                   (attempts, code, error, (now + BACKOFF[attempts - 1]).isoformat(), row["id"]))
        return "retrying"


def deliver_webhooks(database, *, client: httpx.Client | None = None, clock: Callable[[], datetime] = utc_now, limit: int = BATCH) -> int:
    """Send up to ``limit`` due deliveries, one at a time. Returns how many were attempted."""
    attempted = 0
    own_client = None
    try:
        while attempted < limit:
            now = clock()
            row = claim(database, now)
            if row is None:
                break
            attempted += 1
            if row["revoked_at"] or not row["webhook_url"]:
                with database.connect(write=True) as db:  # revoked or cleared after this was queued
                    db.execute("UPDATE webhook_deliveries SET status = 'failed', last_error = ? WHERE id = ?",
                               ("The connection was revoked." if row["revoked_at"] else "The webhook address was removed.", row["id"]))
                continue
            if client is None:
                client = own_client = client_factory()
            code, error = send(client, row, now)
            result = record(database, row, code, error, clock())
            LOGGER.info("webhook attempt delivery=%s connection=%s event=%s attempt=%s code=%s result=%s",
                        row["id"], row["connection_id"], row["event"], row["attempts"] + 1, code or "-", result)
    finally:
        if own_client is not None:
            own_client.close()
    return attempted


@job("webhooks")
def webhook_job(database, settings) -> None:
    deliver_webhooks(database)
