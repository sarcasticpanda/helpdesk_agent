"""Customer email: what each email says, queueing it when a ticket changes, and sending it in the background.

Listeners on ticket events queue one row in ``emails`` inside the change's own
transaction (see app/events.py). With mail off (no HELPDESK_SMTP_HOST) the row is
``kept``: nothing is sent, and the admin Outbox shows what the customer would get.
With mail on it is ``pending`` and the ``email`` job sends it with smtplib.

A body holds a ``{link}`` line, filled in from ``link_path`` when the email is
sent or shown. The path carries a token, so it is cleared once the email is sent.
"""

import logging
import re
import secrets
import smtplib
import ssl
import time
from collections.abc import Callable
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr
from urllib.parse import urlsplit

from .auth import digest
from .background import job
from .customer_copy import COPY, customer_link
from .events import listen
from .settings import Settings
from .sla import utc_now
from .text import clean_text


LOGGER = logging.getLogger("helpdesk")
LINK = "{link}"
CUSTOMER_SOURCES = ("web", "json", "import", "api")  # samples never email anyone
SMTP_TIMEOUT = 20
LEASE_SECONDS = 300  # a claimed email waits this long before another sender may try it
RETRY_AFTER = (60, 5 * 60, 30 * 60, 2 * 3600)  # after the 1st, 2nd, 3rd and 4th failed attempt
MAX_ATTEMPTS = 5
BATCH = 20
SIGN_IN_SECONDS = 30 * 60
TICKET_LINK_SECONDS = 14 * 86400
# One plain address: no display name, no second address, no characters that mean something in a header.
ADDRESS = re.compile(r"[^\s@<>()\[\],;:\"\\]+@[^\s@<>()\[\],;:\"\\]+\.[^\s@<>()\[\],;:\"\\]+")
KINDS = {"receipt": "Ticket received", "reply": "Support reply", "link": "New private link", "sign_in": "My tickets sign-in"}


class _Mode:
    """Whether new emails are sent or only kept. ``create_app`` sets it from the settings it runs with."""
    enabled = False


MODE = _Mode()


def configure(settings: Settings) -> None:
    MODE.enabled = settings.mail_enabled


# Writing emails ----------------------------------------------------------------

def header_text(value: str, limit: int = 200) -> str:
    """One safe header line: no control characters, line breaks or line separators, at most ``limit`` characters."""
    spaced = re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]", " ", value)  # a line break becomes a space, not a new header
    return " ".join(clean_text(spaced).split())[:limit]


def language_of(value: str | None) -> str:
    return value if value in COPY else "en"


def compose(kind: str, language: str, *, reference: str = "", subject: str = "", reply: str = "") -> tuple[str, str]:
    """The subject line and the body (with its ``{link}`` line) of one email, in the customer's language."""
    copy = COPY[language]
    title = header_text(copy[f"mail_{kind}_subject"].format(subject=header_text(subject, 120), reference=reference))
    if kind == "receipt":
        middle = [copy["mail_receipt_body"].format(reference=reference), "", copy["mail_private_link"], LINK, "", copy["mail_private_note"]]
    elif kind == "reply":
        middle = [copy["mail_reply_body"].format(reference=reference), "", clean_text(reply, multiline=True), "",
                  copy["mail_reply_link"], LINK, "", copy["mail_reply_note"]]
    elif kind == "link":
        middle = [copy["mail_link_body"].format(reference=reference), "", copy["mail_new_link"], LINK, "", copy["mail_private_note"]]
    else:
        middle = [copy["mail_sign_in_body"], LINK, "", copy["mail_sign_in_note"]]
    return title, "\n".join([copy["mail_hello"], "", *middle, "", copy["mail_signoff"], ""])


def split_body(body: str) -> tuple[str, bool, str]:
    """The text before and after the ``{link}`` line. The last such line is the link, so customer text above it can't move it."""
    before, found, after = body.rpartition(f"\n{LINK}\n")
    return (before + "\n", True, after) if found else (body, False, "")


def filled_body(row, public_url: str, removed: str = "[The link was removed after sending.]") -> str:
    before, found, after = split_body(row["body"])
    if not found:
        return row["body"]
    return before + (public_url + row["link_path"] if row["link_path"] else removed) + "\n" + after


def queue_email(db, *, kind: str, recipient: str, language: str, subject: str, body: str, link_path: str | None,
                ticket_id: int | None = None) -> int:
    pending = MODE.enabled
    return db.execute(
        "INSERT INTO emails(ticket_id, kind, recipient, language, subject, body, link_path, status, next_attempt_at, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (ticket_id, kind, recipient, language, subject, body, link_path, "pending" if pending else "kept",
         int(time.time()) if pending else None, utc_now().isoformat()),
    ).lastrowid


def new_login(db, email: str, purpose: str, seconds: int, ticket_id: int | None = None) -> str:
    """A customer sign-in token. Only its hash is stored; the token itself goes into one email's link."""
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("DELETE FROM customer_logins WHERE expires_at < ?", (now - 86400,))
    db.execute(
        "INSERT INTO customer_logins(token_hash, email, ticket_id, purpose, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
        (digest(token), email, ticket_id, purpose, utc_now().isoformat(), now + seconds),
    )
    return token


def sign_in_path(token: str, language: str) -> str:
    return f"/my-tickets/open/{token}?lang={language}"


def queue_sign_in(db, email: str, language: str) -> bool:
    """Queue a My tickets sign-in email when this address has written to us. Return whether one was queued.

    The caller shows the same page either way, so the answer never tells anyone which addresses have tickets.
    """
    latest = db.execute(
        "SELECT email FROM tickets WHERE email = ? COLLATE NOCASE AND source != 'sample' ORDER BY id DESC LIMIT 1", (email,),
    ).fetchone()
    if latest is None:
        return False
    language = language_of(language)
    token = new_login(db, latest["email"], "sign_in", SIGN_IN_SECONDS)
    subject, body = compose("sign_in", language)
    queue_email(db, kind="sign_in", recipient=latest["email"], language=language, subject=subject, body=body,
                link_path=sign_in_path(token, language))
    return True


@listen
def email_customer(db, event: str, ticket_id: int, **data) -> None:
    """Queue the receipt, each support reply, and a replaced private link for the customer, in the ticket's language."""
    if event not in ("ticket.created", "message.public", "ticket.link_renewed"):
        return
    if event == "message.public" and data.get("author") != "agent":
        return
    ticket = db.execute("SELECT id, reference, email, subject, language, source FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    if ticket is None or ticket["source"] not in CUSTOMER_SOURCES:
        return
    language = language_of(ticket["language"])
    if event == "message.public":
        token = new_login(db, ticket["email"], "ticket", TICKET_LINK_SECONDS, ticket_id)
        kind, link_path = "reply", sign_in_path(token, language)
    else:
        kind = "receipt" if event == "ticket.created" else "link"
        link_path = customer_link(data["token"], language)
    subject, body = compose(kind, language, reference=ticket["reference"], subject=ticket["subject"], reply=data.get("body", ""))
    queue_email(db, kind=kind, recipient=ticket["email"], language=language, subject=subject, body=body,
                link_path=link_path, ticket_id=ticket_id)


def link_still_works(db, row) -> bool:
    """Whether the link in a queued email would still open something, so "Send again" never sends a dead link."""
    if not row["link_path"]:
        return False
    token = urlsplit(row["link_path"]).path.rsplit("/", 1)[-1]
    if row["kind"] in ("receipt", "link"):
        return db.execute("SELECT 1 FROM tickets WHERE id = ? AND access_hash = ?", (row["ticket_id"], digest(token))).fetchone() is not None
    login = db.execute("SELECT purpose, expires_at, used_at FROM customer_logins WHERE token_hash = ?", (digest(token),)).fetchone()
    return bool(login) and login["expires_at"] > time.time() and not (login["purpose"] == "sign_in" and login["used_at"])


# Sending -------------------------------------------------------------------------

class BadAddress(ValueError):
    """An address the helpdesk won't put in a header. Retrying can't fix it."""


def message_for(settings: Settings, row) -> EmailMessage:
    recipient = row["recipient"]
    if clean_text(recipient) != recipient or len(recipient) > 254 or not ADDRESS.fullmatch(recipient):
        raise BadAddress("This address can’t receive email from the helpdesk.")
    message = EmailMessage()
    message["From"] = header_text(settings.mail_from, 254)
    message["To"] = recipient
    message["Subject"] = header_text(row["subject"])
    message["Date"] = formatdate(usegmt=True)
    message["Message-ID"] = make_msgid("deskline", domain=urlsplit(settings.public_url).hostname or "deskline.local")
    message["Auto-Submitted"] = "auto-generated"  # RFC 3834: out-of-office replies should not answer this
    body = filled_body(row, settings.public_url)
    # Hindi and Bangla (and curly quotes) go as base64, so a server without 8BITMIME still takes the email.
    message.set_content(body, cte=None if body.isascii() else "base64")
    return message


def send_with_smtp(settings: Settings, message: EmailMessage) -> None:
    context = ssl.create_default_context()
    if settings.smtp_security == "ssl":
        client = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT, context=context)
    else:
        client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT)
    with client:
        if settings.smtp_security == "starttls":
            client.starttls(context=context)
        if settings.smtp_username:
            client.login(settings.smtp_username, settings.smtp_password)
        client.send_message(message, from_addr=parseaddr(message["From"])[1] or None, to_addrs=[message["To"]])


def claim(database, now: int):
    """Take the next due email for a few minutes, so another process running this job skips it."""
    with database.connect(write=True) as db:
        while True:
            row = db.execute(
                "SELECT * FROM emails WHERE status = 'pending' AND next_attempt_at <= ? ORDER BY next_attempt_at, id LIMIT 1", (now,),
            ).fetchone()
            if row is None or row["attempts"] < MAX_ATTEMPTS:
                break
            # Every try so far was cut off before it finished (for example by a restart), so stop here.
            db.execute("UPDATE emails SET status = 'failed', next_attempt_at = NULL, last_error = ? WHERE id = ?",
                       ("Sending stopped before it finished.", row["id"]))
        if row:
            db.execute("UPDATE emails SET attempts = attempts + 1, next_attempt_at = ? WHERE id = ?", (now + LEASE_SECONDS, row["id"]))
    return row


def record_failure(database, row, error: str, now: int, *, final: bool = False) -> None:
    attempts = row["attempts"] + 1
    give_up = final or attempts >= MAX_ATTEMPTS
    with database.connect(write=True) as db:
        db.execute(
            "UPDATE emails SET status = ?, next_attempt_at = ?, last_error = ? WHERE id = ? AND status = 'pending'",
            ("failed" if give_up else "pending", None if give_up else now + RETRY_AFTER[attempts - 1], error[:300], row["id"]),
        )
    LOGGER.warning("email not sent id=%s kind=%s attempt=%s gave_up=%s", row["id"], row["kind"], attempts, give_up)


# The server refused this one email. Anything else (no connection, a timeout, a wrong password) would stop the next email too.
REFUSED = (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError)


@job("email")
def deliver_emails(database, settings: Settings, *, send: Callable[[Settings, EmailMessage], None] | None = None,
                   now: float | None = None, limit: int = BATCH) -> int:
    """Send due emails, oldest first, and return how many were sent.

    A failed try is retried after 1, 5 and 30 minutes and 2 hours, then the email is marked failed. A problem
    with the server ends the round, since the next email would hit it too.
    """
    if not settings.mail_enabled:
        return 0
    send = send or send_with_smtp
    sent = 0
    for _ in range(limit):
        clock = int(now if now is not None else time.time())
        row = claim(database, clock)
        if row is None:
            break
        try:
            message = message_for(settings, row)
        except Exception as exc:  # a bad address or From setting: trying again can't fix it
            record_failure(database, row, str(exc) or type(exc).__name__, clock, final=True)
            continue
        try:
            send(settings, message)
        except Exception as exc:
            record_failure(database, row, f"{type(exc).__name__}: {exc}", clock)
            if isinstance(exc, REFUSED):
                continue
            break
        with database.connect(write=True) as db:
            # The link held a token. The customer has it now, so the database stops keeping it.
            db.execute("UPDATE emails SET status = 'sent', sent_at = ?, link_path = NULL, next_attempt_at = NULL, last_error = NULL "
                       "WHERE id = ?", (utc_now().isoformat(), row["id"]))
        LOGGER.info("email sent id=%s kind=%s", row["id"], row["kind"])
        sent += 1
    return sent


def send_again(db, email_id: int, *, mail_on: bool) -> str | None:
    """Put a failed email back in the queue. Return a reason when it can't be sent again."""
    row = db.execute("SELECT * FROM emails WHERE id = ?", (email_id,)).fetchone()
    if row is None or row["status"] != "failed":
        return "Only a failed email can be sent again."
    if not mail_on:
        return "Email is off. Turn it on before sending again."
    if not link_still_works(db, row):
        return "The link in this email no longer works, so it was not sent again."
    db.execute("UPDATE emails SET status = 'pending', attempts = 0, next_attempt_at = ?, last_error = NULL WHERE id = ?",
               (int(time.time()), email_id))
    return None
