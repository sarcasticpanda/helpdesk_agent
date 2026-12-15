"""Staff sign-in, sign-out, and the personal account page."""

import hmac
import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from ..auth import SESSION_COOKIE, SESSION_SECONDS, digest, sign_in
from ..people import MIN_PASSWORD, change_own_password
from ..web import database, may_post, page, require_staff, settings, staff_form


router = APIRouter()


@router.get("/staff/sign-in")
def signin_page(request: Request):
    if request.state.staff:
        return RedirectResponse("/staff/queues", 303)
    challenge = secrets.token_urlsafe(24)
    response = page(request, "sign_in.html", challenge=challenge)
    response.set_cookie("helpdesk_signin", challenge, httponly=True, secure=settings(request).secure_cookies, samesite="strict", max_age=600)
    return response


@router.post("/staff/sign-in")
async def signin(request: Request):
    may_post(request, "sign-in", 10, 600)
    form = await request.form(max_files=0, max_fields=4)
    challenge = request.cookies.get("helpdesk_signin", "")
    expected = str(form.get("challenge", ""))
    if not challenge or not hmac.compare_digest(challenge.encode(), expected.encode()):
        raise HTTPException(403, "Reload the sign-in page before trying again.")
    username, password = str(form.get("username", "")).strip().lower(), str(form.get("password", ""))
    session = sign_in(database(request), username, password) if len(username) <= 100 and len(password) <= 1024 else None
    if not session:
        return page(request, "sign_in.html", status=422, challenge=challenge, error="The username or password was incorrect.")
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
    return response


@router.get("/staff/account")
def account_page(request: Request, saved: str = ""):
    require_staff(request)
    return page(request, "account.html", saved=saved == "1", min_password=MIN_PASSWORD)


@router.post("/staff/account")
async def change_password(request: Request):
    staff, form = await staff_form(request)
    try:
        with database(request).connect(write=True) as db:
            change_own_password(
                db, staff, str(form.get("current", "")), str(form.get("new", "")), str(form.get("confirm", "")),
                keep_token_hash=digest(request.cookies.get(SESSION_COOKIE, "")),
            )
    except ValueError as exc:
        return page(request, "account.html", status=422, error=str(exc), min_password=MIN_PASSWORD)
    return RedirectResponse("/staff/account?saved=1", 303)
