import asyncio
import json
import logging
import secrets
import time
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException

from . import mail
from .auth import SESSION_COOKIE, bootstrap_staff, csrf_token, current_user
from .background import run_jobs
from .classification import Classifier
from .customer_copy import customer_context
from .db import Database
from .display import TEMPLATE_HELPERS, utc_text
from .errors import Forbidden, NotFound
from .intake import create_ticket, validated_submission
from .labels import APPROVAL_STATUSES, LABELS, QUEUES, STATUSES, TEAM_ROLES
from .portal import TEMPLATE_HELPERS as PORTAL_HELPERS
from .routes import account, admin, api, integrations, my_tickets, outbox, people, portal_api, public, replies, tickets
from .settings import ROOT, Settings
from .sla import sla_state, sla_text
from .web import MAX_UPLOAD_BYTES, page


LOGGER = logging.getLogger("helpdesk")
PASSWORD_PATHS = {"/staff/account", "/staff/sign-out"}
# The API authenticates with a connection key, never a staff cookie, so its requests skip the session lookup.
UNAUTHENTICATED_PATHS = ("/static/", "/health", "/api/")
API_PREFIX = "/api/"
# The customer portal's JSON endpoints (app/routes/portal_api.py). Errors there are JSON in the customer's language.
PORTAL_API_PREFIXES = ("/portal-api/", "/my-tickets/api/")
SERVER_ERROR = "Something went wrong on our side. Try again in a moment."
# Framework messages a person could see, in the helpdesk's own words.
PLAIN_ERRORS = {
    "Not Found": "That page could not be found.",
    "Method Not Allowed": "That page could not be found.",
    "Bad Request": "Check the form and try again.",
}
# The same framework messages for API clients, which send requests rather than open pages.
API_ERRORS = {
    "Not Found": "Nothing exists at this address. Check the method and path.",
    "Method Not Allowed": "This address does not accept that method.",
    "Bad Request": "Check the request and try again.",
}


def safe_path(path: str) -> str:
    """The request path for logs. Customer links and My tickets sign-in links are secrets, so they are never written out.

    The rest is percent-encoded, so a crafted path can't add spaces and fake "status=" or "user=" fields to the line.
    """
    if path.startswith("/customer/"):
        return "/customer/..."
    if path.startswith("/my-tickets/open/"):
        return "/my-tickets/open/..."
    if path.startswith("/portal-api/customer/"):
        return "/portal-api/customer/..."
    return quote(path, safe="/")


def is_portal_api(path: str) -> bool:
    """The portal's JSON endpoints, including the My tickets sign-in confirm, which must sit under the confirm cookie's path."""
    return path.startswith(PORTAL_API_PREFIXES) or (path.startswith("/my-tickets/open/") and path.endswith("/confirm"))


def plain_error(detail) -> str:
    """Show framework errors, such as a form with too many fields, in plain words."""
    text = str(detail)
    if text.startswith(("Too many fields", "Too many files", "Part exceeded", "Field exceeded")):
        return "This form sent more than expected. Refresh the page and try again."
    return PLAIN_ERRORS.get(text, text)


def configure_logging() -> None:
    """One line per event on stderr, which Docker and uvicorn both collect."""
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def seed_samples(database: Database, classifier: Classifier, samples) -> int:
    with database.connect() as db:
        seeded = {row[0] for row in db.execute("SELECT external_id FROM tickets WHERE source = 'sample'")}
    added = 0
    with samples.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["sample_id"] not in seeded:
                submission = validated_submission(f"{row['sample_id']}@example.com", row["subject"], row["body"], "sample", row["sample_id"])
                create_ticket(database, classifier, submission)
                added += 1
    return added


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_logging()
    settings = settings or Settings.load()
    database = Database(settings.database)
    mail.configure(settings)  # new customer emails are sent, or only kept in the Outbox when mail is off
    templates = Jinja2Templates(directory=ROOT / "app" / "templates")
    templates.env.globals.update(
        queues=QUEUES, statuses=STATUSES, labels=LABELS, team_roles=TEAM_ROLES, approval_statuses=APPROVAL_STATUSES,
        sla_text=sla_text, sla_state=sla_state, timestamp=utc_text, **TEMPLATE_HELPERS, **PORTAL_HELPERS,
    )
    templates.env.globals["mail_enabled"] = settings.mail_enabled

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        applied = database.initialize()
        LOGGER.info("database ready migrations_applied=%s", applied or "none")
        load_samples = settings.seed_samples and settings.samples.is_file()
        bootstrap_staff(database, demo_accounts=load_samples)
        app.state.classifier = Classifier(settings.samples, extra=settings.training_extra)
        if load_samples:
            LOGGER.info("sample tickets loaded added=%s", seed_samples(database, app.state.classifier, settings.samples))
        LOGGER.info("helpdesk ready draft_model=%s", settings.drafts_model)
        jobs = asyncio.create_task(run_jobs(database, settings)) if settings.background_jobs else None
        yield
        if jobs:
            jobs.cancel()

    app = FastAPI(title="Deskline Helpdesk", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings, app.state.database, app.state.templates = settings, database, templates
    app.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")
    # portal_api comes before my_tickets, so /my-tickets/api/... and the confirm endpoint win over /my-tickets/{reference}.
    for module in (public, portal_api, account, tickets, admin, people, replies, integrations, api, my_tickets, outbox):
        app.include_router(module.router)

    def error_page(request: Request, status: int, message: str):
        """A styled error page. Customer pages keep the customer's chosen language. API clients get JSON instead."""
        path = request.url.path
        if path.startswith(API_PREFIX):
            return JSONResponse({"error": message}, status_code=status)
        if is_portal_api(path):
            context = customer_context(request.query_params.get("lang", "en"), message)
            return JSONResponse({"error": context["customer_error"]}, status_code=status)
        if path == "/" or path.startswith(("/customer/", "/tickets", "/my-tickets")):
            context = customer_context(request.query_params.get("lang", "en"), message)
            return page(request, "error.html", status=status, error=context["customer_error"], **context)
        return page(request, "error.html", status=status, error=message)

    def server_error_page(request: Request):
        """The 500 page, or plain text if the page itself can't be built, for example when the database is down."""
        try:
            return error_page(request, 500, SERVER_ERROR)
        except Exception:
            LOGGER.exception("error page failed path=%s", safe_path(request.url.path))
            return PlainTextResponse(SERVER_ERROR, status_code=500)

    @app.middleware("http")
    async def page_context(request: Request, call_next):
        started = time.perf_counter()
        request_id = secrets.token_hex(4)
        request.state.staff, request.state.csrf = None, csrf_token("")
        length = request.headers.get("content-length", "0")
        if length.isdigit() and int(length) > MAX_UPLOAD_BYTES + 16_384:
            response = error_page(request, 413, "This request is too large.")
        else:
            if not request.url.path.startswith(UNAUTHENTICATED_PATHS):
                token = request.cookies.get(SESSION_COOKIE, "")
                request.state.staff, request.state.csrf = current_user(database, token), csrf_token(token)
            staff = request.state.staff
            if staff and staff["must_change_password"] and request.url.path.startswith("/staff/") and request.url.path not in PASSWORD_PATHS:
                # Someone else knows a temporary password, so it only opens the password form.
                response = RedirectResponse("/staff/account", 303)
            else:
                try:
                    response = await call_next(request)
                except Exception:
                    # Caught here, not only in the exception handler, so the 500 keeps its request id and security headers.
                    LOGGER.exception("unhandled error id=%s path=%s", request_id, safe_path(request.url.path))
                    response = server_error_page(request)
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Request-ID"] = request_id
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
        if settings.secure_cookies:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
            # Log paths only: query strings can hold search text, and customer links are secrets.
            LOGGER.info("request id=%s method=%s path=%s status=%s ms=%.0f user=%s", request_id, request.method, safe_path(request.url.path),
                        response.status_code, (time.perf_counter() - started) * 1000, (request.state.staff or {}).get("username", "-"))
        return response

    @app.exception_handler(HTTPException)
    async def browser_error(request: Request, exc: HTTPException):
        api = request.url.path.startswith(API_PREFIX)
        if exc.status_code == 401 and not api and not is_portal_api(request.url.path):
            return RedirectResponse("/staff/sign-in", 303)
        if exc.status_code == 429:
            LOGGER.warning("rate limited path=%s", safe_path(request.url.path))
        response = error_page(request, exc.status_code, (api and API_ERRORS.get(str(exc.detail))) or plain_error(exc.detail))
        response.headers.update(exc.headers or {})  # such as Retry-After, WWW-Authenticate, or Allow
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        # A malformed id in the path means no such record; a malformed query is a bad request.
        in_path = any(error.get("loc", ("",))[0] == "path" for error in exc.errors())
        if request.url.path.startswith(API_PREFIX):
            return error_page(request, 404 if in_path else 422, API_ERRORS["Not Found"] if in_path else API_ERRORS["Bad Request"])
        return error_page(request, 404 if in_path else 422, "That page could not be found." if in_path else "Check the address and try again.")

    @app.exception_handler(NotFound)
    async def not_found(request: Request, exc: NotFound):
        return error_page(request, 404, str(exc))

    @app.exception_handler(Forbidden)
    async def forbidden(request: Request, exc: Forbidden):
        return error_page(request, 403, str(exc))

    @app.exception_handler(Exception)
    async def server_error(request: Request, exc: Exception):
        LOGGER.exception("unhandled error path=%s", safe_path(request.url.path))
        return server_error_page(request)

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return RedirectResponse("/static/favicon.svg", 301)

    return app


app = create_app()
