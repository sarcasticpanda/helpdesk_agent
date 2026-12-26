"""Saved replies: every staff member reads the list, and admins add, edit, and remove replies."""

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from ..display import writing_form
from ..errors import Invalid
from ..replies import FORM_KEYS, FORM_LABELS, MAX_BODY, MAX_TITLE, delete_reply, form_key, list_replies, save_reply
from ..web import acting_staff, database, form_text, page, require_staff, staff_form


router = APIRouter()
SAVED = {"added": "Saved reply added.", "updated": "Saved reply updated.", "removed": "Saved reply removed."}
FORM_OPTIONS = {form_key(*form): label for form, label in FORM_LABELS.items()}


def typed_fields(form) -> dict:
    """The submitted reply. A refused form shows these values again, so nothing typed is lost."""
    key = form_text(form, "writing_form")
    language, script = FORM_KEYS.get(key, (None, None))
    return {"title": form_text(form, "title"), "body": form_text(form, "body", multiline=True), "form_key": key,
            "language": language, "script": script, "category": form_text(form, "category"), "team": form_text(form, "team")}


def replies_page(request: Request, *, error=None, saved=None, saved_at=None, editing=None, typed=None):
    """The list, grouped by writing form. ``editing`` is the reply id (or ``new``) whose form was refused."""
    staff = require_staff(request)
    with database(request).connect() as db:
        replies = list_replies(db, staff)
    groups = [{"key": form_key(*form), "label": label, "name": writing_form(*form),
               "replies": [reply for reply in replies if (reply["language"], reply["script"]) == form]}
              for form, label in FORM_LABELS.items()]
    return page(request, "replies.html", status=422 if error else 200, groups=groups, error=error, saved=saved, saved_at=saved_at, editing=editing,
                typed=typed or {}, form_options=FORM_OPTIONS, max_title=MAX_TITLE, max_body=MAX_BODY)


@router.get("/staff/replies")
def replies_list(request: Request, saved: str = "", at: str = ""):
    # "at" names the reply just saved, so its notice shows beside it instead of above the fold. Anything else is ignored.
    reply_id = int(at) if at.isascii() and at.isdigit() and len(at) < 10 else None
    return replies_page(request, saved=SAVED.get(saved), saved_at=reply_id or None)


@router.post("/staff/replies")
async def add_reply(request: Request):
    staff, form = await staff_form(request)
    fields = typed_fields(form)
    try:
        with database(request).connect(write=True) as db:
            reply_id = save_reply(db, acting_staff(db, staff), None, fields)
    except Invalid as exc:
        return replies_page(request, error=str(exc), editing="new", typed=fields)
    return RedirectResponse(f"/staff/replies?saved=added&at={reply_id}#reply-{reply_id}", 303)


@router.post("/staff/replies/{reply_id}")
async def edit_reply(request: Request, reply_id: int):
    staff, form = await staff_form(request)
    fields = typed_fields(form)
    try:
        with database(request).connect(write=True) as db:
            save_reply(db, acting_staff(db, staff), reply_id, fields)
    except Invalid as exc:
        return replies_page(request, error=str(exc), editing=reply_id, typed=fields)
    return RedirectResponse(f"/staff/replies?saved=updated&at={reply_id}#reply-{reply_id}", 303)


@router.post("/staff/replies/{reply_id}/delete")
async def remove_reply(request: Request, reply_id: int):
    staff, _ = await staff_form(request)
    with database(request).connect(write=True) as db:
        delete_reply(db, acting_staff(db, staff), reply_id)
    return RedirectResponse("/staff/replies?saved=removed", 303)
