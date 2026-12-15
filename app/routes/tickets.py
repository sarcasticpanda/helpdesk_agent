"""Staff queues and the ticket workspace."""

import json
import secrets

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from ..auth import digest
from ..drafts import DraftError, generate_draft
from ..errors import Forbidden, NotFound
from ..routing import CATEGORIES, LANGUAGES, MATCH_FIELDS, QUEUES, SCRIPTS, URGENCIES
from ..teams import (
    COLLABORATE, WORK, approvals, assign, awaiting_condition, can_assign_others, can_decide, customer_history,
    decide_approval, pending_approval_teams, request_approval, share_with_team, shared_condition, shared_teams,
    staff_name, team_name, team_roster, ticket_access, transfer, visible_condition, withdraw_approval,
)
from ..tickets import STATUSES, append_message, audit, thread, updated_deadline
from ..web import database, form_int, may_post, page, require_staff, settings, staff_form


router = APIRouter()
LABELS = {"language": LANGUAGES, "script": SCRIPTS, "category": CATEGORIES, "urgency": URGENCIES}
VIEWS = {"mine": "Assigned to me", "unassigned": "Unassigned", "shared": "Shared with my teams", "approvals": "Needs my approval"}
PAGE_SIZE = 30


def load_ticket(db, staff: dict, reference: str, need: str = WORK):
    """Fetch a ticket the person may open. Hide tickets they have no access to."""
    ticket = db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone()
    access = ticket_access(db, staff, ticket) if ticket else None
    if access is None:
        raise NotFound("That ticket could not be found, or it belongs to a team you're not in.")
    if need == WORK and access != WORK:
        raise Forbidden(f"Only the {team_name(ticket['queue'])} can change this ticket. You can read it and add internal notes.")
    return ticket, access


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
    return page(request, "queues.html", tickets=result[:PAGE_SIZE], counts=counts, view_counts=view_counts, views=VIEWS,
                team_queues=team_queues, active_queue=queue, active_status=status, active_view=view, search=search,
                page_no=page_no, has_next=len(result) > PAGE_SIZE, moved=moved if moved.startswith("HD-") else "")


# Ticket page ----------------------------------------------------------------

def ticket_page(request: Request, reference: str, *, error=None, composer="", thread_link=None, notice=None):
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
        thread_link=thread_link, notice=notice, approvals=[{**check, "can_decide": can_decide(staff, check, ticket["queue"])} for check in checks],
        shares=shares, share_targets={key: name for key, name in QUEUES.items() if key not in unavailable},
        approval_targets={key: name for key, name in QUEUES.items() if key not in (ticket["queue"], "triage")},
        customer_tickets=customer_tickets, hidden_tickets=hidden_tickets,
        assign_others=access == WORK and can_assign_others(staff, ticket), **context,
    )


@router.get("/staff/tickets/{reference}")
def staff_ticket(request: Request, reference: str, done: str = ""):
    notices = {"assigned": "Assignment saved.", "shared": "Ticket shared.", "approval": "Approval request sent.", "decided": "Decision saved."}
    return ticket_page(request, reference, notice=notices.get(done))


def back_to(reference: str, done: str = "") -> RedirectResponse:
    return RedirectResponse(f"/staff/tickets/{reference}" + (f"?done={done}" if done else ""), 303)


@router.post("/staff/tickets/{reference}/reply")
async def staff_reply(request: Request, reference: str):
    staff, form = await staff_form(request)
    internal = form.get("visibility") == "internal"
    body = str(form.get("body", ""))
    with database(request).connect() as db:
        ticket, _ = load_ticket(db, staff, reference, COLLABORATE if internal else WORK)
    try:
        append_message(database(request), ticket["id"], user_id=staff["id"], body=body, internal=internal,
                       action_id=str(form.get("action_id", "")))
    except ValueError as exc:
        return ticket_page(request, reference, error=str(exc), composer="" if internal else body)
    return back_to(reference)


@router.post("/staff/tickets/{reference}/draft")
async def draft_reply(request: Request, reference: str):
    staff, form = await staff_form(request)
    may_post(request, "draft", 30, 60)
    composer = str(form.get("body", ""))
    with database(request).connect() as db:
        ticket, _ = load_ticket(db, staff, reference, WORK)
        public = thread(db, ticket["id"], public_only=True)
    if ticket["language"] not in LANGUAGES:
        return ticket_page(request, reference, error="Choose a reply language in Ticket settings before generating a draft.", composer=composer)
    config = settings(request)
    try:
        draft = await run_in_threadpool(
            generate_draft, public, ticket["language"], ticket["script"], endpoint=config.drafts_endpoint,
            model=config.drafts_model, api_key=config.drafts_api_key, timeout=config.drafts_timeout,
        )
    except DraftError as exc:
        return ticket_page(request, reference, error=str(exc), composer=composer)
    return ticket_page(request, reference, composer=draft)


@router.post("/staff/tickets/{reference}/settings")
async def update_ticket(request: Request, reference: str):
    staff, form = await staff_form(request)
    queue, status = str(form.get("queue", "")), str(form.get("status", ""))
    new_labels = {key: str(form.get(key, "")) or None for key in MATCH_FIELDS}
    review_choice = str(form.get("review_queue", ""))
    reason = str(form.get("reason", "")).strip()
    try:
        if queue not in QUEUES or status not in STATUSES or (review_choice and review_choice not in QUEUES and review_choice != "handoff"):
            raise ValueError("Choose a valid queue and status.")
        if any(value and value not in LABELS[key] for key, value in new_labels.items()) or not new_labels["script"]:
            raise ValueError("Choose valid ticket labels.")
        if len(reason) > 400:
            raise ValueError("The reason must fit in 400 characters.")
        with database(request).connect(write=True) as db:
            ticket, _ = load_ticket(db, staff, reference, WORK)
            moved = queue != ticket["queue"]
            review = review_choice if review_choice in QUEUES else (queue if moved and not review_choice else None)
            if (moved or review) and not reason:
                raise ValueError("Enter a reason for the transfer or route review.")
            if status == "resolved" and ticket["status"] != "resolved":
                waiting = pending_approval_teams(db, ticket["id"])
                if waiting:
                    raise ValueError(f"Wait for the {', '.join(team_name(team) for team in waiting)} to decide before resolving.")
            db.execute(
                "UPDATE tickets SET queue = ?, status = ?, language = ?, script = ?, category = ?, urgency = ?, due_at = ? WHERE id = ?",
                (queue, status, *new_labels.values(), updated_deadline(ticket, new_labels["urgency"]), ticket["id"]),
            )
            if moved:
                audit(db, ticket["id"], staff["id"], "Queue changed", f"{QUEUES[ticket['queue']]} → {QUEUES[queue]}. {reason}")
                transfer(db, staff, ticket, queue, reason)
            if review:
                db.execute(
                    "INSERT INTO routing_reviews(ticket_id, user_id, expected_queue, reason, created_at) VALUES (?, ?, ?, ?, datetime('now'))",
                    (ticket["id"], staff["id"], review, reason),
                )
                audit(db, ticket["id"], staff["id"], "Initial route reviewed", f"Expected {QUEUES[review]}. {reason}")
            if status != ticket["status"]:
                audit(db, ticket["id"], staff["id"], "Status changed", f"{STATUSES[ticket['status']]} → {STATUSES[status]}")
            if any(ticket[key] != value for key, value in new_labels.items()):
                audit(db, ticket["id"], staff["id"], "Labels updated", ", ".join(LABELS[key].get(value, "Uncertain") for key, value in new_labels.items()))
            updated = db.execute("SELECT * FROM tickets WHERE id = ?", (ticket["id"],)).fetchone()
            still_visible = ticket_access(db, staff, updated) is not None
    except ValueError as exc:
        return ticket_page(request, reference, error=str(exc))
    if not still_visible:
        return RedirectResponse(f"/staff/queues?moved={reference}", 303)
    return back_to(reference)


@router.post("/staff/tickets/{reference}/private-link")
async def renew_link(request: Request, reference: str):
    staff, _ = await staff_form(request)
    token = secrets.token_urlsafe(32)
    with database(request).connect(write=True) as db:
        ticket, _ = load_ticket(db, staff, reference, WORK)
        db.execute("UPDATE tickets SET access_hash = ? WHERE id = ?", (digest(token), ticket["id"]))
        audit(db, ticket["id"], staff["id"], "Private link renewed", "A new customer access link was issued.")
    return ticket_page(request, reference, thread_link=f"/customer/{token}")


# Team actions ---------------------------------------------------------------

async def team_action(request: Request, reference: str, done: str, action):
    """Run one team action on a fresh read of the ticket inside a write transaction."""
    staff, form = await staff_form(request)
    try:
        with database(request).connect(write=True) as db:
            ticket, _ = load_ticket(db, staff, reference, COLLABORATE)
            action(db, staff, ticket, form)
    except ValueError as exc:
        return ticket_page(request, reference, error=str(exc))
    return back_to(reference, done)


def require_work(db, staff, ticket) -> None:
    if ticket_access(db, staff, ticket) != WORK:
        raise Forbidden(f"Only the {team_name(ticket['queue'])} can do this.")


@router.post("/staff/tickets/{reference}/assign")
async def assign_ticket(request: Request, reference: str):
    def action(db, staff, ticket, form):
        require_work(db, staff, ticket)
        choice = str(form.get("assignee", ""))
        assign(db, staff, ticket, staff["id"] if choice == "me" else form_int(form, "assignee"))
    return await team_action(request, reference, "assigned", action)


@router.post("/staff/tickets/{reference}/share")
async def share_ticket(request: Request, reference: str):
    def action(db, staff, ticket, form):
        require_work(db, staff, ticket)
        share_with_team(db, staff, ticket, str(form.get("team", "")), str(form.get("reason", "")))
    return await team_action(request, reference, "shared", action)


@router.post("/staff/tickets/{reference}/approvals")
async def ask_approval(request: Request, reference: str):
    def action(db, staff, ticket, form):
        require_work(db, staff, ticket)
        request_approval(db, staff, ticket, str(form.get("team", "")), str(form.get("request", "")))
    return await team_action(request, reference, "approval", action)


@router.post("/staff/tickets/{reference}/approvals/{approval_id}")
async def answer_approval(request: Request, reference: str, approval_id: int):
    def action(db, staff, ticket, form):
        decision = str(form.get("decision", ""))
        if decision == "withdraw":
            withdraw_approval(db, staff, ticket, approval_id)
        else:
            decide_approval(db, staff, ticket, approval_id, decision, str(form.get("note", "")))
    return await team_action(request, reference, "decided", action)
