"""Public intake, the customer's private thread, and health."""

import logging
import secrets

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from ..auth import digest
from ..customer_copy import COPY, customer_context, customer_link
from ..errors import Invalid, NotFound
from ..intake import create_ticket, validated_submission
from ..teams import notify
from ..tickets import append_message, follow_up_recipients, thread
from ..web import database, form_text, may_post, page, settings


LOGGER = logging.getLogger("helpdesk")
router = APIRouter()
# Customer form errors about one field, so the form can point that field to the error for screen readers.
INTAKE_FIELDS = {
    "Enter a valid email address.": "email",
    "The subject must have 1 to 160 characters.": "subject",
    "The message must have 1 to 6,000 characters.": "body",
}


@router.get("/health")
def health(request: Request):
    """503 when the database can't be read, so Docker marks the app unhealthy. Without a trained
    classifier the app still takes tickets (they all wait in Triage), so that is "degraded", not down."""
    try:
        with database(request).connect() as db:
            db.execute("SELECT 1 FROM tickets LIMIT 1").fetchone()
        schema = database(request).schema_version()
    except Exception:
        LOGGER.exception("health check could not read the database")
        return JSONResponse({"status": "down", "database": "unavailable"}, status_code=503)
    config = settings(request)
    ready = getattr(getattr(request.app.state, "classifier", None), "ready", False)
    return {
        "status": "ok" if ready else "degraded", "schema_version": schema, "classifier_ready": ready,
        "draft_model": config.drafts_model or None, "dataset_present": config.samples.is_file(),
    }


@router.get("/", response_class=HTMLResponse)
@router.get("/tickets/new", response_class=HTMLResponse)
def new_ticket(request: Request, lang: str | None = None):
    chosen = lang if lang in COPY else ""
    return page(request, "intake.html", fields={}, chosen_language=chosen, **customer_context(lang))


@router.get("/tickets")
def tickets_form(lang: str | None = None):
    """A page language picked on a form-error page lands here; show the form in that language."""
    return RedirectResponse(f"/?lang={lang}" if lang in COPY else "/", 303)


@router.post("/tickets")
async def submit_ticket(request: Request):
    may_post(request, "intake", 12, 600)
    form = await request.form(max_files=0, max_fields=5)
    fields = {key: form_text(form, key, multiline=key == "body") for key in ("email", "subject", "body")}
    language = form_text(form, "ui_language")
    try:
        submission = validated_submission(**fields)
    except Invalid as exc:
        return page(request, "intake.html", status=422, fields=fields, chosen_language=language if language in COPY else "",
                    error_field=INTAKE_FIELDS.get(str(exc)), **customer_context(language, str(exc)))
    receipt = await run_in_threadpool(create_ticket, database(request), request.app.state.classifier, submission)
    # No language picked: open the receipt in the language the ticket was written in.
    return RedirectResponse(customer_link(receipt.token, language if language in COPY else receipt.language), 303)


def customer_ticket_row(db, token: str):
    ticket = db.execute("SELECT * FROM tickets WHERE access_hash = ?", (digest(token),)).fetchone()
    if not ticket:
        raise NotFound("This private ticket link could not be found.")
    return ticket


def customer_page(request: Request, token: str, language: str, *, error=None, body=""):
    with database(request).connect() as db:
        ticket = customer_ticket_row(db, token)
        messages = thread(db, ticket["id"], public_only=True)
    return page(request, "customer.html", status=422 if error else 200, ticket=ticket, messages=messages, token=token,
                action_id=secrets.token_urlsafe(18), body=body, error_field=INTAKE_FIELDS.get(error), **customer_context(language, error))


@router.get("/customer/{token}")
def customer_ticket(request: Request, token: str, lang: str = "en"):
    return customer_page(request, token, lang)


@router.post("/customer/{token}")
async def customer_message(request: Request, token: str):
    may_post(request, "customer-reply", 20, 600)
    form = await request.form(max_files=0, max_fields=4)
    language = customer_context(form_text(form, "ui_language"))["customer_language"]
    body = form_text(form, "body", multiline=True)
    try:
        with database(request).connect(write=True) as db:
            ticket = customer_ticket_row(db, token)
            if append_message(db, ticket["id"], user_id=None, body=body, internal=False, action_id=form_text(form, "action_id")):
                notify(db, follow_up_recipients(db, ticket), ticket["id"], f"The customer replied on {ticket['reference']}.")
    except Invalid as exc:
        return customer_page(request, token, language, error=str(exc), body=body)
    return RedirectResponse(f"/customer/{token}?lang={language}", 303)
