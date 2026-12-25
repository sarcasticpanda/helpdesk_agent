"""Staff queues and the ticket workspace.

Routes read the form, open one write transaction, reload the acting person, and
call a domain function. Domain functions raise ``Invalid`` for fixable input,
which the route shows as a form error.
"""

import json
import logging
import secrets

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from ..auth import digest
from ..customer_copy import customer_link
from starlette.concurrency import run_in_threadpool

from ..drafts import DraftError, draft_with_fallbacks
from ..errors import Invalid
from ..labels import LABELS, LANGUAGES, QUEUES, STATUSES
from ..teams import (
    COLLABORATE, WORK, approvals, assign, awaiting_condition, can_assign_others, can_decide, customer_history,
    decide_approval, load_for_withdrawal, load_ticket, pending_approval_teams, request_approval, require_work, share_with_team,
    shared_condition, shared_teams, staff_name, team_roster, ticket_access, visible_condition, withdraw_approval,
)
from ..tickets import SettingsChange, append_message, renew_access_link, settings_version, thread, update_settings
from ..web import acting_staff, database, form_int, form_text, may_post, page, require_staff, settings, staff_form


LOGGER = logging.getLogger("helpdesk")
router = APIRouter()
LINK_COOKIE = "helpdesk_new_link"
VIEWS = {"mine": "Assigned to me", "unassigned": "Unassigned", "shared": "Shared with my teams", "approvals": "Needs my approval"}
PAGE_SIZE = 30


# Queues ---------------------------------------------------------------------

def view_condition(staff: dict, view: str) -> tuple[str, tuple]:
    teams = tuple(staff["teams"]) or ("",)
    marks = ",".join("?" * len(teams))
    if view == "mine":
        return "t.assignee_id = ?", (staff["id"],)
    if view == "unassigned":
        return ("t.assignee_id IS NULL", ()) if staff["role"] == "admin" else (f"t.assignee_id IS NULL AND t.queue IN ({marks})", teams)
    if view == "shared":
        shared, args = shared_condition(staff)
        return f"{shared} AND t.queue NOT IN ({marks})", (*args, *teams)
    if view == "approvals":
        return awaiting_condition(staff)
    return "1 = 1", ()


def moved_away(db, staff: dict, reference: str) -> bool:
    """True when this person moved the ticket to a team they're not in.

    The moved notice comes from the query string, so it's checked against the
    ticket's history. That also stops it from confirming another team's ticket exists.
    """
    ticket = db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone()
    return bool(ticket) and ticket_access(db, staff, ticket) is None and db.execute(
        "SELECT 1 FROM audit_events WHERE ticket_id = ? AND user_id = ? AND event = 'Queue changed'", (ticket["id"], staff["id"]),
    ).fetchone() is not None


@router.get("/staff/queues")
def queues_page(request: Request, queue: str = "", status: str = "", search: str = "", view: str = "", moved: str = "", page_no: int = 1):
    staff = require_staff(request)
    queue = queue if queue in QUEUES else ""
    status = status if status in STATUSES else ""
    view = view if view in VIEWS else ""
    search = search.strip()[:100]
    page_no = max(1, min(page_no, 9999))
    visible, visible_args = visible_condition(staff)
    scoped, scoped_args = view_condition(staff, view)
    where = (
        f"WHERE {visible} AND {scoped} AND (? = '' OR t.queue = ?) AND (? = '' OR t.status = ?) "
        "AND (? = '' OR instr(lower(t.subject), lower(?)) > 0 OR instr(lower(t.reference), lower(?)) > 0 OR instr(lower(t.email), lower(?)) > 0)"
    )
    values = (*visible_args, *scoped_args, queue, queue, status, status, search, search, search, search)
    team_queues = QUEUES if staff["role"] == "admin" else {key: name for key, name in QUEUES.items() if key in staff["teams"]}
    with database(request).connect() as db:
        counts = {row["queue"]: row["count"] for row in db.execute(
            f"SELECT t.queue, count(*) AS count FROM tickets t WHERE {visible} AND t.status != 'resolved' GROUP BY t.queue", visible_args,
        )}
        view_counts = {}
        for key in VIEWS:
            condition, args = view_condition(staff, key)
            view_counts[key] = db.execute(
                f"SELECT count(*) FROM tickets t WHERE {visible} AND {condition} AND t.status != 'resolved'", (*visible_args, *args),
            ).fetchone()[0]
        result = db.execute(
            "SELECT t.*, COALESCE(NULLIF(a.display_name, ''), a.username) AS assignee_name FROM tickets t "
            f"LEFT JOIN staff a ON a.id = t.assignee_id {where} "
            "ORDER BY (t.status = 'resolved'), CASE t.urgency WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 ELSE 2 END, t.created_at DESC, t.id DESC "
            "LIMIT ? OFFSET ?",
            (*values, PAGE_SIZE + 1, (page_no - 1) * PAGE_SIZE),
        ).fetchall()
        moved = moved if moved and moved_away(db, staff, moved) else ""
    return page(request, "queues.html", tickets=result[:PAGE_SIZE], counts=counts, view_counts=view_counts, views=VIEWS,
                team_queues=team_queues, active_queue=queue, active_status=status, active_view=view, search=search,
                page_no=page_no, has_next=len(result) > PAGE_SIZE, moved=moved)


# Ticket page ----------------------------------------------------------------

def ticket_page(request: Request, reference: str, *, error=None, composer="", composer_mode="public", thread_link=None, notice=None):
    staff = require_staff(request)
    with database(request).connect() as db:
        ticket, access = load_ticket(db, staff, reference, COLLABORATE)
        history = db.execute(
            "SELECT event, detail, audit_events.created_at, COALESCE(NULLIF(display_name, ''), username) AS username FROM audit_events "
            "LEFT JOIN staff ON staff.id = audit_events.user_id WHERE ticket_id = ? ORDER BY audit_events.id DESC",
            (ticket["id"],),
        ).fetchall()
        checks = approvals(db, ticket["id"])
        shares = shared_teams(db, ticket["id"])
        customer_tickets, hidden_tickets = customer_history(db, staff, ticket)
        context = dict(
            messages=thread(db, ticket["id"]),
            assignee=staff_name(db, ticket["assignee_id"]) if ticket["assignee_id"] else None,
            roster=team_roster(db, ticket["queue"]),
            waiting_on=pending_approval_teams(db, ticket["id"]),
        )
    unavailable = {ticket["queue"], *(share["team"] for share in shares)}
    return page(
        request, "ticket.html", status=422 if error else 200, ticket=ticket, access=access, history=history,
        prediction=json.loads(ticket["prediction"]), action_id=secrets.token_urlsafe(18), error=error, composer=composer,
        composer_mode=composer_mode, thread_link=thread_link, notice=notice, approvals=[{**check, "can_decide": can_decide(staff, check, ticket["queue"])} for check in checks],
        shares=shares, share_targets={key: name for key, name in QUEUES.items() if key not in unavailable},
        approval_targets={key: name for key, name in QUEUES.items() if key not in (ticket["queue"], "triage")},
        customer_tickets=customer_tickets, hidden_tickets=hidden_tickets,
        assign_others=access == WORK and can_assign_others(staff, ticket), version=settings_version(ticket), **context,
    )


@router.get("/staff/tickets/{reference}")
def staff_ticket(request: Request, reference: str, done: str = ""):
    notices = {"assigned": "Assignment saved.", "shared": "Ticket shared.", "approval": "Approval request sent.", "decided": "Decision saved.",
               "saved": "Ticket updated.", "replied": "Reply sent to the customer.", "noted": "Internal note added."}
    if done != "link":
        return ticket_page(request, reference, notice=notices.get(done))
    # The new link travels in a short-lived cookie, so a refresh shows it again instead of replacing it a second time.
    token = request.cookies.get(LINK_COOKIE, "")
    with database(request).connect() as db:
        current = db.execute("SELECT access_hash, language FROM tickets WHERE reference = ?", (reference,)).fetchone()
    fresh = bool(token) and current is not None and current["access_hash"] == digest(token)
    # It stays readable for five minutes in this browser only, then the page stops showing it.
    return ticket_page(request, reference, thread_link=customer_link(token, current["language"]) if fresh else None,
                       notice=None if fresh else "The new customer link is no longer shown. Replace it again if you still need to send it.")


def back_to(reference: str, done: str = "") -> RedirectResponse:
    return RedirectResponse(f"/staff/tickets/{reference}" + (f"?done={done}" if done else ""), 303)


@router.post("/staff/tickets/{reference}/reply")
async def staff_reply(request: Request, reference: str):
    staff, form = await staff_form(request)
    visibility = form_text(form, "visibility") or "public"
    internal = visibility == "internal"
    body = form_text(form, "body", multiline=True)
    try:
        if visibility not in ("public", "internal"):
            raise Invalid("Choose Reply to customer or Internal note.")
        with database(request).connect(write=True) as db:
            staff = acting_staff(db, staff)
            ticket, _ = load_ticket(db, staff, reference, COLLABORATE if internal else WORK)
            append_message(db, ticket["id"], user_id=staff["id"], body=body, internal=internal, action_id=form_text(form, "action_id"))
    except Invalid as exc:
        # Keep what was typed, in the same mode, so a failed send never loses the text.
        return ticket_page(request, reference, error=str(exc), composer=body, composer_mode="internal" if internal else "public")
    return back_to(reference, "noted" if internal else "replied")


@router.post("/staff/tickets/{reference}/draft")
async def draft_reply(request: Request, reference: str):
    staff, form = await staff_form(request)
    may_post(request, "draft", 30, 60)
    composer = form_text(form, "body", multiline=True)
    with database(request).connect() as db:
        ticket, _ = load_ticket(db, staff, reference, WORK)
        public = thread(db, ticket["id"], public_only=True)
    if ticket["language"] not in LANGUAGES:
        return ticket_page(request, reference, error="Choose a reply language under Correct classification before generating a draft.", composer=composer)
    config = settings(request)
    try:
        draft, used = await run_in_threadpool(
            draft_with_fallbacks, public, ticket["language"], ticket["script"], config.draft_models, category=ticket["category"],
        )
    except DraftError as exc:
        return ticket_page(request, reference, error=str(exc), composer=composer)
    LOGGER.info("draft written reference=%s model=%s", reference, used.label)
    # Keep whatever the agent already typed and add the draft below it.
    return ticket_page(request, reference, composer=f"{composer}\n\n{draft}" if composer else draft,
                       notice=f"Draft written by {used.label}. Check and edit it before sending.")


@router.post("/staff/tickets/{reference}/settings")
async def update_ticket(request: Request, reference: str):
    staff, form = await staff_form(request)
    change = SettingsChange(
        queue=form_text(form, "queue"), status=form_text(form, "status"),
        labels={key: form_text(form, key) or None for key in LABELS},
        review_choice=form_text(form, "review_queue"), reason=form_text(form, "reason"), version=form_text(form, "version"),
    )
    try:
        with database(request).connect(write=True) as db:
            staff = acting_staff(db, staff)
            ticket, _ = load_ticket(db, staff, reference, WORK)
            update_settings(db, staff, ticket, change)
            updated = db.execute("SELECT * FROM tickets WHERE id = ?", (ticket["id"],)).fetchone()
            still_visible = ticket_access(db, staff, updated) is not None
    except Invalid as exc:
        return ticket_page(request, reference, error=str(exc))
    if not still_visible:
        return RedirectResponse(f"/staff/queues?moved={reference}", 303)
    return back_to(reference, "saved")


@router.post("/staff/tickets/{reference}/private-link")
async def renew_link(request: Request, reference: str):
    staff, _ = await staff_form(request)
    with database(request).connect(write=True) as db:
        staff = acting_staff(db, staff)
        ticket, _ = load_ticket(db, staff, reference, WORK)
        token = renew_access_link(db, staff, ticket)
    response = back_to(reference, "link")
    response.set_cookie(LINK_COOKIE, token, max_age=300, path=f"/staff/tickets/{reference}", httponly=True,
                        secure=settings(request).secure_cookies, samesite="strict")
    return response


# Team actions ---------------------------------------------------------------

async def team_action(request: Request, reference: str, done: str, action):
    """Run one team action on fresh reads of the person and ticket inside a write transaction."""
    staff, form = await staff_form(request)
    try:
        with database(request).connect(write=True) as db:
            staff = acting_staff(db, staff)
            ticket, _ = load_ticket(db, staff, reference, COLLABORATE)
            action(db, staff, ticket, form)
    except Invalid as exc:
        return ticket_page(request, reference, error=str(exc))
    return back_to(reference, done)


def chosen_assignee(form, staff: dict) -> int | None:
    """``me`` takes the ticket, an empty value returns it to the queue, anything else must be a staff id."""
    choice = form_text(form, "assignee")
    if choice == "me":
        return staff["id"]
    if not choice:
        return None
    assignee = form_int(form, "assignee")
    if assignee is None:
        raise Invalid("Choose a valid assignee.")
    return assignee


@router.post("/staff/tickets/{reference}/assign")
async def assign_ticket(request: Request, reference: str):
    def action(db, staff, ticket, form):
        require_work(db, staff, ticket)
        assign(db, staff, ticket, chosen_assignee(form, staff))
    return await team_action(request, reference, "assigned", action)


@router.post("/staff/tickets/{reference}/share")
async def share_ticket(request: Request, reference: str):
    def action(db, staff, ticket, form):
        require_work(db, staff, ticket)
        share_with_team(db, staff, ticket, form_text(form, "team"), form_text(form, "reason"))
    return await team_action(request, reference, "shared", action)


@router.post("/staff/tickets/{reference}/approvals")
async def ask_approval(request: Request, reference: str):
    def action(db, staff, ticket, form):
        require_work(db, staff, ticket)
        request_approval(db, staff, ticket, form_text(form, "team"), form_text(form, "request"))
    return await team_action(request, reference, "approval", action)


@router.post("/staff/tickets/{reference}/approvals/{approval_id}")
async def answer_approval(request: Request, reference: str, approval_id: int):
    staff, form = await staff_form(request)
    decision = form_text(form, "decision")
    try:
        with database(request).connect(write=True) as db:
            staff = acting_staff(db, staff)
            if decision == "withdraw":
                ticket = load_for_withdrawal(db, staff, reference, approval_id)
                withdraw_approval(db, staff, ticket, approval_id)
            else:
                ticket, _ = load_ticket(db, staff, reference, COLLABORATE)
                decide_approval(db, staff, ticket, approval_id, decision, form_text(form, "note"))
            still_visible = ticket_access(db, staff, ticket) is not None
    except Invalid as exc:
        return ticket_page(request, reference, error=str(exc))
    # A requester who has left the owning team can't open the ticket once their request is withdrawn.
    return back_to(reference, "decided") if still_visible else RedirectResponse("/staff/queues", 303)
