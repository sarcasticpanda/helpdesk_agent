"""Staff sign-in, sign-out, and the personal account page."""

import hmac
import logging
import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from ..auth import SESSION_COOKIE, SESSION_SECONDS, digest, rate_allowed, rate_refund, sign_in
from ..errors import Invalid
from ..people import MAX_PASSWORD, MIN_PASSWORD, change_own_password
from ..web import acting_staff, database, form_raw, form_text, may_post, page, require_staff, settings, staff_form


LOGGER = logging.getLogger("helpdesk")
router = APIRouter()


def password_field(message: str) -> str | None:
    """The password field an account error is about, so the page can mark it."""
    if message == "Your current password was incorrect.":
        return "current"
    if message == "The new passwords don't match.":
        return "confirm"
    if message.startswith(("Use a new password", "Choose a password different")):
        return "new"
    return None


@router.get("/staff/sign-in")
def signin_page(request: Request):
    if request.state.staff:
        return RedirectResponse("/staff/queues", 303)
    challenge = secrets.token_urlsafe(24)
    response = page(request, "sign_in.html", challenge=challenge)
    response.set_cookie("helpdesk_signin", challenge, httponly=True, secure=settings(request).secure_cookies, samesite="strict", max_age=600)
    return response


# Failed sign-ins allowed in ten minutes: per username from one address, and for the whole address. Successful
# sign-ins don't count, so one person's typos can't lock out colleagues who share an office address, and guessing
# many usernames still hits the address limit. A looser limit on every attempt stops floods.
FAILED_PER_USERNAME, FAILED_PER_ADDRESS, SIGN_IN_WINDOW = 10, 50, 600


@router.post("/staff/sign-in")
async def signin(request: Request):
    may_post(request, "sign-in", 100, SIGN_IN_WINDOW)
    form = await request.form(max_files=0, max_fields=4)
    challenge = request.cookies.get("helpdesk_signin", "")
    expected = form_text(form, "challenge")
    if not challenge or not hmac.compare_digest(challenge.encode(), expected.encode()):
        raise HTTPException(403, "Reload the sign-in page before trying again.")
    username, password = form_text(form, "username").lower(), form_raw(form, "password")
    client = request.client.host if request.client else "unknown"
    failures = {"sign-in-failed": client, "sign-in-failed-user": f"{client} {username[:100]}"}
    limits = {"sign-in-failed": FAILED_PER_ADDRESS, "sign-in-failed-user": FAILED_PER_USERNAME}
    # Each attempt counts as a failure before the password is checked, and a correct password takes it back.
    allowed = [rate_allowed(database(request), scope, key, limit=limits[scope], seconds=SIGN_IN_WINDOW) for scope, key in failures.items()]
    if not all(allowed):
        raise HTTPException(429, "Too many failed sign-ins. Wait a few minutes and try again.")
    valid_size = len(username) <= 100 and len(password) <= MAX_PASSWORD
    # Password hashing is deliberately slow, so keep it off the event loop.
    session = await run_in_threadpool(sign_in, database(request), username, password) if valid_size else None
    if not session:
        # The typed username is not logged: people sometimes type a password into that box.
        LOGGER.warning("sign-in failed client=%s", request.client.host if request.client else "-")
        return page(request, "sign_in.html", status=422, challenge=challenge, error="The username or password was incorrect.",
                    username=username[:100])  # kept, so only the password needs typing again
    for scope, key in failures.items():
        rate_refund(database(request), scope, key, seconds=SIGN_IN_WINDOW)
    response = RedirectResponse("/staff/queues", 303)
    response.set_cookie(SESSION_COOKIE, session, httponly=True, secure=settings(request).secure_cookies, samesite="lax", max_age=SESSION_SECONDS)
    response.delete_cookie("helpdesk_signin")
    return response


@router.post("/staff/sign-out")
async def signout(request: Request):
    await staff_form(request)
    with database(request).connect(write=True) as db:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (digest(request.cookies[SESSION_COOKIE]),))
    response = RedirectResponse("/staff/sign-in", 303)
    response.delete_cookie(SESSION_COOKIE)
    # Unsent replies kept in this browser can hold customer details, so they go with the session on shared computers.
    response.headers["Clear-Site-Data"] = '"storage"'
    return response


@router.get("/staff/account")
def account_page(request: Request, saved: str = ""):
    require_staff(request)
    return page(request, "account.html", saved=saved == "1", min_password=MIN_PASSWORD)


@router.post("/staff/account")
async def change_password(request: Request):
    staff, form = await staff_form(request)
    current, new, confirm = form_raw(form, "current"), form_raw(form, "new"), form_raw(form, "confirm")
    keep = digest(request.cookies.get(SESSION_COOKIE, ""))

    def save():
        with database(request).connect(write=True) as db:
            change_own_password(db, acting_staff(db, staff), current, new, confirm, keep_token_hash=keep)

    try:
        await run_in_threadpool(save)
    except Invalid as exc:
        return page(request, "account.html", status=422, error=str(exc), error_field=password_field(str(exc)), min_password=MIN_PASSWORD)
    return RedirectResponse("/staff/account?saved=1", 303)
