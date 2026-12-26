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
from starlette.concurrency import run_in_threadpool

from ..auth import digest
from ..customer_copy import customer_link
from ..drafts import TRANSLATION_SOURCE_CHARS, DraftError, draft_with_fallbacks, translate_with_fallbacks
from ..errors import Forbidden, Invalid, NotFound
from ..integrations import connection_name
from ..labels import LABELS, LANGUAGES, QUEUES, STATUSES
from ..replies import replies_for_ticket, reply_text
from ..teams import (
    COLLABORATE, WORK, approvals, assign, awaiting_condition, can_assign_others, can_decide, customer_history,
    decide_approval, load_for_withdrawal, load_ticket, pending_approval_teams, request_approval, require_work, share_with_team,
    shared_condition, shared_teams, staff_name, team_roster, ticket_access, visible_condition, withdraw_approval,
)
from ..sla import AT_RISK_SHARE, utc_now
from ..tickets import SettingsChange, append_message, renew_access_link, settings_version, thread, update_settings
from ..web import acting_staff, database, form_int, form_text, may_post, page, require_staff, settings, staff_form


LOGGER = logging.getLogger("helpdesk")
router = APIRouter()
LINK_COOKIE = "helpdesk_new_link"
PAGE_SIZE = 30


# Queues ---------------------------------------------------------------------

VIEWS = {"mine": "Assigned to me", "unassigned": "Unassigned", "replied": "Customer replied", "shared": "Shared with my teams",
         "approvals": "Needs my approval"}
SORTS = {"due": "Reply due first", "newest": "Newest first", "urgency": "Most urgent first"}
SLA_FILTERS = {"overdue": "Overdue", "due_soon": "Due soon"}
WRITING_FILTERS = {"en": ("en", "latin"), "hi": ("hi", "devanagari"), "hinglish": ("hi", "latin"), "bn": ("bn", "bengali"),
                   "banglish": ("bn", "latin"), "mixed": (None, None)}  # mixed: mixed script or no clear language, as in Reports


def writing_condition(choice: str) -> tuple[str, tuple]:
    if choice == "mixed":
        forms = [pair for pair in WRITING_FILTERS.values() if pair[0]]
        either = " OR ".join("(COALESCE(t.language, '') = ? AND COALESCE(t.script, '') = ?)" for _ in forms)
        return f"NOT ({either})", tuple(value for pair in forms for value in pair)
    if choice:
        return "(t.language = ? AND t.script = ?)", WRITING_FILTERS[choice]
    return "1 = 1", ()
# Each ticket with the author of its latest public message and the time the customer last wrote, for the list and its
# filters. Internal notes never change either, so a note can't hide a waiting customer.
TICKET_ROWS = (
    "(SELECT tickets.*, "
    "(SELECT author FROM messages m WHERE m.ticket_id = tickets.id AND m.visibility = 'public' ORDER BY m.id DESC LIMIT 1) AS last_author, "
    "(SELECT max(created_at) FROM messages m WHERE m.ticket_id = tickets.id AND m.author = 'customer') AS last_customer_at "
    "FROM tickets) t"
)
OPEN = "t.status != 'resolved'"
NEEDS_FIRST_REPLY = f"t.first_reply_at IS NULL AND {OPEN}"
CUSTOMER_REPLIED = f"t.first_reply_at IS NOT NULL AND t.last_author = 'customer' AND {OPEN}"
ORDER = {
    # Unanswered tickets by deadline, then follow-ups waiting on us (oldest first), then the rest, newest first.
    "due": "(t.status = 'resolved'), CASE WHEN t.first_reply_at IS NULL THEN 0 WHEN t.last_author = 'customer' THEN 1 ELSE 2 END, "
           "CASE WHEN t.first_reply_at IS NULL THEN t.due_at WHEN t.last_author = 'customer' THEN t.last_customer_at END, "
           "t.created_at DESC, t.id DESC",
    "newest": "t.created_at DESC, t.id DESC",
    "urgency": "(t.status = 'resolved'), CASE t.urgency WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 ELSE 2 END, t.due_at, t.id DESC",
}


def own_teams(staff: dict) -> tuple[str, tuple]:
    """Tickets owned by this person's teams. Admins own every queue."""
    if staff["role"] == "admin":
        return "1 = 1", ()
    teams = tuple(staff["teams"]) or ("",)
    return f"t.queue IN ({','.join('?' * len(teams))})", teams


def view_condition(staff: dict, view: str, *, searching: bool = False) -> tuple[str, tuple]:
    """The tickets a queue view lists. Without a view the list is the person's own team queues, since other teams'
    shared tickets have their own view and can only take notes; a search looks at every ticket the person can open."""
    teams = tuple(staff["teams"]) or ("",)
    marks = ",".join("?" * len(teams))
    if view == "mine":
        return "t.assignee_id = ?", (staff["id"],)
    if view == "unassigned":
        owned, args = own_teams(staff)
        return f"t.assignee_id IS NULL AND {owned}", args
    if view == "replied":
        owned, args = own_teams(staff)
        return f"{CUSTOMER_REPLIED} AND {owned}", args
    if view == "shared":
        shared, args = shared_condition(staff)
        return f"{shared} AND t.queue NOT IN ({marks})", (*args, *teams)
    if view == "approvals":
        return awaiting_condition(staff)
    return ("1 = 1", ()) if searching else own_teams(staff)


def sla_condition(choice: str, now: str) -> tuple[str, tuple]:
    """Overdue, or due soon by the same rule that turns a row amber (``sla_state``): the last 30% of the target."""
    if choice == "overdue":
        return f"{NEEDS_FIRST_REPLY} AND t.due_at <= ?", (now,)
    if choice == "due_soon":
        return (f"{NEEDS_FIRST_REPLY} AND t.due_at > ? "
                "AND julianday(t.due_at) - julianday(?) <= ? * (julianday(t.due_at) - julianday(t.created_at))"), (now, now, AT_RISK_SHARE)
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
def queues_page(request: Request, queue: str = "", status: str = "", search: str = "", view: str = "", moved: str = "",
                page_no: int = 1, sort: str = "due", sla: str = "", writing: str = "", urgency: str = "", category: str = "",
                done: str = ""):
    staff = require_staff(request)
    queue = queue if queue in QUEUES else ""
    status = status if status in STATUSES else ""
    view = view if view in VIEWS else ""
    sort = sort if sort in SORTS else "due"
    sla = sla if sla in SLA_FILTERS else ""
    writing = writing if writing in WRITING_FILTERS else ""
    urgency = urgency if urgency in LABELS["urgency"] else ""
    category = category if category in LABELS["category"] else ""
    search = search.strip()[:100]
    page_no = max(1, min(page_no, 9999))
    now = utc_now()
    now_text = now.isoformat()
    visible, visible_args = visible_condition(staff)
    scoped, scoped_args = view_condition(staff, view, searching=bool(search))
    owned, owned_args = own_teams(staff)
    timed, timed_args = sla_condition(sla, now_text)
    written, written_args = writing_condition(writing)
    where = (
        f"WHERE {visible} AND {scoped} AND {timed} AND {written} AND (? = '' OR t.queue = ?) AND (? = '' OR t.status = ?) "
        "AND (? = '' OR t.urgency = ?) AND (? = '' OR t.category = ?) "
        "AND (? = '' OR instr(lower(t.subject), lower(?)) > 0 OR instr(lower(t.reference), lower(?)) > 0 "
        "OR instr(lower(t.email), lower(?)) > 0 "
        "OR EXISTS (SELECT 1 FROM messages m WHERE m.ticket_id = t.id AND instr(lower(m.body), lower(?)) > 0))"
    )
    values = (*visible_args, *scoped_args, *timed_args, *written_args, queue, queue, status, status,
              urgency, urgency, category, category, search, search, search, search, search)
    team_queues = QUEUES if staff["role"] == "admin" else {key: name for key, name in QUEUES.items() if key in staff["teams"]}
    with database(request).connect() as db:
        counts = {row["queue"]: row["count"] for row in db.execute(
            f"SELECT t.queue, count(*) AS count FROM tickets t WHERE {visible} AND {owned} AND {OPEN} GROUP BY t.queue",
            (*visible_args, *owned_args),
        )}
        view_counts = {}
        for key in VIEWS:
            condition, args = view_condition(staff, key)
            view_counts[key] = db.execute(
                f"SELECT count(*) FROM {TICKET_ROWS} WHERE {visible} AND {condition} AND {OPEN}", (*visible_args, *args),
            ).fetchone()[0]
        summary = {}
        for key in SLA_FILTERS:
            condition, args = sla_condition(key, now_text)
            summary[key] = db.execute(f"SELECT count(*) FROM tickets t WHERE {visible} AND {owned} AND {condition}",
                                      (*visible_args, *owned_args, *args)).fetchone()[0]
        result = db.execute(
            "SELECT t.*, COALESCE(NULLIF(a.display_name, ''), a.username) AS assignee_name "
            f"FROM {TICKET_ROWS} LEFT JOIN staff a ON a.id = t.assignee_id {where} ORDER BY {ORDER[sort]} LIMIT ? OFFSET ?",
            (*values, PAGE_SIZE + 1, (page_no - 1) * PAGE_SIZE),
        ).fetchall()
        moved = moved if moved and moved_away(db, staff, moved) else ""
    filters = {"queue": queue, "view": view, "status": status, "search": search, "sort": sort, "sla": sla, "writing": writing,
               "urgency": urgency, "category": category}
    return page(request, "queues.html", tickets=result[:PAGE_SIZE], counts=counts, view_counts=view_counts, views=VIEWS,
                summary=summary, sorts=SORTS, sla_filters=SLA_FILTERS, writing_filters=WRITING_FILTERS,
                team_queues=team_queues, active_queue=queue, active_status=status, active_view=view, active_sla=sla,
                search=search, filters=filters, page_no=page_no, has_next=len(result) > PAGE_SIZE, moved=moved,
                can_take=bool(staff["teams"]), notice=TAKE_NOTICES.get(done))


TAKE_NOTICES = {"none": "No unassigned tickets are waiting in your teams right now."}


@router.post("/staff/queues/next")
async def take_next(request: Request):
    """Assign this person the unassigned ticket in their teams whose first reply is due soonest."""
    staff, _ = await staff_form(request)
    with database(request).connect(write=True) as db:
        staff = acting_staff(db, staff)
        teams = tuple(staff["teams"])
        if not teams:
            raise Forbidden("Only team members can take tickets. Ask an admin to add you to a team.")
        ticket = db.execute(
            f"SELECT * FROM {TICKET_ROWS} WHERE t.assignee_id IS NULL AND {OPEN} AND t.queue IN ({','.join('?' * len(teams))}) "
            f"ORDER BY {ORDER['due']} LIMIT 1",
            teams,
        ).fetchone()
        if ticket is None:
            return RedirectResponse("/staff/queues?done=none", 303)
        assign(db, staff, ticket, staff["id"])
    LOGGER.info("ticket taken reference=%s user=%s", ticket["reference"], staff["username"])
    return back_to(ticket["reference"], "taken")


# Ticket page ----------------------------------------------------------------

def ticket_page(request: Request, reference: str, *, error=None, composer="", composer_mode="public", then_status="",
                thread_link=None, notice=None, translations=None, chosen_reply=None, panel=None, submitted=None):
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
            saved_replies=replies_for_ticket(db, staff, ticket) if access == WORK else [],
            came_through=connection_name(db, ticket["connection_id"]),
        )
    unavailable = {ticket["queue"], *(share["team"] for share in shares)}
    return page(
        request, "ticket.html", status=422 if error else 200, ticket=ticket, access=access, history=history,
        prediction=json.loads(ticket["prediction"]), labels_edited=any(row["event"] == "Labels updated" for row in history),
        action_id=secrets.token_urlsafe(18), error=error, composer=composer,
        composer_mode=composer_mode, then_status=then_status, translations=translations or {}, thread_link=thread_link, chosen_reply=chosen_reply,
        notice=notice, translatable=ticket["language"] != "en", panel=panel, submitted=submitted or {}, approvals=[{**check, "can_decide": can_decide(staff, check, ticket["queue"])} for check in checks],
        shares=shares, share_targets={key: name for key, name in QUEUES.items() if key not in unavailable},
        approval_targets={key: name for key, name in QUEUES.items() if key not in (ticket["queue"], "triage")},
        customer_tickets=customer_tickets, hidden_tickets=hidden_tickets,
        assign_others=access == WORK and can_assign_others(staff, ticket), version=settings_version(ticket), **context,
    )


@router.get("/staff/tickets/{reference}")
def staff_ticket(request: Request, reference: str, done: str = ""):
    notices = {"assigned": "Assignment saved.", "shared": "Ticket shared.", "approval": "Approval request sent.", "decided": "Decision saved.",
               "saved": "Ticket updated.", "replied": "Reply sent to the customer.", "noted": "Internal note added.",
               "withdrawn": "Approval request withdrawn.",
               "taken": "This ticket is now assigned to you.", "replied_waiting": "Reply sent. The ticket is waiting for the customer.",
               "replied_resolved": "Reply sent and the ticket is resolved."}
    staff = require_staff(request)
    with database(request).connect() as db:
        ticket, _ = load_ticket(db, staff, reference, COLLABORATE)  # not found before anything is written
        unread = db.execute("SELECT 1 FROM notifications WHERE user_id = ? AND ticket_id = ? AND read_at IS NULL LIMIT 1",
                            (staff["id"], ticket["id"])).fetchone()
    if unread:
        with database(request).connect(write=True) as db:
            # Opening a ticket reads its notifications.
            db.execute("UPDATE notifications SET read_at = ? WHERE user_id = ? AND ticket_id = ? AND read_at IS NULL",
                       (utc_now().isoformat(), staff["id"], ticket["id"]))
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
    then_status = "" if internal else form_text(form, "then_status")
    try:
        if visibility not in ("public", "internal"):
            raise Invalid("Choose Reply to customer or Internal note.")
        if then_status not in ("", "waiting", "resolved"):
            raise Invalid("Choose what happens to the ticket after the reply.")
        with database(request).connect(write=True) as db:
            staff = acting_staff(db, staff)
            ticket, _ = load_ticket(db, staff, reference, COLLABORATE if internal else WORK)
            added = append_message(db, ticket["id"], user_id=staff["id"], body=body, internal=internal, action_id=form_text(form, "action_id"))
            if added and not internal:
                if ticket["assignee_id"] is None and ticket["queue"] in staff["teams"]:
                    assign(db, staff, ticket, staff["id"])  # whoever answers an unowned ticket owns it
                if then_status:
                    # Same checks as the status buttons: pending approvals still block resolving, and
                    # the whole send is undone if the status change is refused, so the text stays in the box.
                    current = db.execute("SELECT * FROM tickets WHERE id = ?", (ticket["id"],)).fetchone()
                    update_settings(db, staff, current, SettingsChange(
                        queue=current["queue"], status=then_status, labels={key: current[key] for key in LABELS}, review_choice="", reason="",
                    ))
    except Invalid as exc:
        # Keep what was typed, in the same mode, so a failed send never loses the text.
        return ticket_page(request, reference, error=str(exc), composer=body, composer_mode="internal" if internal else "public",
                           then_status=then_status)
    if internal:
        return back_to(reference, "noted")
    return back_to(reference, f"replied_{then_status}" if then_status else "replied")


@router.post("/staff/tickets/{reference}/translate")
async def translate_message(request: Request, reference: str):
    """Show one customer message in English for the agent. Nothing is saved or sent to the customer."""
    staff, form = await staff_form(request)
    may_post(request, "translate", 30, 60)
    message_id = form_int(form, "message_id")
    # The button belongs to the message box's form, so what the agent was writing comes back unchanged.
    kept = dict(composer=form_text(form, "body", multiline=True), then_status=form_text(form, "then_status"),
                composer_mode="internal" if form_text(form, "visibility") == "internal" else "public")
    with database(request).connect() as db:
        ticket, _ = load_ticket(db, staff, reference, COLLABORATE)
        message = db.execute(
            "SELECT id, body FROM messages WHERE id = ? AND ticket_id = ? AND author = 'customer'", (message_id, ticket["id"]),
        ).fetchone() if message_id is not None else None
    if message is None:
        return ticket_page(request, reference, error="Choose a customer message to translate.", **kept)
    try:
        text, used = await run_in_threadpool(translate_with_fallbacks, message["body"], settings(request).draft_models)
    except DraftError as exc:
        return ticket_page(request, reference, error=f"{exc} The original message is unchanged.", **kept)
    LOGGER.info("message translated reference=%s model=%s", reference, used.label)
    partial = len(message["body"].strip()) > TRANSLATION_SOURCE_CHARS
    translated = {"text": text, "model": used.label, "partial": partial, "limit": TRANSLATION_SOURCE_CHARS}
    return ticket_page(request, reference, translations={message["id"]: translated}, **kept)


@router.post("/staff/tickets/{reference}/draft")
async def draft_reply(request: Request, reference: str):
    staff, form = await staff_form(request)
    may_post(request, "draft", 30, 60)
    composer = form_text(form, "body", multiline=True)
    then_status = form_text(form, "then_status")
    with database(request).connect() as db:
        ticket, _ = load_ticket(db, staff, reference, WORK)
        public = thread(db, ticket["id"], public_only=True)
    if ticket["language"] not in LANGUAGES:
        return ticket_page(request, reference, error="Choose a reply language under Correct the labels before generating a draft.", composer=composer,
                           then_status=then_status)
    config = settings(request)
    try:
        draft, used = await run_in_threadpool(
            draft_with_fallbacks, public, ticket["language"], ticket["script"], config.draft_models, category=ticket["category"],
        )
    except DraftError as exc:
        return ticket_page(request, reference, error=str(exc), composer=composer, then_status=then_status)
    LOGGER.info("draft written reference=%s model=%s", reference, used.label)
    # Keep whatever the agent already typed and add the draft below it.
    return ticket_page(request, reference, composer=f"{composer}\n\n{draft}" if composer else draft, then_status=then_status,
                       notice=f"Draft written by {used.label}. Check and edit it before sending.")


@router.post("/staff/tickets/{reference}/insert-reply")
async def insert_saved_reply(request: Request, reference: str):
    """Add a saved reply to the message box. Nothing is sent until the agent presses Send reply."""
    staff, form = await staff_form(request)
    composer = form_text(form, "body", multiline=True)
    then_status = form_text(form, "then_status")
    reply_id = form_int(form, "reply_id")
    with database(request).connect() as db:
        load_ticket(db, staff, reference, WORK)
        try:
            text = reply_text(db, staff, reply_id) if reply_id is not None else None
        except NotFound:
            text = None
    if text is None:
        return ticket_page(request, reference, error="That saved reply could not be found. Someone may have removed it. Choose another.",
                           composer=composer, then_status=then_status)
    # Keep whatever the agent already typed and add the saved reply below it, as drafts do.
    return ticket_page(request, reference, composer=f"{composer}\n\n{text}" if composer else text, then_status=then_status,
                       chosen_reply=reply_id, notice="Saved reply added. Check and edit it before sending.")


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
        # The transfer and label forms reopen with the error inside them and the choices kept.
        panel = form_text(form, "panel")
        kept = {key: form_text(form, key, multiline=key == "reason") for key in ("queue", "review_queue", "reason", *LABELS)}
        return ticket_page(request, reference, error=str(exc), panel=panel if panel in ("transfer", "labels") else None,
                           submitted=kept)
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
    done = "withdrawn" if decision == "withdraw" else "decided"
    return back_to(reference, done) if still_visible else RedirectResponse("/staff/queues", 303)
