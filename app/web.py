"""Request helpers shared by the route modules."""

import hmac

from fastapi import HTTPException, Request

from .auth import rate_allowed
from .db import Database
from .settings import Settings
from .teams import unread_count


MAX_UPLOAD_BYTES = 1_500_000


def database(request: Request) -> Database:
    return request.app.state.database


def settings(request: Request) -> Settings:
    return request.app.state.settings


def page(request: Request, template: str, *, status: int = 200, **context):
    staff = request.state.staff
    if staff:
        with database(request).connect() as db:
            context.setdefault("unread", unread_count(db, staff["id"]))
    return request.app.state.templates.TemplateResponse(request, template, context, status_code=status)


def require_staff(request: Request, *, admin: bool = False) -> dict:
    staff = request.state.staff
    if not staff:
        raise HTTPException(401, "Sign in to open the staff workspace.")
    if admin and staff["role"] != "admin":
        raise HTTPException(403, "Only administrators can open this page.")
    return staff


async def staff_form(request: Request, *, admin: bool = False, max_fields: int = 16):
    """Read a signed-in staff form after checking its CSRF token."""
    staff = require_staff(request, admin=admin)
    form = await request.form(max_files=1, max_fields=max_fields, max_part_size=MAX_UPLOAD_BYTES)
    token = str(form.get("csrf", ""))
    if not hmac.compare_digest(token.encode(), request.state.csrf.encode()):
        raise HTTPException(403, "Reload this page before trying again.")
    return staff, form


def may_post(request: Request, scope: str, limit: int, seconds: int) -> None:
    client = request.client.host if request.client else "unknown"
    if not rate_allowed(database(request), scope, client, limit=limit, seconds=seconds):
        raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")


def form_int(form, key: str) -> int | None:
    try:
        return int(str(form.get(key, "")))
    except ValueError:
        return None
