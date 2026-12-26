"""My tickets: a customer asks for a sign-in link by email, then sees and answers every ticket from that address."""

import hmac
import logging
import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from ..auth import rate_allowed
from ..customer_access import (
    CONFIRM_COOKIE, CONFIRM_SECONDS, CUSTOMER_COOKIE, SESSION_SECONDS, customer_csrf, customer_ticket, customer_tickets, end_session,
    login_row, session_email, start_session, use_login,
)
from ..customer_copy import COPY, customer_context
from ..errors import Invalid, NotFound
from ..intake import EMAIL
from ..mail import queue_sign_in
from ..teams import notify
from ..tickets import append_message, follow_up_recipients, thread
from ..web import database, form_text, may_post, page, settings


LOGGER = logging.getLogger("helpdesk")
router = APIRouter()
SIGN_IN_ERROR = "This sign-in link doesn’t work. It may have expired or been used already. Ask for a new one."
RELOAD = "Reload the ticket before trying again."
MESSAGE_FIELDS = {"The message must have 1 to 6,000 characters.": "body"}


def language(value: str | None) -> str:
    return value if value in COPY else "en"


def signed_in(request: Request) -> dict | None:
    """The signed-in customer: their address, session token and form token."""
    token = request.cookies.get(CUSTOMER_COOKIE, "")
    with database(request).connect() as db:
        email = session_email(db, token)
    return {"email": email, "token": token, "csrf": customer_csrf(token)} if email else None


def check_csrf(form, customer: dict) -> None:
    sent = form.get("csrf", "")
    if not isinstance(sent, str) or not hmac.compare_digest(sent.encode(), customer["csrf"].encode()):
        raise HTTPException(403, RELOAD)


def email_form(request: Request, lang: str, *, status: int = 200, email: str = "", error: str | None = None):
    return page(request, "my_tickets.html", status=status, email=email, error_field="email" if error and status == 422 else None,
                **customer_context(lang, error))


@router.get("/my-tickets")
def my_tickets(request: Request, lang: str | None = None):
    lang = language(lang)
    customer = signed_in(request)
    if customer is None:
        return email_form(request, lang)
    with database(request).connect() as db:
        tickets = customer_tickets(db, customer["email"])
    return page(request, "my_tickets_list.html", customer=customer, tickets=tickets, **customer_context(lang))


@router.post("/my-tickets")
async def ask_for_link(request: Request):
    may_post(request, "my-tickets", 10, 600)
    form = await request.form(max_files=0, max_fields=3)
    lang = language(form_text(form, "ui_language") or request.query_params.get("lang"))
    email = form_text(form, "email")
    if len(email) > 254 or not EMAIL.fullmatch(email):
        return email_form(request, lang, status=422, email=email, error="Enter a valid email address.")
    # Counted whether or not the address has tickets, so the limit can't tell anyone which addresses do.
    if not rate_allowed(database(request), "my-tickets-email", email.lower(), limit=5, seconds=3600):
        raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")
    with database(request).connect(write=True) as db:
        queue_sign_in(db, email, lang)
    return RedirectResponse(f"/my-tickets/sent?lang={lang}", 303)


@router.get("/my-tickets/sent")
def link_sent(request: Request, lang: str | None = None):
    return page(request, "my_tickets_sent.html", **customer_context(language(lang)))


@router.get("/my-tickets/open/{token}")
def confirm_sign_in(request: Request, token: str, lang: str | None = None):
    """Ask for one button press. Opening the link uses nothing, so a mail scanner that opens it first can't spend it."""
    lang = language(lang)
    with database(request).connect() as db:
        works = login_row(db, token) is not None
    if not works:
        return email_form(request, lang, status=404, error=SIGN_IN_ERROR)
    confirm = secrets.token_urlsafe(18)
    response = page(request, "my_tickets_open.html", token=token, confirm=confirm, **customer_context(lang))
    # The form must carry this cookie's value. Another site can't read it, and a cross-site post doesn't send it,
    # so no other page can sign this browser in to someone else's tickets.
    response.set_cookie(CONFIRM_COOKIE, confirm, max_age=CONFIRM_SECONDS, path="/my-tickets/open", httponly=True,
                        secure=settings(request).secure_cookies, samesite="lax")
    return response


def check_confirm(request: Request, confirm: str) -> None:
    """The sign-in button must send back the value of this browser's confirm cookie, which another site can't read."""
    if not confirm or not hmac.compare_digest(confirm.encode(), request.cookies.get(CONFIRM_COOKIE, "").encode()):
        raise HTTPException(403, RELOAD)


def finish_sign_in(request: Request, token: str, lang: str) -> tuple[str, str] | None:
    """Use the sign-in link and start a session. Return where to go next and the session token, or None."""
    with database(request).connect(write=True) as db:
        login = use_login(db, token)
        if login is None:
            target = None
        else:
            session = start_session(db, login["email"])
            if request.cookies.get(CUSTOMER_COOKIE):
                end_session(db, request.cookies[CUSTOMER_COOKIE])
            reference = db.execute("SELECT reference FROM tickets WHERE id = ?", (login["ticket_id"],)).fetchone() if login["ticket_id"] else None
            target = f"/my-tickets/{reference[0]}?lang={lang}" if reference else f"/my-tickets?lang={lang}"
    if target is None:
        return None
    LOGGER.info("customer signed in purpose=%s", login["purpose"])
    return target, session


def start_customer_session(request: Request, response, session: str):
    response.set_cookie(CUSTOMER_COOKIE, session, max_age=SESSION_SECONDS, path="/my-tickets", httponly=True,
                        secure=settings(request).secure_cookies, samesite="lax")
    response.delete_cookie(CONFIRM_COOKIE, path="/my-tickets/open")
    return response


@router.post("/my-tickets/open/{token}")
async def sign_in(request: Request, token: str):
    may_post(request, "my-tickets-open", 20, 600)
    form = await request.form(max_files=0, max_fields=3)
    lang = language(form_text(form, "ui_language") or request.query_params.get("lang"))
    check_confirm(request, form_text(form, "confirm"))
    signed = finish_sign_in(request, token, lang)
    if signed is None:
        return email_form(request, lang, status=404, error=SIGN_IN_ERROR)
    target, session = signed
    return start_customer_session(request, RedirectResponse(target, 303), session)


@router.post("/my-tickets/sign-out")
async def sign_out(request: Request):
    form = await request.form(max_files=0, max_fields=3)
    lang = language(form_text(form, "ui_language") or request.query_params.get("lang"))
    customer = signed_in(request)
    if customer:
        check_csrf(form, customer)
        with database(request).connect(write=True) as db:
            end_session(db, customer["token"])
    response = RedirectResponse(f"/my-tickets?lang={lang}", 303)
    response.delete_cookie(CUSTOMER_COOKIE, path="/my-tickets")
    return response


def ticket_page(request: Request, customer: dict, reference: str, lang: str, *, error: str | None = None, body: str = ""):
    with database(request).connect() as db:
        ticket = customer_ticket(db, customer["email"], reference)
        if ticket is None:
            raise NotFound("That page could not be found.")
        messages = thread(db, ticket["id"], public_only=True)
    return page(request, "my_tickets_ticket.html", status=422 if error else 200, ticket=ticket, messages=messages, customer=customer,
                action_id=secrets.token_urlsafe(18), body=body, error_field=MESSAGE_FIELDS.get(error), **customer_context(lang, error))


@router.get("/my-tickets/{reference}")
def my_ticket(request: Request, reference: str, lang: str | None = None):
    lang = language(lang)
    customer = signed_in(request)
    if customer is None:
        return RedirectResponse(f"/my-tickets?lang={lang}", 303)
    return ticket_page(request, customer, reference, lang)


@router.post("/my-tickets/{reference}")
async def reply(request: Request, reference: str):
    may_post(request, "customer-reply", 20, 600)
    form = await request.form(max_files=0, max_fields=5)
    lang = language(form_text(form, "ui_language") or request.query_params.get("lang"))
    customer = signed_in(request)
    if customer is None:
        return RedirectResponse(f"/my-tickets?lang={lang}", 303)
    check_csrf(form, customer)
    body = form_text(form, "body", multiline=True)
    try:
        with database(request).connect(write=True) as db:
            ticket = customer_ticket(db, customer["email"], reference)
            if ticket is None:
                raise NotFound("That page could not be found.")
            if append_message(db, ticket["id"], user_id=None, body=body, internal=False, action_id=form_text(form, "action_id")):
                notify(db, follow_up_recipients(db, ticket), ticket["id"], f"The customer replied on {ticket['reference']}.")
    except Invalid as exc:
        return ticket_page(request, customer, reference, lang, error=str(exc), body=body)
    return RedirectResponse(f"/my-tickets/{reference}?lang={lang}", 303)
