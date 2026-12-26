"""The admin Outbox: every email written to customers, whether mail is on, and sending a failed one again."""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from ..errors import Forbidden, NotFound
from ..mail import KINDS, split_body
from ..mail import send_again as queue_again
from ..web import SQLITE_INT, acting_staff, database, page, require_staff, settings, staff_form


LOGGER = logging.getLogger("helpdesk")
router = APIRouter()
PAGE_SIZE = 50
STATUSES = {"kept": "Not sent, mail is off", "pending": "Waiting to send", "sent": "Sent", "failed": "Failed"}
STATUS_TAGS = {"kept": "plain", "pending": "status-pending", "sent": "status-approved", "failed": "status-declined"}


def unix_text(value: int | None) -> str | None:
    return datetime.fromtimestamp(value, timezone.utc).isoformat() if value else None


@router.get("/staff/outbox")
def outbox(request: Request, page_no: int = 1):
    require_staff(request, admin=True)
    page_no = max(1, min(page_no, 9999))
    with database(request).connect() as db:
        emails = db.execute(
            "SELECT e.id, e.kind, e.recipient, e.subject, e.status, e.created_at, e.sent_at, t.reference FROM emails e "
            "LEFT JOIN tickets t ON t.id = e.ticket_id ORDER BY e.id DESC LIMIT ? OFFSET ?",
            (PAGE_SIZE + 1, (page_no - 1) * PAGE_SIZE),
        ).fetchall()
        counts = dict(db.execute("SELECT status, count(*) FROM emails GROUP BY status").fetchall())
    return page(request, "outbox.html", emails=emails[:PAGE_SIZE], has_next=len(emails) > PAGE_SIZE, page_no=page_no, counts=counts,
                kinds=KINDS, email_statuses=STATUSES, status_tags=STATUS_TAGS, config=settings(request))


DONE = {"again": "The email is queued to send again."}


@router.get("/staff/outbox/{email_id}")
def outbox_email(request: Request, email_id: int, done: str = "", error: str | None = None):
    require_staff(request, admin=True)
    if email_id not in SQLITE_INT:
        raise NotFound("That email could not be found.")
    with database(request).connect() as db:
        email = db.execute(
            "SELECT e.*, t.reference FROM emails e LEFT JOIN tickets t ON t.id = e.ticket_id WHERE e.id = ?", (email_id,),
        ).fetchone()
    if email is None:
        raise NotFound("That email could not be found.")
    before, has_link, after = split_body(email["body"])
    config = settings(request)
    return page(request, "outbox_email.html", email=email, before=before, has_link=has_link, after=after,
                link=config.public_url + email["link_path"] if email["link_path"] else None,
                next_try=unix_text(email["next_attempt_at"]), kinds=KINDS, email_statuses=STATUSES, status_tags=STATUS_TAGS,
                config=config, notice=DONE.get(done), error=error, status=422 if error else 200)


@router.post("/staff/outbox/{email_id}/send-again")
async def send_again(request: Request, email_id: int):
    staff, _ = await staff_form(request, admin=True)
    with database(request).connect(write=True) as db:
        staff = acting_staff(db, staff)
        if staff["role"] != "admin":
            raise Forbidden("Only administrators can open this page.")
        if email_id not in SQLITE_INT or db.execute("SELECT 1 FROM emails WHERE id = ?", (email_id,)).fetchone() is None:
            raise NotFound("That email could not be found.")
        refused = queue_again(db, email_id, mail_on=settings(request).mail_enabled)
    if refused:
        return outbox_email(request, email_id, error=refused)
    LOGGER.info("email queued again id=%s user=%s", email_id, staff["username"])
    return RedirectResponse(f"/staff/outbox/{email_id}?done=again", 303)
