"""Public intake, the customer's private thread, and health."""

import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from ..auth import digest
from ..customer_copy import customer_context
from ..intake import create_ticket, validated_submission
from ..teams import notify
from ..tickets import append_message, thread
from ..web import database, may_post, page, settings


router = APIRouter()


@router.get("/health")
def health(request: Request):
    with database(request).connect() as db:
        db.execute("SELECT 1 FROM tickets LIMIT 1").fetchone()
    config = settings(request)
    return {"status": "ok", "draft_model": config.drafts_model or None, "dataset_present": config.samples.is_file()}


@router.get("/", response_class=HTMLResponse)
@router.get("/tickets/new", response_class=HTMLResponse)
def new_ticket(request: Request, lang: str = "en"):
    return page(request, "intake.html", fields={}, **customer_context(lang))


@router.post("/tickets")
async def submit_ticket(request: Request):
    may_post(request, "intake", 12, 600)
    form = await request.form(max_files=0, max_fields=5)
    fields = {key: str(form.get(key, "")) for key in ("email", "subject", "body")}
    language = str(form.get("ui_language", "en"))
    try:
        submission = validated_submission(**fields)
    except ValueError as exc:
        return page(request, "intake.html", status=422, fields=fields, **customer_context(language, str(exc)))
    receipt = await run_in_threadpool(create_ticket, database(request), request.app.state.classifier, submission)
    language = customer_context(language)["customer_language"]
    return RedirectResponse(f"/customer/{receipt.token}?lang={language}", 303)


def customer_ticket_row(request: Request, token: str):
    with database(request).connect() as db:
        ticket = db.execute("SELECT * FROM tickets WHERE access_hash = ?", (digest(token),)).fetchone()
    if not ticket:
        raise HTTPException(404, "This private ticket link could not be found.")
    return ticket


def customer_page(request: Request, token: str, language: str, *, error=None, body=""):
    ticket = customer_ticket_row(request, token)
    with database(request).connect() as db:
        messages = thread(db, ticket["id"], public_only=True)
    return page(request, "customer.html", status=422 if error else 200, ticket=ticket, messages=messages, token=token,
                action_id=secrets.token_urlsafe(18), body=body, **customer_context(language, error))


@router.get("/customer/{token}")
def customer_ticket(request: Request, token: str, lang: str = "en"):
    return customer_page(request, token, lang)


@router.post("/customer/{token}")
async def customer_message(request: Request, token: str):
    may_post(request, "customer-reply", 20, 600)
    ticket = customer_ticket_row(request, token)
    form = await request.form(max_files=0, max_fields=4)
    language = customer_context(str(form.get("ui_language", "en")))["customer_language"]
    body = str(form.get("body", ""))

    def tell_assignee(db):
        notify(db, [ticket["assignee_id"]], ticket["id"], f"The customer replied on {ticket['reference']}.")

    try:
        append_message(database(request), ticket["id"], user_id=None, body=body, internal=False,
                       action_id=str(form.get("action_id", "")), on_insert=tell_assignee)
    except ValueError as exc:
        return customer_page(request, token, language, error=str(exc), body=body)
    return RedirectResponse(f"/customer/{token}?lang={language}", 303)
