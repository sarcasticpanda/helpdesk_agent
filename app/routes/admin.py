"""JSON import, reports, routing rules, and share rules."""

import json
import logging
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from ..audit import audit
from ..customer_copy import customer_link
from ..errors import Invalid
from ..intake import ReusedMessageId, create_ticket, validated_submission
from ..reports import InvalidRange, csv_filename, duration_text, parse_range, range_text, scope_text, summarize, tickets_csv
from ..routing import MATCH_FIELDS, delete_rule, load_policy, save_rule, select_route, set_threshold
from ..teams import SHARE_RULE_FIELDS, delete_share_rule, save_share_rule, share_rules
from ..text import clean_text
from ..web import MAX_UPLOAD_BYTES, acting_staff, database, form_int, form_text, page, require_staff, staff_form


LOGGER = logging.getLogger("helpdesk")
router = APIRouter()
MAX_IMPORT_ROWS = 100


# Import ---------------------------------------------------------------------

def parse_batch(raw: bytes) -> list:
    if len(raw) > MAX_UPLOAD_BYTES:
        raise Invalid("Upload a JSON batch smaller than 1.5 MB.")
    try:
        payload = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeError, ValueError, RecursionError):  # ValueError covers bad JSON and integers too long to read
        raise Invalid("Enter or upload valid UTF-8 JSON.") from None
    messages = payload.get("messages") if isinstance(payload, dict) else None
    if not isinstance(messages, list) or not 1 <= len(messages) <= MAX_IMPORT_ROWS:
        raise Invalid("Include 1 to 100 rows in a messages array.")
    return messages


@router.get("/staff/import")
def import_page(request: Request):
    require_staff(request)
    return page(request, "import.html", pasted="", results=[])


@router.post("/staff/import")
async def import_messages(request: Request):
    staff, form = await staff_form(request)
    paste = form_text(form, "payload", multiline=True)
    upload = form.get("file")
    try:
        if getattr(upload, "filename", ""):
            try:
                raw = await upload.read(MAX_UPLOAD_BYTES + 1)
            finally:
                await upload.close()
        else:
            raw = paste.encode("utf-8")
        messages = parse_batch(raw)
    except Invalid as exc:
        return page(request, "import.html", status=422, pasted=paste, results=[], error=str(exc))

    def can_open(queue: str) -> bool:
        """Only people who can open the routed ticket see its reference, queue, and customer link."""
        return staff["role"] == "admin" or queue in staff["teams"]

    results = []
    for number, row in enumerate(messages, 1):
        try:
            if not isinstance(row, dict):
                raise Invalid("The row must be an object.")
            submission = validated_submission(clean_text(row.get("from")), clean_text(row.get("subject")),
                                              clean_text(row.get("body"), multiline=True), "json", clean_text(row.get("message_id")) or None)
            receipt = await run_in_threadpool(create_ticket, database(request), request.app.state.classifier, submission)
        except ReusedMessageId as exc:
            # Someone who can't open that ticket gets the plain repeat answer, so they can't test what it holds.
            results.append({"row": number, "error": str(exc)} if can_open(exc.queue) else {"row": number, "repeat": True})
            continue
        except Invalid as exc:
            results.append({"row": number, "error": str(exc)})
            continue
        shown = can_open(receipt.queue)
        repeat = receipt.token is None
        results.append({
            "row": number, "repeat": repeat, "reference": receipt.reference if shown else None,
            "queue": receipt.queue if shown or not repeat else None,
            "link": customer_link(receipt.token, receipt.language) if shown and receipt.token else None,
        })
    LOGGER.info("import finished user=%s rows=%s created=%s repeats=%s errors=%s", staff["username"], len(results),
                sum(1 for row in results if row.get("link")), sum(1 for row in results if row.get("repeat")),
                sum(1 for row in results if row.get("error")))
    return page(request, "import.html", pasted=paste, results=results)


# Reports --------------------------------------------------------------------

def report_dates(request: Request, staff: dict, start: str, end: str):
    """The checked date range, or the reports page with the date error next to the filter."""
    try:
        return parse_range(start, end), None
    except InvalidRange as exc:
        # Put back what was typed, cut short. Browsers empty a date box with a bad value, so the message repeats it too.
        error_page = page(request, "reports.html", status=422, result=None, start=start[:40], end=end[:40],
                          date_error=str(exc), bad_fields=exc.fields, scope=scope_text(staff))
        return (None, None), error_page


@router.get("/staff/reports")
def reports_page(request: Request, start: str = "", end: str = ""):
    staff = require_staff(request)
    (start, end), error_page = report_dates(request, staff, start, end)
    if error_page:
        return error_page
    with database(request).connect() as db:
        result = summarize(db, start, end, staff=staff)
    query = urlencode({key: value for key, value in (("start", start), ("end", end)) if value})
    return page(request, "reports.html", result=result, start=start, end=end, scope=scope_text(staff),
                range_text=range_text(start, end), csv_url="/staff/reports.csv" + (f"?{query}" if query else ""),
                duration=duration_text)


@router.get("/staff/reports.csv")
def reports_csv(request: Request, start: str = "", end: str = ""):
    staff = require_staff(request)
    (start, end), error_page = report_dates(request, staff, start, end)
    if error_page:
        return error_page
    with database(request).connect() as db:
        text, rows = tickets_csv(db, start, end, staff=staff)
    LOGGER.info("report exported user=%s rows=%s", staff["username"], rows)
    return Response(text.encode("utf-8"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{csv_filename(start, end)}"'})


# Routing and share rules -----------------------------------------------------

SAVED = {
    "threshold": "Confidence threshold saved.", "save": "Routing rule saved.", "delete": "Routing rule removed.",
    "share_save": "Share rule saved.", "share_delete": "Share rule removed.",
}
RULE_FIELDS = ("name", "priority", "queue", *MATCH_FIELDS)


def routing_page(request: Request, *, error=None, error_at=None, error_field=None, draft=None, saved=None, preview=None,
                 subject="", body="", add_open=False):
    """The routing page. ``error_at`` names the form an error belongs to, so the page shows it there and keeps what was typed."""
    with database(request).connect() as db:
        settings_row = db.execute("SELECT * FROM routing_settings WHERE id = 1").fetchone()
        rules = db.execute("SELECT * FROM routing_rules ORDER BY priority, id").fetchall()
        sharing = share_rules(db)
    forms = {"threshold", "preview", "new-rule", "new-share", *(f"rule-{rule['id']}" for rule in rules),
             *(f"share-{rule['id']}" for rule in sharing)}
    if error_at not in forms:
        error_at = error_field = None  # the error shows at the top of the page instead
    return page(request, "routing.html", status=422 if error else 200, rules=rules, settings_row=settings_row, error=error,
                error_at=error_at, error_field=error_field, draft=draft or {}, saved=saved, preview=preview, subject=subject,
                body=body, share_rules=sharing, share_fields=SHARE_RULE_FIELDS, add_open=add_open)


@router.get("/staff/routing")
def routing_settings(request: Request, saved: str = "", add: str = ""):
    require_staff(request, admin=True)
    return routing_page(request, saved=SAVED.get(saved), add_open=add == "rule")


def apply_routing_action(db, action: str, form) -> str:
    rule_id = form_int(form, "rule_id")  # the new-rule forms send 0
    if rule_id is None and form_text(form, "rule_id"):
        raise Invalid("Choose a valid rule.")  # otherwise a garbled id would save a second copy of the rule
    enabled = form_text(form, "enabled") == "on"
    if action == "threshold":
        try:
            threshold = float(form_text(form, "threshold"))
        except ValueError:
            raise Invalid("Confidence must be between 0 and 1.") from None
        return set_threshold(db, threshold)
    if action == "save":
        filters = {key: form_text(form, key) or None for key in MATCH_FIELDS}
        return save_rule(db, rule_id, form_text(form, "name"), form_int(form, "priority"), enabled, filters, form_text(form, "queue"))
    if action == "delete":
        return delete_rule(db, rule_id)
    if action == "share_save":
        filters = {key: form_text(form, key) or None for key in SHARE_RULE_FIELDS}
        return save_share_rule(db, rule_id, filters, form_text(form, "team"), enabled)
    if action == "share_delete":
        return delete_share_rule(db, rule_id)
    raise Invalid("Choose a routing action.")


def failed_form(action: str, form) -> tuple[str | None, dict]:
    """The form a failed action came from and what was typed into it, so the page shows the error there and keeps the input."""
    if action == "threshold":
        return "threshold", {}
    kind = {"save": "rule", "delete": "rule", "share_save": "share", "share_delete": "share"}.get(action)
    rule_id = form_int(form, "rule_id")
    if not kind or (rule_id is None and form_text(form, "rule_id")):
        return None, {}  # an unknown action or a garbled id: the error shows at the top of the page
    place = f"{kind}-{rule_id}" if rule_id else f"new-{kind}"
    if not action.endswith("save"):
        return place, {}
    fields = RULE_FIELDS if kind == "rule" else (*SHARE_RULE_FIELDS, "team")
    draft = {key: form_text(form, key) for key in fields} | {"enabled": form_text(form, "enabled") == "on"}
    return place, draft | ({"id": rule_id} if rule_id else {})


@router.post("/staff/routing")
async def edit_routing(request: Request):
    staff, form = await staff_form(request, admin=True)
    action = form_text(form, "action")
    if action == "preview":
        subject, body = form_text(form, "subject"), form_text(form, "body", multiline=True)
        if not 1 <= len(subject) <= 160:
            return routing_page(request, error="Enter an example subject of up to 160 characters.", error_at="preview",
                                error_field="subject", subject=subject, body=body)
        if not body.strip() or len(body) > 6000:
            return routing_page(request, error="Enter an example message of up to 6,000 characters.", error_at="preview",
                                error_field="body", subject=subject, body=body)
        prediction = await run_in_threadpool(request.app.state.classifier.predict, subject, body)
        with database(request).connect() as db:
            policy = load_policy(db)
        preview = select_route(prediction, subject, body, policy.rules, policy.threshold)
        return routing_page(request, preview=preview, subject=subject, body=body)
    try:
        with database(request).connect(write=True) as db:
            staff = acting_staff(db, staff)
            if staff["role"] != "admin":
                raise HTTPException(403, "Only administrators can open this page.")
            detail = apply_routing_action(db, action, form)
            audit(db, None, staff["id"], "Routing settings updated", detail)
    except Invalid as exc:
        error_at, draft = failed_form(action, form)
        field = "threshold" if action == "threshold" else getattr(exc, "field", None)
        return routing_page(request, error=str(exc), error_at=error_at, error_field=field, draft=draft)
    return RedirectResponse(f"/staff/routing?saved={action}", 303)
