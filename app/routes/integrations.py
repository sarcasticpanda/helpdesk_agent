"""The Integrations page: admins add connections for outside systems, set their webhook addresses, and watch deliveries."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse, RedirectResponse

from ..errors import Invalid, NotFound
from ..integrations import (connection_row, create_connection, list_connections, recent_deliveries, replace_secret,
                            retry_delivery, revoke_connection, set_webhook)
from ..settings import ROOT
from ..web import SQLITE_INT, acting_staff, database, form_text, page, require_staff, settings, staff_form


router = APIRouter()
GUIDE_URL = "/staff/integrations/api-guide"  # served from docs/API.md, so it works offline and in Docker
GUIDE_FILE = ROOT / "docs" / "API.md"
NOTICES = {
    "webhook": "Webhook address saved. Deliveries keep the same signing secret.",
    "removed": "Webhook address removed. Replies on this connection's tickets are no longer sent to it.",
    "revoked": "Connection revoked. Its key stopped working, and its waiting deliveries will not be sent.",
    "retried": "Delivery queued again. It is sent within a few seconds.",
}


def integrations_page(request: Request, *, notice=None, error=None, error_at=None, issued=None, typed=None):
    """The page. ``error_at`` names the form an error came from (``add`` or ``webhook-3``); ``issued`` is a key or secret to show once."""
    require_staff(request, admin=True)
    with database(request).connect() as db:
        connections = list_connections(db)
        deliveries = recent_deliveries(db)
    places = {"add", *(f"webhook-{connection['id']}" for connection in connections)}
    if error_at not in places:
        error_at = None  # the error shows at the top of the page instead
    return page(request, "integrations.html", status=422 if error else 200, connections=connections, deliveries=deliveries,
                notice=notice, error=error, error_at=error_at, issued=issued, typed=typed or {},
                api_base=settings(request).public_url + "/api/v1", guide_url=GUIDE_URL)


async def admin_action(request: Request, action, *, place: str | None = None):
    """Run one change in a write transaction as a fresh admin. Returns (result, None), or (None, the page with the error)."""
    staff, form = await staff_form(request, admin=True)
    try:
        with database(request).connect(write=True) as db:
            staff = acting_staff(db, staff)
            if staff["role"] != "admin":
                raise HTTPException(403, "Only administrators can open this page.")
            return action(db, staff, form), None
    except Invalid as exc:
        typed = {"name": form_text(form, "name"), "webhook_url": form_text(form, "webhook_url")}
        return None, integrations_page(request, error=str(exc), error_at=place, typed=typed)


def known(number: int) -> int:
    if number not in SQLITE_INT:
        raise NotFound("This connection could not be found.")
    return number


@router.get("/staff/integrations")
def integrations(request: Request, done: str = ""):
    return integrations_page(request, notice=NOTICES.get(done))


@router.post("/staff/integrations")
async def add_connection(request: Request):
    def action(db, staff, form):
        name = form_text(form, "name")
        connection_id, key = create_connection(db, staff, name)
        return {"kind": "key", "connection_id": connection_id, "name": connection_row(db, connection_id)["name"], "value": key}

    issued, failure = await admin_action(request, action, place="add")
    # Show the key once, in this answer. It is never stored in plain text or put in a URL.
    return failure or integrations_page(request, issued=issued)


@router.post("/staff/integrations/{connection_id}/webhook")
async def save_webhook(request: Request, connection_id: int):
    known(connection_id)

    def action(db, staff, form):
        url = form_text(form, "webhook_url")
        secret = set_webhook(db, staff, connection_id, url)
        return {"kind": "secret", "connection_id": connection_id, "name": connection_row(db, connection_id)["name"], "value": secret,
                "cleared": not url}

    result, failure = await admin_action(request, action, place=f"webhook-{connection_id}")
    if failure:
        return failure
    if result["value"]:
        return integrations_page(request, issued=result)
    return RedirectResponse(f"/staff/integrations?done={'removed' if result['cleared'] else 'webhook'}#connection-{connection_id}", 303)


@router.post("/staff/integrations/{connection_id}/secret")
async def new_secret(request: Request, connection_id: int):
    known(connection_id)

    def action(db, staff, form):
        secret = replace_secret(db, staff, connection_id)
        return {"kind": "secret", "connection_id": connection_id, "name": connection_row(db, connection_id)["name"], "value": secret,
                "replaced": True}

    issued, failure = await admin_action(request, action, place=f"webhook-{connection_id}")
    return failure or integrations_page(request, issued=issued)


@router.post("/staff/integrations/{connection_id}/revoke")
async def revoke(request: Request, connection_id: int):
    known(connection_id)
    _, failure = await admin_action(request, lambda db, staff, form: revoke_connection(db, staff, connection_id))
    return failure or RedirectResponse(f"/staff/integrations?done=revoked#connection-{connection_id}", 303)


@router.post("/staff/integrations/deliveries/{delivery_id}/retry")
async def retry(request: Request, delivery_id: int):
    if delivery_id not in SQLITE_INT:
        raise NotFound("This delivery could not be found.")
    _, failure = await admin_action(request, lambda db, staff, form: retry_delivery(db, staff, delivery_id))
    return failure or RedirectResponse("/staff/integrations?done=retried#deliveries", 303)


@router.get("/staff/integrations/api-guide")
def api_guide(request: Request):
    """The developer guide for the API and webhooks, as plain text, for admins."""
    require_staff(request, admin=True)
    if not GUIDE_FILE.is_file():
        raise HTTPException(status_code=404)
    return PlainTextResponse(GUIDE_FILE.read_text(encoding="utf-8"), media_type="text/plain; charset=utf-8")
