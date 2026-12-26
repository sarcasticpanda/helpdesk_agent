"""The JSON API for connected systems: create tickets, read their customer-visible thread, and add customer messages.

Every request sends ``Authorization: Bearer <key>`` for one connection (see app/integrations.py).
There are no cookies and so no CSRF token. A connection only ever sees the tickets it created.
Errors are JSON, ``{"error": "A plain sentence."}``: app/main.py turns every error under /api/ into that shape.
The guide for developers is docs/API.md.
"""

import json
import time
from dataclasses import replace

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from ..auth import rate_allowed
from ..customer_copy import customer_link
from ..errors import Invalid
from ..integrations import authenticate, ticket_fields
from ..intake import ReusedMessageId, create_ticket, validated_submission
from ..teams import notify
from ..text import clean_text
from ..tickets import MAX_MESSAGE, append_message, follow_up_recipients, thread
from ..web import database, settings


router = APIRouter(prefix="/api/v1")
MAX_BODY = 64 * 1024
RATE_LIMIT = 120  # requests per key per minute
MAX_TICKET_ID = 160
MAX_MESSAGE_ID = 80  # stored as the message's action id "api:<id>", which holds 90 characters


def connection_for(request: Request) -> dict:
    """The connection whose key the request carries, after its rate limit. 401 or 429 otherwise."""
    scheme, _, key = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not key.strip():
        raise HTTPException(401, "Send the connection key in the Authorization header, as Bearer and then the key.",
                            headers={"WWW-Authenticate": "Bearer"})
    with database(request).connect() as db:
        connection = authenticate(db, key.strip())
    if connection is None:
        raise HTTPException(401, "This connection key is not valid, or it was revoked.",
                            headers={"WWW-Authenticate": 'Bearer error="invalid_token"'})
    if not rate_allowed(database(request), "api", str(connection["id"]), limit=RATE_LIMIT, seconds=60):
        raise HTTPException(429, "Too many requests with this key. Wait a minute and try again.",
                            headers={"Retry-After": str(60 - int(time.time()) % 60)})
    return connection


async def json_body(request: Request) -> dict:
    """The request's JSON object, read up to 64 KB."""
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > MAX_BODY:
        raise HTTPException(413, "The request body must be 64 KB or smaller.")
    raw = bytearray()
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_BODY:
            raise HTTPException(413, "The request body must be 64 KB or smaller.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):  # ValueError covers bad JSON and integers too long to read
        raise HTTPException(400, "The request body must be valid JSON in UTF-8.") from None
    if not isinstance(payload, dict):
        raise HTTPException(400, "The request body must be a JSON object.")
    return payload


def external_id(payload: dict, *, required: bool, limit: int) -> str | None:
    value = payload.get("external_id")
    if value is None and not required:
        return None
    text = clean_text(value) if isinstance(value, str) else ""
    if not 1 <= len(text) <= limit:
        raise HTTPException(422, f"The external_id must be text of 1 to {limit} characters.")
    return text


def own_ticket(db, connection: dict, reference: str):
    ticket = db.execute("SELECT * FROM tickets WHERE reference = ? AND connection_id = ?", (reference, connection["id"])).fetchone()
    if ticket is None:
        raise HTTPException(404, "This connection has no ticket with that reference.")
    return ticket


def public_message(row) -> dict:
    return {"author": row["author"], "body": row["body"], "created_at": row["created_at"]}


@router.post("/tickets")
async def create(request: Request):
    """Create a ticket, classified and routed like any other. Retrying with the same external_id returns the same ticket."""
    connection = connection_for(request)
    payload = await json_body(request)
    ticket_id = external_id(payload, required=False, limit=MAX_TICKET_ID)
    try:
        submission = validated_submission(clean_text(payload.get("email")), clean_text(payload.get("subject")),
                                          clean_text(payload.get("body"), multiline=True))
    except Invalid as exc:
        raise HTTPException(422, str(exc)) from None
    submission = replace(submission, source="json", external_id=ticket_id, connection_id=connection["id"])
    try:
        receipt = await run_in_threadpool(create_ticket, database(request), request.app.state.classifier, submission)
    except ReusedMessageId:
        raise HTTPException(409, "This external_id already belongs to a ticket with a different email, subject, or body.") from None
    with database(request).connect() as db:
        ticket = db.execute("SELECT * FROM tickets WHERE reference = ?", (receipt.reference,)).fetchone()
    created = receipt.token is not None
    # The private link exists only at creation: it is never stored, so a retry can't show it again.
    link = settings(request).public_url + customer_link(receipt.token, receipt.language) if created else None
    return JSONResponse({**ticket_fields(ticket), "customer_url": link, "created": created}, status_code=201 if created else 200)


@router.get("/tickets/{reference}")
def read(request: Request, reference: str):
    """The ticket and its customer-visible messages, oldest first. Internal notes and staff names are never included."""
    connection = connection_for(request)
    with database(request).connect() as db:
        ticket = own_ticket(db, connection, reference)
        messages = thread(db, ticket["id"], public_only=True)
    return {**ticket_fields(ticket), "messages": [public_message(message) for message in messages]}


@router.post("/tickets/{reference}/messages")
async def add_message(request: Request, reference: str):
    """A customer follow-up. It reopens a waiting or resolved ticket. Retrying with the same external_id adds nothing."""
    connection = connection_for(request)
    payload = await json_body(request)
    message_id = external_id(payload, required=True, limit=MAX_MESSAGE_ID)
    body = clean_text(payload.get("body"), multiline=True)
    if not 1 <= len(body) <= MAX_MESSAGE:
        raise HTTPException(422, "The message must have 1 to 6,000 characters.")
    action_id = f"api:{message_id}"  # web form action ids never contain ":", so the two can't collide
    with database(request).connect(write=True) as db:
        ticket = own_ticket(db, connection, reference)
        sent = db.execute("SELECT author, visibility, body FROM messages WHERE ticket_id = ? AND action_id = ?", (ticket["id"], action_id)).fetchone()
        if sent and tuple(sent) != ("customer", "public", body):
            raise HTTPException(409, "This external_id was already used for a different message on this ticket.")
        if not sent:
            append_message(db, ticket["id"], user_id=None, body=body, internal=False, action_id=action_id)
            notify(db, follow_up_recipients(db, ticket), ticket["id"], f"The customer replied on {ticket['reference']}.")
        message = db.execute("SELECT author, body, created_at FROM messages WHERE ticket_id = ? AND action_id = ?", (ticket["id"], action_id)).fetchone()
        status = db.execute("SELECT status FROM tickets WHERE id = ?", (ticket["id"],)).fetchone()[0]
    return JSONResponse({"reference": ticket["reference"], "status": status, "message": public_message(message), "created": not sent},
                        status_code=200 if sent else 201)
