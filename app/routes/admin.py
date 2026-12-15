"""JSON import, reports, routing rules, and share rules."""

import json
from datetime import date

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from ..intake import create_ticket, validated_submission
from ..reports import summarize
from ..routing import CATEGORIES, LANGUAGES, MATCH_FIELDS, QUEUES, SCRIPTS, URGENCIES, select_route
from ..teams import SHARE_RULE_FIELDS, share_rules
from ..tickets import audit
from ..web import MAX_UPLOAD_BYTES, database, form_int, page, require_staff, staff_form


router = APIRouter()
LABELS = {"language": LANGUAGES, "script": SCRIPTS, "category": CATEGORIES, "urgency": URGENCIES}
MAX_IMPORT_ROWS = 100


# Import ---------------------------------------------------------------------

@router.get("/staff/import")
def import_page(request: Request):
    require_staff(request)
    return page(request, "import.html", pasted="", results=[])


@router.post("/staff/import")
async def import_messages(request: Request):
    staff, form = await staff_form(request)
    paste = str(form.get("payload", ""))
    upload = form.get("file")
    try:
        if getattr(upload, "filename", ""):
            try:
                raw = await upload.read(MAX_UPLOAD_BYTES + 1)
            finally:
                await upload.close()
        else:
            raw = paste.encode("utf-8")
        if len(raw) > MAX_UPLOAD_BYTES:
            raise ValueError("Upload a JSON batch smaller than 1.5 MB.")
        payload = json.loads(raw.decode("utf-8-sig"))
        messages = payload.get("messages") if isinstance(payload, dict) else None
        if not isinstance(messages, list) or not 1 <= len(messages) <= MAX_IMPORT_ROWS:
            raise ValueError("Include 1 to 100 rows in a messages array.")
    except (UnicodeError, json.JSONDecodeError):
        return page(request, "import.html", status=422, pasted=paste, results=[], error="Enter or upload valid UTF-8 JSON.")
    except ValueError as exc:
        return page(request, "import.html", status=422, pasted=paste, results=[], error=str(exc))
    results = []
    for number, row in enumerate(messages, 1):
        try:
            if not isinstance(row, dict):
                raise ValueError("The row must be an object.")
            submission = validated_submission(row.get("from"), row.get("subject"), row.get("body"), "json", row.get("message_id"))
            receipt = await run_in_threadpool(create_ticket, database(request), request.app.state.classifier, submission)
        except ValueError as exc:
            results.append({"row": number, "error": str(exc)})
            continue
        # Show the reference and customer link only to people who can open the routed ticket.
        can_open = staff["role"] == "admin" or receipt.queue in staff["teams"]
        results.append({"row": number, "queue": receipt.queue, "reference": receipt.reference if can_open else None,
                        "token": receipt.token if can_open else None, "repeat": receipt.token is None})
    return page(request, "import.html", pasted=paste, results=results)


# Reports --------------------------------------------------------------------

@router.get("/staff/reports")
def reports_page(request: Request, start: str = "", end: str = ""):
    require_staff(request)
    try:
        start, end = (date.fromisoformat(value).isoformat() if value else None for value in (start, end))
    except ValueError:
        raise HTTPException(422, "Enter a valid date range.") from None
    if start and end and start > end:
        raise HTTPException(422, "The start date must come before the end date.")
    with database(request).connect() as db:
        result = summarize(db, start, end)
    return page(request, "reports.html", result=result, start=start, end=end)


# Routing and share rules -----------------------------------------------------

SAVED = {
    "threshold": "Confidence threshold saved.", "save": "Routing rule saved.", "delete": "Routing rule removed.",
    "share_save": "Share rule saved.", "share_delete": "Share rule removed.",
}


def routing_page(request: Request, *, error=None, saved=None, preview=None, subject="", body=""):
    with database(request).connect() as db:
        settings_row = db.execute("SELECT * FROM routing_settings WHERE id = 1").fetchone()
        rules = db.execute("SELECT * FROM routing_rules ORDER BY priority, id").fetchall()
        sharing = share_rules(db)
    return page(request, "routing.html", status=422 if error else 200, rules=rules, settings_row=settings_row, error=error,
                saved=saved, preview=preview, subject=subject, body=body, share_rules=sharing, share_fields=SHARE_RULE_FIELDS)


@router.get("/staff/routing")
def routing_settings(request: Request, saved: str = ""):
    require_staff(request, admin=True)
    return routing_page(request, saved=SAVED.get(saved))


def save_share_rule(db, form, rule_id: int | None) -> str:
    filters = {key: str(form.get(key, "")) or None for key in SHARE_RULE_FIELDS}
    team = str(form.get("team", ""))
    if team not in QUEUES:
        raise ValueError("Choose a team to share with.")
    if any(value and value not in LABELS[key] for key, value in filters.items()):
        raise ValueError("Choose a valid condition for each field.")
    if not any(filters.values()):
        raise ValueError("Choose at least one condition so the team is not told about every ticket.")
    values = (*filters.values(), team, int(form.get("enabled") == "on"))
    if rule_id:
        db.execute("UPDATE share_rules SET language = ?, category = ?, urgency = ?, team = ?, enabled = ? WHERE id = ?", (*values, rule_id))
    else:
        db.execute("INSERT INTO share_rules(language, category, urgency, team, enabled) VALUES (?, ?, ?, ?, ?)", values)
    return f"Saved share rule for {QUEUES[team]}"


def save_routing_rule(db, form, rule_id: int | None) -> str:
    name = str(form.get("name", "")).strip()
    priority = form_int(form, "priority")
    filters = {key: str(form.get(key, "")) or None for key in MATCH_FIELDS}
    queue = str(form.get("queue", ""))
    if not name or len(name) > 70 or queue not in QUEUES or priority is None or not 0 <= priority <= 9999:
        raise ValueError("Enter a rule name, priority between 0 and 9,999, and destination queue.")
    if any(value and value not in LABELS[key] for key, value in filters.items()):
        raise ValueError("Choose a valid condition for each field.")
    values = (name, priority, int(form.get("enabled") == "on"), *filters.values(), queue)
    if rule_id:
        db.execute("UPDATE routing_rules SET name=?, priority=?, enabled=?, language=?, script=?, category=?, urgency=?, queue=? WHERE id=?", (*values, rule_id))
    else:
        db.execute("INSERT INTO routing_rules(name, priority, enabled, language, script, category, urgency, queue) VALUES (?,?,?,?,?,?,?,?)", values)
    return f"Saved rule {name}"


@router.post("/staff/routing")
async def edit_routing(request: Request):
    staff, form = await staff_form(request, admin=True)
    action = str(form.get("action", ""))
    if action == "preview":
        subject, body = str(form.get("subject", "")).strip(), str(form.get("body", ""))
        if not 1 <= len(subject) <= 160 or not body.strip() or len(body) > 6000:
            return routing_page(request, error="Enter a subject and message to preview.", subject=subject, body=body)
        prediction = await run_in_threadpool(request.app.state.classifier.predict, subject, body)
        with database(request).connect() as db:
            threshold = db.execute("SELECT threshold FROM routing_settings WHERE id = 1").fetchone()[0]
            active_rules = [dict(rule) for rule in db.execute("SELECT * FROM routing_rules WHERE enabled = 1 ORDER BY priority, id")]
        preview = select_route(prediction, subject, body, active_rules, threshold)
        return routing_page(request, preview=preview, subject=subject, body=body)
    rule_id = form_int(form, "rule_id") or None
    try:
        with database(request).connect(write=True) as db:
            if action == "threshold":
                try:
                    threshold = float(str(form.get("threshold", "")))
                except ValueError:
                    threshold = -1
                if not 0 <= threshold <= 1:
                    raise ValueError("Confidence must be between 0 and 1.")
                db.execute("UPDATE routing_settings SET threshold = ? WHERE id = 1", (threshold,))
                detail = f"Confidence threshold set to {threshold:.2f}"
            elif action == "save":
                detail = save_routing_rule(db, form, rule_id)
            elif action == "delete":
                db.execute("DELETE FROM routing_rules WHERE id = ?", (rule_id,))
                detail = f"Removed rule {rule_id}"
            elif action == "share_save":
                detail = save_share_rule(db, form, rule_id)
            elif action == "share_delete":
                db.execute("DELETE FROM share_rules WHERE id = ?", (rule_id,))
                detail = f"Removed share rule {rule_id}"
            else:
                raise ValueError("Choose a routing action.")
            if action in ("threshold", "save", "delete"):
                db.execute("UPDATE routing_settings SET revision = revision + 1 WHERE id = 1")
            audit(db, None, staff["id"], "Routing settings updated", detail)
    except ValueError as exc:
        return routing_page(request, error=str(exc))
    return RedirectResponse(f"/staff/routing?saved={action}", 303)
