import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException

from .auth import SESSION_COOKIE, bootstrap_staff, csrf_token, current_user
from .classification import Classifier
from .db import Database
from .errors import Forbidden, NotFound
from .intake import create_ticket, validated_submission
from .routes import account, admin, people, public, tickets
from .routing import CATEGORIES, LANGUAGES, QUEUES, SCRIPTS, URGENCIES
from .settings import ROOT, Settings
from .sla import sla_text
from .teams import APPROVAL_STATUSES, TEAM_ROLES
from .tickets import STATUSES
from .web import MAX_UPLOAD_BYTES, page


LOGGER = logging.getLogger(__name__)
LABELS = {"language": LANGUAGES, "script": SCRIPTS, "category": CATEGORIES, "urgency": URGENCIES}
PASSWORD_PATHS = {"/staff/account", "/staff/sign-out"}


def seed_samples(database: Database, classifier: Classifier, samples) -> None:
    with database.connect() as db:
        seeded = {row[0] for row in db.execute("SELECT external_id FROM tickets WHERE source = 'sample'")}
    with samples.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["sample_id"] not in seeded:
                submission = validated_submission(f"{row['sample_id']}@example.com", row["subject"], row["body"], "sample", row["sample_id"])
                create_ticket(database, classifier, submission)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.load()
    database = Database(settings.database)
    templates = Jinja2Templates(directory=ROOT / "app" / "templates")
    templates.env.globals.update(
        queues=QUEUES, statuses=STATUSES, labels=LABELS, team_roles=TEAM_ROLES, approval_statuses=APPROVAL_STATUSES,
        sla_text=sla_text, timestamp=lambda value: value[:16].replace("T", " ") + " UTC",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database.initialize()
        load_samples = settings.seed_samples and settings.samples.is_file()
        bootstrap_staff(database, demo_accounts=load_samples)
        app.state.classifier = Classifier(settings.samples)
        if load_samples:
            seed_samples(database, app.state.classifier, settings.samples)
        LOGGER.info("Helpdesk database initialized")
        yield

    app = FastAPI(title="Deskline Helpdesk", lifespan=lifespan)
    app.state.settings, app.state.database, app.state.templates = settings, database, templates
    app.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")
    for module in (public, account, tickets, admin, people):
        app.include_router(module.router)

    @app.middleware("http")
    async def page_context(request: Request, call_next):
        length = request.headers.get("content-length", "0")
        if length.isdigit() and int(length) > MAX_UPLOAD_BYTES + 16_384:
            return JSONResponse({"detail": "This request is too large."}, status_code=413)
        token = request.cookies.get(SESSION_COOKIE, "")
        staff = request.state.staff = current_user(database, token)
        request.state.csrf = csrf_token(token)
        if staff and staff["must_change_password"] and request.url.path.startswith("/staff/") and request.url.path not in PASSWORD_PATHS:
            # Someone else knows a temporary password, so it only opens the password form.
            response = RedirectResponse("/staff/account", 303)
        else:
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

    @app.exception_handler(NotFound)
    async def not_found(request: Request, exc: NotFound):
        return page(request, "error.html", status=404, error=str(exc))

    @app.exception_handler(Forbidden)
    async def forbidden(request: Request, exc: Forbidden):
        return page(request, "error.html", status=403, error=str(exc))

    return app


app = create_app()
