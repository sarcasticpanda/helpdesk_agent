import hmac
import json
import logging
import secrets
from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from .auth import SESSION_COOKIE, SESSION_SECONDS, bootstrap_staff, csrf_token, current_user, digest, rate_allowed, sign_in
from .classification import Classifier
from .customer_copy import customer_context
from .db import Database
from .drafts import DraftError, generate_draft
from .intake import create_ticket, validated_submission
from .reports import summarize
from .routing import CATEGORIES, LANGUAGES, MATCH_FIELDS, QUEUES, SCRIPTS, URGENCIES, select_route
from .settings import ROOT, Settings
from .sla import sla_text
from .tickets import STATUSES, append_message, audit, thread, updated_deadline


LOGGER = logging.getLogger(__name__)
LABELS = {"language": LANGUAGES, "script": SCRIPTS, "category": CATEGORIES, "urgency": URGENCIES}
MAX_IMPORT_BYTES = 1_500_000
MAX_IMPORT_ROWS = 100


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.load()
    database = Database(settings.database)
    templates = Jinja2Templates(directory=ROOT / "app" / "templates")
    templates.env.globals.update(
        queues=QUEUES, statuses=STATUSES, labels=LABELS, sla_text=sla_text,
        timestamp=lambda value: value[:16].replace("T", " ") + " UTC",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database.initialize()
        bootstrap_staff(database)
        app.state.classifier = Classifier(settings.samples)
        if settings.seed_samples and settings.samples.is_file():
            with database.connect() as db:
                seeded = {row[0] for row in db.execute("SELECT external_id FROM tickets WHERE source = 'sample'")}
            with settings.samples.open(encoding="utf-8") as samples:
                for line in samples:
                    row = json.loads(line)
                    if row["sample_id"] in seeded:
                        continue
                    submission = validated_submission(
                        f"{row['sample_id']}@example.com", row["subject"], row["body"], "sample", row["sample_id"],
                    )
                    create_ticket(database, app.state.classifier, submission)
        LOGGER.info("Helpdesk database initialized")
        yield

    app = FastAPI(title="Deskline Helpdesk", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")

    def page(request, template, *, status=200, **context):
        return templates.TemplateResponse(request, template, context, status_code=status)

    def require_staff(request: Request, *, admin: bool = False):
        staff = request.state.staff
        if not staff:
            raise HTTPException(401, "Sign in to open the staff workspace.")
        if admin and staff["role"] != "admin":
            raise HTTPException(403, "Only administrators can change routing rules.")
        return staff

    async def staff_form(request: Request, *, admin: bool = False):
        staff = require_staff(request, admin=admin)
        form = await request.form(max_files=1, max_fields=16, max_part_size=MAX_IMPORT_BYTES)
        token = str(form.get("csrf", ""))
        if not hmac.compare_digest(token.encode(), request.state.csrf.encode()):
            raise HTTPException(403, "Reload this page before trying again.")
        return staff, form

    def client_ip(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def may_post(request: Request, scope: str, limit: int, seconds: int) -> None:
        if not rate_allowed(database, scope, client_ip(request), limit=limit, seconds=seconds):
            raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")

    def get_staff_ticket(reference: str):
        with database.connect() as db:
            ticket = db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone()
            if not ticket:
                raise HTTPException(404, "That ticket could not be found.")
            return ticket

    def get_customer_ticket(token: str):
        with database.connect() as db:
            ticket = db.execute("SELECT * FROM tickets WHERE access_hash = ?", (digest(token),)).fetchone()
            if not ticket:
                raise HTTPException(404, "This private ticket link could not be found.")
            return ticket

    @app.middleware("http")
    async def page_context(request: Request, call_next):
        length = request.headers.get("content-length", "0")
        if length.isdigit() and int(length) > MAX_IMPORT_BYTES + 16_384:
            return JSONResponse({"detail": "This request is too large."}, status_code=413)
        token = request.cookies.get(SESSION_COOKIE, "")
        request.state.staff = current_user(database, token)
        request.state.csrf = csrf_token(token)
        response = await call_next(request)
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(HTTPException)
    async def browser_error(request: Request, exc: HTTPException):
        if exc.status_code == 401:
            return RedirectResponse("/staff/sign-in", 303)
        return page(request, "error.html", status=exc.status_code, error=exc.detail)

    @app.get("/health")
    def health(request: Request):
        with database.connect() as db:
            db.execute("SELECT 1 FROM tickets LIMIT 1").fetchone()
        return {"status": "ok", "draft_model": settings.drafts_model or None, "dataset_present": settings.samples.is_file()}

    @app.get("/", response_class=HTMLResponse)
    @app.get("/tickets/new", response_class=HTMLResponse)
    def new_ticket(request: Request, lang: str = "en"):
        return page(request, "intake.html", fields={}, **customer_context(lang))

    @app.post("/tickets")
    async def submit_ticket(request: Request):
        may_post(request, "intake", 12, 600)
        form = await request.form(max_files=0, max_fields=5)
        fields = {key: str(form.get(key, "")) for key in ("email", "subject", "body")}
        language = str(form.get("ui_language", "en"))
        try:
            submission = validated_submission(**fields)
        except ValueError as exc:
            return page(request, "intake.html", status=422, fields=fields, **customer_context(language, str(exc)))
        receipt = await run_in_threadpool(create_ticket, database, app.state.classifier, submission)
        language = customer_context(language)["customer_language"]
        return RedirectResponse(f"/customer/{receipt.token}?lang={language}", 303)

    def customer_page(request, token, language, *, error=None, body=""):
        ticket = get_customer_ticket(token)
        with database.connect() as db:
            messages = thread(db, ticket["id"], public_only=True)
        return page(request, "customer.html", status=422 if error else 200, ticket=ticket, messages=messages, token=token,
                    action_id=secrets.token_urlsafe(18), body=body, **customer_context(language, error))

    @app.get("/customer/{token}")
    def customer_ticket(request: Request, token: str, lang: str = "en"):
        return customer_page(request, token, lang)

    @app.post("/customer/{token}")
    async def customer_message(request: Request, token: str):
        may_post(request, "customer-reply", 20, 600)
        ticket = get_customer_ticket(token)
        form = await request.form(max_files=0, max_fields=4)
        language = customer_context(str(form.get("ui_language", "en")))["customer_language"]
        body = str(form.get("body", ""))
        try:
            append_message(database, ticket["id"], user_id=None, body=body, internal=False, action_id=str(form.get("action_id", "")))
        except ValueError as exc:
            return customer_page(request, token, language, error=str(exc), body=body)
        return RedirectResponse(f"/customer/{token}?lang={language}", 303)

    @app.get("/staff/sign-in")
    def signin_page(request: Request):
        if request.state.staff:
            return RedirectResponse("/staff/queues", 303)
        challenge = secrets.token_urlsafe(24)
        response = page(request, "sign_in.html", challenge=challenge)
        response.set_cookie("helpdesk_signin", challenge, httponly=True, secure=settings.secure_cookies, samesite="strict", max_age=600)
        return response

    @app.post("/staff/sign-in")
    async def signin(request: Request):
        may_post(request, "sign-in", 10, 600)
        form = await request.form(max_files=0, max_fields=4)
        challenge = request.cookies.get("helpdesk_signin", "")
        expected = str(form.get("challenge", ""))
        if not challenge or not hmac.compare_digest(challenge.encode(), expected.encode()):
            raise HTTPException(403, "Reload the sign-in page before trying again.")
        username, password = str(form.get("username", "")).strip().lower(), str(form.get("password", ""))
        session = sign_in(database, username, password) if len(username) <= 100 and len(password) <= 1024 else None
        if not session:
            return page(request, "sign_in.html", status=422, challenge=challenge, error="The username or password was incorrect.")
        response = RedirectResponse("/staff/queues", 303)
        response.set_cookie(SESSION_COOKIE, session, httponly=True, secure=settings.secure_cookies, samesite="lax", max_age=SESSION_SECONDS)
        response.delete_cookie("helpdesk_signin")
        return response

    @app.post("/staff/sign-out")
    async def signout(request: Request):
        await staff_form(request)
        with database.connect(write=True) as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (digest(request.cookies[SESSION_COOKIE]),))
        response = RedirectResponse("/staff/sign-in", 303)
        response.delete_cookie(SESSION_COOKIE)
        return response

    @app.get("/staff/queues")
    def queues_page(request: Request, queue: str = "", status: str = "", search: str = "", page_no: int = 1):
        require_staff(request)
        queue = queue if queue in QUEUES else ""
        status = status if status in STATUSES else ""
        search = search.strip()[:100]
        page_no = max(1, min(page_no, 9999))
        query = "WHERE (? = '' OR queue = ?) AND (? = '' OR status = ?) AND (? = '' OR instr(lower(subject), lower(?)) > 0 OR instr(lower(reference), lower(?)) > 0)"
        values = (queue, queue, status, status, search, search, search)
        with database.connect() as db:
            counts = {row["queue"]: row["count"] for row in db.execute("SELECT queue, count(*) AS count FROM tickets WHERE status != 'resolved' GROUP BY queue")}
            result = db.execute(
                f"SELECT * FROM tickets {query} ORDER BY (status = 'resolved'), CASE urgency WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 ELSE 2 END, created_at DESC, id DESC LIMIT 31 OFFSET ?",
                (*values, (page_no - 1) * 30),
            ).fetchall()
        return page(request, "queues.html", tickets=result[:30], counts=counts, active_queue=queue, active_status=status,
                    search=search, page_no=page_no, has_next=len(result) > 30)

    def ticket_page(request, reference, *, error=None, composer="", thread_link=None):
        ticket = get_staff_ticket(reference)
        with database.connect() as db:
            history = db.execute(
                "SELECT event, detail, audit_events.created_at, username FROM audit_events LEFT JOIN staff ON staff.id = audit_events.user_id "
                "WHERE ticket_id = ? ORDER BY audit_events.id DESC", (ticket["id"],),
            ).fetchall()
            messages = thread(db, ticket["id"])
        return page(request, "ticket.html", status=422 if error else 200, ticket=ticket, history=history, messages=messages,
                    prediction=json.loads(ticket["prediction"]), action_id=secrets.token_urlsafe(18), error=error,
                    composer=composer, thread_link=thread_link)

    @app.get("/staff/tickets/{reference}")
    def staff_ticket(request: Request, reference: str):
        require_staff(request)
        return ticket_page(request, reference)

    @app.post("/staff/tickets/{reference}/reply")
    async def staff_reply(request: Request, reference: str):
        staff, form = await staff_form(request)
        ticket = get_staff_ticket(reference)
        body = str(form.get("body", ""))
        try:
            append_message(database, ticket["id"], user_id=staff["id"], body=body,
                           internal=form.get("visibility") == "internal", action_id=str(form.get("action_id", "")))
        except ValueError as exc:
            return ticket_page(request, reference, error=str(exc), composer=body)
        return RedirectResponse(f"/staff/tickets/{reference}", 303)

    @app.post("/staff/tickets/{reference}/draft")
    async def draft_reply(request: Request, reference: str):
        _, form = await staff_form(request)
        may_post(request, "draft", 30, 60)
        ticket = get_staff_ticket(reference)
        composer = str(form.get("body", ""))
        if ticket["language"] not in LANGUAGES:
            return ticket_page(request, reference, error="Choose a reply language in Ticket settings before generating a draft.", composer=composer)
        with database.connect() as db:
            public = thread(db, ticket["id"], public_only=True)
        try:
            draft = await run_in_threadpool(
                generate_draft, public, ticket["language"], ticket["script"], endpoint=settings.drafts_endpoint,
                model=settings.drafts_model, api_key=settings.drafts_api_key, timeout=settings.drafts_timeout,
            )
        except DraftError as exc:
            return ticket_page(request, reference, error=str(exc), composer=composer)
        return ticket_page(request, reference, composer=draft)

    @app.post("/staff/tickets/{reference}/settings")
    async def update_ticket(request: Request, reference: str):
        staff, form = await staff_form(request)
        queue = str(form.get("queue", ""))
        status = str(form.get("status", ""))
        new_labels = {key: str(form.get(key, "")) or None for key in MATCH_FIELDS}
        review_choice = str(form.get("review_queue", ""))
        reason = str(form.get("reason", "")).strip()
        if queue not in QUEUES or status not in STATUSES or (review_choice and review_choice not in QUEUES and review_choice != "handoff"):
            return ticket_page(request, reference, error="Choose a valid queue and status.")
        if any(value and value not in LABELS[key] for key, value in new_labels.items()) or not new_labels["script"]:
            return ticket_page(request, reference, error="Choose valid ticket labels.")
        if len(reason) > 400:
            return ticket_page(request, reference, error="The reason must fit in 400 characters.")
        get_staff_ticket(reference)
        problem = False
        with database.connect(write=True) as db:
            ticket = db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone()
            moved = queue != ticket["queue"]
            review = review_choice if review_choice in QUEUES else (queue if moved and not review_choice else None)
            if (moved or review) and not reason:
                problem = True
            else:
                deadline = updated_deadline(ticket, new_labels["urgency"])
                db.execute("UPDATE tickets SET queue = ?, status = ?, language = ?, script = ?, category = ?, urgency = ?, due_at = ? WHERE id = ?",
                           (queue, status, *new_labels.values(), deadline, ticket["id"]))
                if moved:
                    audit(db, ticket["id"], staff["id"], "Queue changed", f"{QUEUES[ticket['queue']]} → {QUEUES[queue]}. {reason}")
                if review:
                    db.execute("INSERT INTO routing_reviews(ticket_id, user_id, expected_queue, reason, created_at) VALUES (?, ?, ?, ?, datetime('now'))",
                               (ticket["id"], staff["id"], review, reason))
                    audit(db, ticket["id"], staff["id"], "Initial route reviewed", f"Expected {QUEUES[review]}. {reason}")
                if status != ticket["status"]:
                    audit(db, ticket["id"], staff["id"], "Status changed", f"{STATUSES[ticket['status']]} → {STATUSES[status]}")
                if any(ticket[key] != value for key, value in new_labels.items()):
                    audit(db, ticket["id"], staff["id"], "Labels updated", ", ".join(LABELS[key].get(value, "Uncertain") for key, value in new_labels.items()))
        if problem:
            return ticket_page(request, reference, error="Enter a reason for the queue change or route review.")
        return RedirectResponse(f"/staff/tickets/{reference}", 303)

    @app.post("/staff/tickets/{reference}/private-link")
    async def renew_link(request: Request, reference: str):
        staff, _ = await staff_form(request)
        ticket = get_staff_ticket(reference)
        token = secrets.token_urlsafe(32)
        with database.connect(write=True) as db:
            db.execute("UPDATE tickets SET access_hash = ? WHERE id = ?", (digest(token), ticket["id"]))
            audit(db, ticket["id"], staff["id"], "Private link renewed", "A new customer access link was issued.")
        return ticket_page(request, reference, thread_link=f"/customer/{token}")

    @app.get("/staff/import")
    def import_page(request: Request):
        require_staff(request)
        return page(request, "import.html", pasted="", results=[])

    @app.post("/staff/import")
    async def import_messages(request: Request):
        _, form = await staff_form(request)
        paste = str(form.get("payload", ""))
        upload = form.get("file")
        try:
            if getattr(upload, "filename", ""):
                try:
                    raw = await upload.read(MAX_IMPORT_BYTES + 1)
                finally:
                    await upload.close()
            else:
                raw = paste.encode("utf-8")
            if len(raw) > MAX_IMPORT_BYTES:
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
                receipt = await run_in_threadpool(create_ticket, database, app.state.classifier, submission)
                results.append({"row": number, "reference": receipt.reference, "token": receipt.token})
            except ValueError as exc:
                results.append({"row": number, "error": str(exc)})
        return page(request, "import.html", pasted=paste, results=results)

    @app.get("/staff/reports")
    def reports_page(request: Request, start: str = "", end: str = ""):
        require_staff(request)
        try:
            start, end = (date.fromisoformat(value).isoformat() if value else None for value in (start, end))
        except ValueError:
            raise HTTPException(422, "Enter a valid date range.") from None
        if start and end and start > end:
            raise HTTPException(422, "The start date must come before the end date.")
        with database.connect() as db:
            result = summarize(db, start, end)
        return page(request, "reports.html", result=result, start=start, end=end)

    def routing_page(request, *, error=None, saved=None, preview=None, subject="", body=""):
        with database.connect() as db:
            settings_row = db.execute("SELECT * FROM routing_settings WHERE id = 1").fetchone()
            rules = db.execute("SELECT * FROM routing_rules ORDER BY priority, id").fetchall()
        return page(request, "routing.html", status=422 if error else 200, rules=rules, settings_row=settings_row, error=error,
                    saved=saved, preview=preview, subject=subject, body=body)

    @app.get("/staff/routing")
    def routing_settings(request: Request, saved: str = ""):
        require_staff(request, admin=True)
        messages = {"threshold": "Confidence threshold saved.", "save": "Routing rule saved.", "delete": "Routing rule removed."}
        return routing_page(request, saved=messages.get(saved))

    @app.post("/staff/routing")
    async def edit_routing(request: Request):
        staff, form = await staff_form(request, admin=True)
        action = str(form.get("action", ""))
        if action == "preview":
            subject, body = str(form.get("subject", "")).strip(), str(form.get("body", ""))
            if not 1 <= len(subject) <= 160 or not body.strip() or len(body) > 6000:
                return routing_page(request, error="Enter a subject and message to preview.", subject=subject, body=body)
            prediction = await run_in_threadpool(app.state.classifier.predict, subject, body)
            with database.connect() as db:
                threshold = db.execute("SELECT threshold FROM routing_settings WHERE id = 1").fetchone()[0]
                active_rules = [dict(rule) for rule in db.execute("SELECT * FROM routing_rules WHERE enabled = 1 ORDER BY priority, id")]
            preview = select_route(prediction, subject, body, active_rules, threshold)
            return routing_page(request, preview=preview, subject=subject, body=body)
        try:
            with database.connect(write=True) as db:
                if action == "threshold":
                    threshold = float(str(form.get("threshold", "")))
                    if not 0 <= threshold <= 1:
                        raise ValueError("Confidence must be between 0 and 1.")
                    db.execute("UPDATE routing_settings SET threshold = ? WHERE id = 1", (threshold,))
                    detail = f"Confidence threshold set to {threshold:.2f}"
                else:
                    rule_id = int(str(form.get("rule_id", "0")))
                    if action == "delete":
                        db.execute("DELETE FROM routing_rules WHERE id = ?", (rule_id,))
                        detail = f"Removed rule {rule_id}"
                    elif action == "save":
                        name = str(form.get("name", "")).strip()
                        priority = int(str(form.get("priority", "100")))
                        filters = {key: str(form.get(key, "")) or None for key in MATCH_FIELDS}
                        queue = str(form.get("queue", ""))
                        if not name or len(name) > 70 or queue not in QUEUES or not 0 <= priority <= 9999:
                            raise ValueError("Enter a rule name, priority between 0 and 9,999, and destination queue.")
                        if any(value and value not in LABELS[key] for key, value in filters.items()):
                            raise ValueError("Choose a valid condition for each field.")
                        values = (name, priority, int(form.get("enabled") == "on"), *filters.values(), queue)
                        if rule_id:
                            db.execute("UPDATE routing_rules SET name=?, priority=?, enabled=?, language=?, script=?, category=?, urgency=?, queue=? WHERE id=?", (*values, rule_id))
                        else:
                            db.execute("INSERT INTO routing_rules(name, priority, enabled, language, script, category, urgency, queue) VALUES (?,?,?,?,?,?,?,?)", values)
                        detail = f"Saved rule {name}"
                    else:
                        raise ValueError("Choose a routing action.")
                db.execute("UPDATE routing_settings SET revision = revision + 1 WHERE id = 1")
                audit(db, None, staff["id"], "Routing settings updated", detail)
        except ValueError as exc:
            return routing_page(request, error=str(exc))
        return RedirectResponse(f"/staff/routing?saved={action}", 303)

    return app


app = create_app()
