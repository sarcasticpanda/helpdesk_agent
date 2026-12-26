"""JSON endpoints for the customer portal (docs/PORTAL.md).

Each endpoint wraps the same functions as the customer pages and keeps their rules: the same validation, the same
rate limits (counted together with the page forms), the My tickets session cookie and form token, the sign-in
confirm cookie, and the privacy rules (only public messages, never a staff name, never a sample ticket).

Requests must be JSON, which a page on another site can't send here without a preflight this app never allows.
Errors come back as ``{"error": "...", "field": "..."}`` in the customer's language; ``field`` names the form field
at fault, when there is one. The paths that carry a private link token are logged as ``/portal-api/customer/...``.
"""

import hashlib
import json
import re
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from ..auth import digest, rate_allowed
from ..customer_access import CUSTOMER_COOKIE, customer_ticket, customer_tickets, end_session
from ..customer_copy import COPY, customer_context, customer_link
from ..errors import Invalid, NotFound
from ..intake import EMAIL, create_ticket, validated_submission
from ..mail import queue_sign_in
from ..portal import public_messages, ticket_rows, ticket_summary
from ..teams import notify
from ..text import clean_text
from ..tickets import append_message, follow_up_recipients, thread
from ..web import database, may_post
from .my_tickets import MESSAGE_FIELDS, RELOAD, SIGN_IN_ERROR, check_confirm, check_csrf, finish_sign_in, signed_in, start_customer_session
from .public import INTAKE_FIELDS, customer_ticket_row


router = APIRouter()
MAX_JSON_BYTES = 64 * 1024  # a 6,000 character message in any script fits several times over
EXTRA = "This form sent more than expected. Refresh the page and try again."
SIGNED_OUT = "Sign in again to see your tickets."
REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{16,100}")
REQUEST_SECONDS = 3600  # how long a create request is remembered for retries
ABANDONED_SECONDS = 120  # a claim this old without a ticket belongs to a request that never finished
REUSED_REQUEST = "This request was already sent with different details."
STILL_CREATING = "This ticket is still being created."


async def read_json(request: Request, allowed: set[str]) -> dict:
    """The request's JSON object, with at most the expected keys. Anything else is refused before any work is done."""
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, RELOAD)
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_JSON_BYTES:
            raise HTTPException(413, "This request is too large.")
    try:
        data = json.loads(body)
    except ValueError:
        raise HTTPException(400, RELOAD) from None
    if not isinstance(data, dict) or not set(data) <= allowed:
        raise HTTPException(400, EXTRA)
    return data


def text(data: dict, key: str, *, multiline: bool = False) -> str:
    """A text value cleaned like a form field. Numbers, lists and missing keys read as empty."""
    return clean_text(data.get(key, ""), multiline=multiline)


def page_language(request: Request, data: dict) -> str:
    chosen = text(data, "ui_language")
    if chosen in COPY:
        return chosen
    return request.query_params.get("lang") if request.query_params.get("lang") in COPY else "en"


def invalid(lang: str, message: str, field: str | None, status: int = 422) -> JSONResponse:
    """A problem the customer can fix, in their language, naming the field when there is one."""
    return JSONResponse({"error": customer_context(lang, message)["customer_error"], "field": field}, status_code=status)


def conversation(db, ticket) -> dict:
    return {"ticket": ticket_summary(ticket), "messages": public_messages(thread(db, ticket["id"], public_only=True))}


# New tickets --------------------------------------------------------------------

def keystream(request_id: str, length: int) -> bytes:
    return hashlib.shake_256(("portal-seal:" + request_id).encode()).digest(length)


def seal(token: str, request_id: str) -> str:
    """The private link token, readable again only with the request id the client chose."""
    raw = token.encode()
    return bytes(a ^ b for a, b in zip(raw, keystream(request_id, len(raw)))).hex()


def unseal(sealed: str, request_id: str) -> str:
    raw = bytes.fromhex(sealed)
    return bytes(a ^ b for a, b in zip(raw, keystream(request_id, len(raw)))).decode()


@router.post("/portal-api/tickets")
async def create(request: Request):
    """A new ticket, like the support form. A retry with the same request id returns the first ticket, never a copy."""
    may_post(request, "intake", 12, 600)
    data = await read_json(request, {"email", "subject", "body", "ui_language", "request_id"})
    chosen = text(data, "ui_language")
    chosen = chosen if chosen in COPY else ""
    lang = page_language(request, data)
    request_id = text(data, "request_id")
    if not REQUEST_ID.fullmatch(request_id):
        raise HTTPException(400, RELOAD)
    fields = {"email": text(data, "email"), "subject": text(data, "subject"), "body": text(data, "body", multiline=True)}
    try:
        submission = validated_submission(**fields)
    except Invalid as exc:
        return invalid(lang, str(exc), INTAKE_FIELDS.get(str(exc)))
    key = digest("portal-request:" + request_id)
    fingerprint = digest(json.dumps([submission.email, submission.subject, submission.body]))
    now = int(time.time())
    with database(request).connect(write=True) as db:
        db.execute("DELETE FROM portal_requests WHERE created_at < ?", (now - REQUEST_SECONDS,))
        earlier = db.execute("SELECT * FROM portal_requests WHERE request_hash = ?", (key,)).fetchone()
        if earlier is not None and not earlier["reference"] and earlier["fingerprint"] == fingerprint and earlier["created_at"] < now - ABANDONED_SECONDS:
            # A claim whose request never finished (the app stopped while creating it): this retry takes it over.
            db.execute("DELETE FROM portal_requests WHERE request_hash = ?", (key,))
            earlier = None
        if earlier is None:
            # Claimed before the ticket is made, inside one write transaction, so two copies of one request can't both create.
            db.execute("INSERT INTO portal_requests(request_hash, fingerprint, created_at) VALUES (?, ?, ?)", (key, fingerprint, now))
    if earlier is not None:
        if earlier["fingerprint"] != fingerprint:
            return invalid(lang, REUSED_REQUEST, None, 409)
        if not earlier["reference"]:
            return invalid(lang, STILL_CREATING, None, 409)
        token = unseal(earlier["sealed_token"], request_id)
        return {"reference": earlier["reference"], "url": customer_link(token, earlier["language"]), "repeat": True}
    try:
        receipt = await run_in_threadpool(create_ticket, database(request), request.app.state.classifier, submission)
    except BaseException:
        with database(request).connect(write=True) as db:
            db.execute("DELETE FROM portal_requests WHERE request_hash = ?", (key,))
        raise
    # No language picked: open the receipt in the language the ticket was written in, like the form.
    link_language = chosen or (receipt.language if receipt.language in COPY else "en")
    with database(request).connect(write=True) as db:
        db.execute("UPDATE portal_requests SET reference = ?, sealed_token = ?, language = ? WHERE request_hash = ?",
                   (receipt.reference, seal(receipt.token, request_id), link_language, key))
    return JSONResponse({"reference": receipt.reference, "url": customer_link(receipt.token, link_language), "repeat": False},
                        status_code=201)


# The private ticket link -----------------------------------------------------------

@router.get("/portal-api/customer/{token}")
def customer_thread(request: Request, token: str):
    """The ticket and its public conversation, for the private ticket page to refresh."""
    with database(request).connect() as db:
        return conversation(db, customer_ticket_row(db, token))


@router.post("/portal-api/customer/{token}/messages")
async def customer_reply(request: Request, token: str):
    """A customer message on the private ticket page. It reopens a waiting or resolved ticket, like the form."""
    may_post(request, "customer-reply", 20, 600)
    data = await read_json(request, {"body", "action_id", "ui_language"})
    lang = page_language(request, data)
    body = text(data, "body", multiline=True)
    try:
        with database(request).connect(write=True) as db:
            ticket = customer_ticket_row(db, token)
            if append_message(db, ticket["id"], user_id=None, body=body, internal=False, action_id=text(data, "action_id")):
                notify(db, follow_up_recipients(db, ticket), ticket["id"], f"The customer replied on {ticket['reference']}.")
    except Invalid as exc:
        return invalid(lang, str(exc), INTAKE_FIELDS.get(str(exc)))
    with database(request).connect() as db:
        return conversation(db, customer_ticket_row(db, token))


# My tickets ------------------------------------------------------------------------

@router.post("/portal-api/my-tickets/link")
async def ask_for_link(request: Request):
    """Ask for a sign-in link. Every valid address gets the same answer, so nobody learns which ones have tickets."""
    may_post(request, "my-tickets", 10, 600)
    data = await read_json(request, {"email", "ui_language"})
    lang = page_language(request, data)
    email = text(data, "email")
    if len(email) > 254 or not EMAIL.fullmatch(email):
        return invalid(lang, "Enter a valid email address.", "email")
    if not rate_allowed(database(request), "my-tickets-email", email.lower(), limit=5, seconds=3600):
        raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")
    with database(request).connect(write=True) as db:
        queue_sign_in(db, email, lang)
    return JSONResponse({"sent": True, "next": f"/my-tickets/sent?lang={lang}"}, status_code=202)


@router.post("/my-tickets/open/{token}/confirm")
async def confirm_sign_in(request: Request, token: str):
    """The sign-in button. It sits under /my-tickets/open so the browser sends the confirm cookie it needs."""
    may_post(request, "my-tickets-open", 20, 600)
    data = await read_json(request, {"confirm", "ui_language"})
    lang = page_language(request, data)
    check_confirm(request, text(data, "confirm"))
    signed = finish_sign_in(request, token, lang)
    if signed is None:
        return invalid(lang, SIGN_IN_ERROR, None, 404)
    target, session = signed
    return start_customer_session(request, JSONResponse({"next": target}), session)


def customer_or_401(request: Request) -> dict:
    customer = signed_in(request)
    if customer is None:
        raise HTTPException(401, SIGNED_OUT)
    return customer


@router.get("/my-tickets/api/tickets")
def my_ticket_list(request: Request):
    customer = customer_or_401(request)
    with database(request).connect() as db:
        return {"email": customer["email"], "tickets": ticket_rows(customer_tickets(db, customer["email"]))}


def my_ticket_row(db, customer: dict, reference: str):
    ticket = customer_ticket(db, customer["email"], reference)
    if ticket is None:
        raise NotFound("That page could not be found.")
    return ticket


@router.get("/my-tickets/api/tickets/{reference}")
def my_ticket_thread(request: Request, reference: str):
    customer = customer_or_401(request)
    with database(request).connect() as db:
        return conversation(db, my_ticket_row(db, customer, reference))


@router.post("/my-tickets/api/tickets/{reference}/messages")
async def my_ticket_reply(request: Request, reference: str):
    may_post(request, "customer-reply", 20, 600)
    data = await read_json(request, {"body", "action_id", "csrf", "ui_language"})
    lang = page_language(request, data)
    customer = customer_or_401(request)
    check_csrf(data, customer)
    body = text(data, "body", multiline=True)
    try:
        with database(request).connect(write=True) as db:
            ticket = my_ticket_row(db, customer, reference)
            if append_message(db, ticket["id"], user_id=None, body=body, internal=False, action_id=text(data, "action_id")):
                notify(db, follow_up_recipients(db, ticket), ticket["id"], f"The customer replied on {ticket['reference']}.")
    except Invalid as exc:
        return invalid(lang, str(exc), MESSAGE_FIELDS.get(str(exc)))
    with database(request).connect() as db:
        return conversation(db, my_ticket_row(db, customer, reference))


@router.post("/my-tickets/api/sign-out")
async def sign_out(request: Request):
    data = await read_json(request, {"csrf", "ui_language"})
    lang = page_language(request, data)
    customer = signed_in(request)
    if customer:
        check_csrf(data, customer)
        with database(request).connect(write=True) as db:
            end_session(db, customer["token"])
    response = JSONResponse({"next": f"/my-tickets?lang={lang}"})
    response.delete_cookie(CUSTOMER_COOKIE, path="/my-tickets")
    return response
