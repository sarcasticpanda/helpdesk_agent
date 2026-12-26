"""Team-scoped ticket access, assignment, sharing, cross-team approvals, and notifications.

Functions take an open write connection so each action and its history and
notification rows commit together. They raise ``Invalid`` for requests the
person can fix, ``Forbidden`` when they may see but not act, and ``NotFound``
when they may not know a record exists.
"""

import logging

from .audit import audit
from .errors import Forbidden, Invalid, NotFound
from .labels import APPROVAL_STATUSES, LABELS, QUEUES
from .sla import utc_now
from .text import clean_text


LOGGER = logging.getLogger("helpdesk")
SHARE_RULE_FIELDS = ("language", "category", "urgency")
WORK, COLLABORATE = "work", "collaborate"
MAX_NOTE = 400
# A withdrawn request never happened as far as access is concerned. Decided requests
# keep the asked team's read access, so the record of what they approved stays visible.
GRANTS_ACCESS = "ap.status != 'withdrawn'"


def team_name(team: str) -> str:
    return f"{QUEUES[team]} team"


def _marks(values) -> str:
    return ",".join("?" * len(values))


def _note(text, field: str) -> str:
    cleaned = clean_text(text)
    if not 1 <= len(cleaned) <= MAX_NOTE:
        raise Invalid(f"Enter {field} ({MAX_NOTE} characters at most).")
    return cleaned


def staff_name(db, user_id: int) -> str:
    return db.execute("SELECT COALESCE(NULLIF(display_name, ''), username) FROM staff WHERE id = ?", (user_id,)).fetchone()[0]


# Access ---------------------------------------------------------------------

def ticket_access(db, staff: dict, ticket) -> str | None:
    """Work access lets staff change a ticket. Collaborate access lets them read it and add notes.

    Admins and members of the owning team work a ticket. Teams it is shared with,
    or asked to approve, collaborate. Assignment alone never grants access.
    """
    if staff["role"] == "admin" or ticket["queue"] in staff["teams"]:
        return WORK
    teams = tuple(staff["teams"])
    if teams and db.execute(
        f"SELECT 1 FROM ticket_shares WHERE ticket_id = ? AND team IN ({_marks(teams)}) "
        f"UNION ALL SELECT 1 FROM approvals ap WHERE ap.ticket_id = ? AND ap.team IN ({_marks(teams)}) AND {GRANTS_ACCESS} LIMIT 1",
        (ticket["id"], *teams, ticket["id"], *teams),
    ).fetchone():
        return COLLABORATE
    return None


def load_ticket(db, staff: dict, reference: str, need: str = WORK):
    """Fetch a ticket the person may open, with their access level.

    A ticket they can't open is reported as not found, so its existence stays hidden.
    """
    ticket = db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone()
    access = ticket_access(db, staff, ticket) if ticket else None
    if access is None:
        raise NotFound("That ticket could not be found, or it belongs to a team you're not in.")
    if need == WORK and access != WORK:
        raise Forbidden(f"Only the {team_name(ticket['queue'])} can change this ticket. You can read it and add internal notes.")
    return ticket, access


def load_for_withdrawal(db, staff: dict, reference: str, approval_id: int):
    """Fetch a ticket to withdraw an approval request on.

    The requester can withdraw their own pending request even after leaving the
    team that owns the ticket, so it doesn't wait for an admin. Anyone else needs
    collaborate access, as for other team actions.
    """
    own_request = -2 ** 63 <= approval_id < 2 ** 63 and db.execute(
        "SELECT t.* FROM tickets t JOIN approvals a ON a.ticket_id = t.id "
        "WHERE t.reference = ? AND a.id = ? AND a.requested_by = ? AND a.status = 'pending'",
        (reference, approval_id, staff["id"]),
    ).fetchone()
    return own_request or load_ticket(db, staff, reference, COLLABORATE)[0]


def require_work(db, staff: dict, ticket) -> None:
    if ticket_access(db, staff, ticket) != WORK:
        raise Forbidden(f"Only the {team_name(ticket['queue'])} can do this.")


def shared_condition(staff: dict, alias: str = "t") -> tuple[str, tuple]:
    """Tickets that another team shared with, or sent for approval to, one of this person's teams."""
    teams = tuple(staff["teams"]) or ("",)
    return (
        f"(EXISTS (SELECT 1 FROM ticket_shares s WHERE s.ticket_id = {alias}.id AND s.team IN ({_marks(teams)})) "
        f"OR EXISTS (SELECT 1 FROM approvals ap WHERE ap.ticket_id = {alias}.id AND ap.team IN ({_marks(teams)}) AND {GRANTS_ACCESS}))",
        (*teams, *teams),
    )


def awaiting_condition(staff: dict, alias: str = "t") -> tuple[str, tuple]:
    """Tickets with a pending approval this person may decide. Mirrors ``can_decide``."""
    teams = tuple(staff["teams"]) or ("",)
    team_filter = "" if staff["role"] == "admin" else f" AND ap.team IN ({_marks(teams)})"
    return (
        f"({alias}.queue NOT IN ({_marks(teams)}) AND EXISTS (SELECT 1 FROM approvals ap WHERE ap.ticket_id = {alias}.id "
        f"AND ap.status = 'pending' AND ap.requested_by != ?{team_filter}))",
        (*teams, staff["id"], *(() if staff["role"] == "admin" else teams)),
    )


def visible_condition(staff: dict, alias: str = "t") -> tuple[str, tuple]:
    """SQL condition that limits a ticket query to tickets this person can open. Mirrors ``ticket_access``."""
    if staff["role"] == "admin":
        return "1 = 1", ()
    teams = tuple(staff["teams"]) or ("",)
    shared, shared_args = shared_condition(staff, alias)
    return f"({alias}.queue IN ({_marks(teams)}) OR {shared})", (*teams, *shared_args)


def is_member(db, user_id: int, team: str) -> bool:
    return bool(db.execute(
        "SELECT 1 FROM team_members JOIN staff ON staff.id = user_id WHERE user_id = ? AND team = ? AND active = 1",
        (user_id, team),
    ).fetchone())


def team_roster(db, team: str) -> list[dict]:
    return [dict(row) for row in db.execute(
        "SELECT staff.id, COALESCE(NULLIF(display_name, ''), username) AS name, team_members.role, staff.role AS staff_role FROM team_members "
        "JOIN staff ON staff.id = user_id WHERE team = ? AND active = 1 ORDER BY team_members.role = 'member', name",
        (team,),
    )]


def team_member_ids(db, *teams: str) -> set[int]:
    if not teams:
        return set()
    return {row[0] for row in db.execute(
        f"SELECT user_id FROM team_members JOIN staff ON staff.id = user_id WHERE active = 1 AND team IN ({_marks(teams)})", teams,
    )}


# Notifications --------------------------------------------------------------

def notify(db, user_ids, ticket_id: int | None, body: str, *, actor_id: int | None = None) -> None:
    """Send one in-app notification per active recipient. The actor is never notified."""
    recipients = sorted({user_id for user_id in user_ids if user_id and user_id != actor_id})
    if not recipients:
        return
    db.execute(
        f"INSERT INTO notifications(user_id, ticket_id, body, created_at) "
        f"SELECT id, ?, ?, ? FROM staff WHERE active = 1 AND id IN ({_marks(recipients)})",
        (ticket_id, body, utc_now().isoformat(), *recipients),
    )


def unread_count(db, staff: dict) -> int:
    visible, args = visible_condition(staff)
    return db.execute(
        f"SELECT count(*) FROM notifications n LEFT JOIN tickets t ON t.id = n.ticket_id "
        f"WHERE n.user_id = ? AND n.read_at IS NULL AND (n.ticket_id IS NULL OR {visible})",
        (staff["id"], *args),
    ).fetchone()[0]


def notification_list(db, staff: dict, limit: int = 60) -> list[dict]:
    """Recent notifications, unread first, with the ticket's reference and subject. Any about a ticket the person can
    no longer open are hidden."""
    visible, args = visible_condition(staff)
    return [dict(row) for row in db.execute(
        f"SELECT n.id, n.body, n.created_at, n.read_at, t.reference, t.subject FROM notifications n LEFT JOIN tickets t ON t.id = n.ticket_id "
        f"WHERE n.user_id = ? AND (n.ticket_id IS NULL OR {visible}) ORDER BY n.read_at IS NOT NULL, n.id DESC LIMIT ?",
        (staff["id"], *args, limit),
    )]


def mark_all_read(db, user_id: int) -> None:
    db.execute("UPDATE notifications SET read_at = ? WHERE user_id = ? AND read_at IS NULL", (utc_now().isoformat(), user_id))


# Share rules and intake -----------------------------------------------------

def share_rules(db) -> list[dict]:
    return [dict(row) for row in db.execute("SELECT * FROM share_rules ORDER BY id")]


def save_share_rule(db, rule_id: int | None, filters: dict, team: str, enabled: bool) -> str:
    if team not in QUEUES:
        raise Invalid("Choose a team to share with.")
    if set(filters) != set(SHARE_RULE_FIELDS) or any(value and value not in LABELS[key] for key, value in filters.items()):
        raise Invalid("Choose a valid condition for each field.")
    if not any(filters.values()):
        raise Invalid("Choose at least one condition so the team is not told about every ticket.")
    values = (*(filters[key] for key in SHARE_RULE_FIELDS), team, int(enabled))
    if rule_id:
        if not db.execute("UPDATE share_rules SET language = ?, category = ?, urgency = ?, team = ?, enabled = ? WHERE id = ?", (*values, rule_id)).rowcount:
            raise NotFound("That share rule no longer exists.")
    else:
        db.execute("INSERT INTO share_rules(language, category, urgency, team, enabled) VALUES (?, ?, ?, ?, ?)", values)
    return f"Saved share rule for {QUEUES[team]}"


def delete_share_rule(db, rule_id: int | None) -> str:
    if not rule_id or not db.execute("DELETE FROM share_rules WHERE id = ?", (rule_id,)).rowcount:
        raise NotFound("That share rule no longer exists.")
    return f"Removed share rule {rule_id}"


def matching_share_teams(db, labels: dict, owning_queue: str) -> list[str]:
    teams = []
    for rule in db.execute("SELECT * FROM share_rules WHERE enabled = 1 ORDER BY id"):
        matches = all(not rule[key] or rule[key] == labels.get(key) for key in SHARE_RULE_FIELDS)
        if matches and rule["team"] != owning_queue and rule["team"] not in teams:
            teams.append(rule["team"])
    return teams


def on_ticket_created(db, ticket_id: int, reference: str, queue: str, labels: dict, *, alert: bool) -> None:
    """Apply share rules at intake and alert the owning team about Urgent tickets.

    Share rules run once, on the effective labels chosen at intake. Sample loading
    passes ``alert=False``, which shares tickets without creating notifications.
    """
    shared = matching_share_teams(db, labels, queue)
    now = utc_now().isoformat()
    for team in shared:
        db.execute(
            "INSERT OR IGNORE INTO ticket_shares(ticket_id, team, reason, created_at) VALUES (?, ?, 'Share rule', ?)",
            (ticket_id, team, now),
        )
        audit(db, ticket_id, None, "Shared with team", f"{team_name(team)} by share rule")
    if not alert:
        return
    urgent_targets = team_member_ids(db, queue) if labels.get("urgency") == "urgent" else set()
    notify(db, urgent_targets, ticket_id, f"Urgent ticket {reference} arrived in {QUEUES[queue]}.")
    notify(db, team_member_ids(db, *shared) - urgent_targets, ticket_id,
           f"{reference} in {QUEUES[queue]} was shared with your team.")


# Assignment and transfer ----------------------------------------------------

def can_assign_others(staff: dict, ticket) -> bool:
    return staff["role"] == "admin" or staff["teams"].get(ticket["queue"]) == "lead"


def assign(db, staff: dict, ticket, assignee_id: int | None) -> None:
    current = ticket["assignee_id"]
    if assignee_id == current:
        return
    if not can_assign_others(staff, ticket):
        taking = assignee_id == staff["id"] and current is None
        releasing = assignee_id is None and current == staff["id"]
        if not (taking or releasing):
            if assignee_id in (staff["id"], None):  # someone else holds it
                raise Invalid(f"Already assigned to {staff_name(db, current)}. Ask them or a lead to release it.")
            raise Invalid("Only a team lead or an admin can assign this ticket to someone else.")
    if assignee_id is not None and not is_member(db, assignee_id, ticket["queue"]):
        raise Invalid(f"Choose an active member of the {team_name(ticket['queue'])}.")
    db.execute("UPDATE tickets SET assignee_id = ? WHERE id = ?", (assignee_id, ticket["id"]))
    if assignee_id is None:
        audit(db, ticket["id"], staff["id"], "Unassigned", "The ticket returned to the team queue.")
        return
    audit(db, ticket["id"], staff["id"], "Assigned", f"Assigned to {staff_name(db, assignee_id)}")
    notify(db, [assignee_id], ticket["id"], f"{staff['name']} assigned {ticket['reference']} to you.", actor_id=staff["id"])


def unassign_where(db, actor_id: int, why: str, condition: str, args: tuple) -> None:
    """Clear assignments matching a condition, with a history entry on each ticket."""
    for row in db.execute(f"SELECT id FROM tickets WHERE assignee_id IS NOT NULL AND {condition}", args).fetchall():
        audit(db, row["id"], actor_id, "Unassigned", why)
    db.execute(f"UPDATE tickets SET assignee_id = NULL WHERE assignee_id IS NOT NULL AND {condition}", args)


def transfer(db, staff: dict, ticket, new_queue: str, reason: str) -> None:
    """Prepare a ticket to move to another team's queue. Call before changing ``tickets.queue``.

    The previous team keeps read access, except Triage, whose job ends at routing.
    An assignee outside the receiving team is removed, and a pending approval from
    the receiving team is withdrawn because a team can't approve its own ticket.
    """
    previous = ticket["queue"]
    now = utc_now().isoformat()
    if previous != "triage":
        db.execute(
            "INSERT OR IGNORE INTO ticket_shares(ticket_id, team, added_by, reason, created_at) VALUES (?, ?, ?, ?, ?)",
            (ticket["id"], previous, staff["id"], f"Owned the ticket before it moved to {QUEUES[new_queue]}", now),
        )
    db.execute("DELETE FROM ticket_shares WHERE ticket_id = ? AND team = ?", (ticket["id"], new_queue))
    if db.execute(
        "UPDATE approvals SET status = 'withdrawn', decided_by = ?, decided_at = ? WHERE ticket_id = ? AND team = ? AND status = 'pending'",
        (staff["id"], now, ticket["id"], new_queue),
    ).rowcount:
        audit(db, ticket["id"], staff["id"], "Approval withdrawn", f"The {team_name(new_queue)} now owns the ticket.")
    if ticket["assignee_id"] and not is_member(db, ticket["assignee_id"], new_queue):
        unassign_where(db, staff["id"], f"The previous assignee is not in the {team_name(new_queue)}.", "id = ?", (ticket["id"],))
    notify(db, team_member_ids(db, new_queue), ticket["id"],
           f"{staff['name']} transferred {ticket['reference']} to {QUEUES[new_queue]}: {reason}", actor_id=staff["id"])
    LOGGER.info("ticket transferred reference=%s from=%s to=%s user=%s", ticket["reference"], previous, new_queue, staff["username"])


# Sharing --------------------------------------------------------------------

def shared_teams(db, ticket_id: int) -> list[dict]:
    return [dict(row) for row in db.execute(
        "SELECT s.team, s.reason, s.created_at, COALESCE(NULLIF(st.display_name, ''), st.username) AS added_by FROM ticket_shares s "
        "LEFT JOIN staff st ON st.id = s.added_by WHERE s.ticket_id = ? ORDER BY s.created_at",
        (ticket_id,),
    )]


def share_with_team(db, staff: dict, ticket, team: str, reason: str) -> None:
    if team not in QUEUES or team == ticket["queue"]:
        raise Invalid("Choose a team other than the one that owns this ticket.")
    reason = _note(reason, "a reason")
    inserted = db.execute(
        "INSERT OR IGNORE INTO ticket_shares(ticket_id, team, added_by, reason, created_at) VALUES (?, ?, ?, ?, ?)",
        (ticket["id"], team, staff["id"], reason, utc_now().isoformat()),
    ).rowcount
    if not inserted:
        raise Invalid(f"This ticket is already shared with the {team_name(team)}.")
    audit(db, ticket["id"], staff["id"], "Shared with team", f"{team_name(team)}. {reason}")
    notify(db, team_member_ids(db, team), ticket["id"],
           f"{staff['name']} shared {ticket['reference']} with your team: {reason}", actor_id=staff["id"])


# Cross-team approvals -------------------------------------------------------

def approvals(db, ticket_id: int) -> list[dict]:
    return [dict(row) for row in db.execute(
        "SELECT a.*, COALESCE(NULLIF(r.display_name, ''), r.username) AS requester, "
        "COALESCE(NULLIF(d.display_name, ''), d.username) AS decider FROM approvals a "
        "JOIN staff r ON r.id = a.requested_by LEFT JOIN staff d ON d.id = a.decided_by "
        "WHERE a.ticket_id = ? ORDER BY a.status != 'pending', a.id DESC",
        (ticket_id,),
    )]


def pending_approval_teams(db, ticket_id: int) -> list[str]:
    """Teams with a pending approval. A ticket can't be resolved until this is empty."""
    return [row[0] for row in db.execute(
        "SELECT DISTINCT team FROM approvals WHERE ticket_id = ? AND status = 'pending' ORDER BY team", (ticket_id,),
    )]


def can_decide(staff: dict, approval, owning_queue: str) -> bool:
    """A decider is outside the owning team, is not the requester, and is in the asked team or an admin."""
    if approval["status"] != "pending" or approval["requested_by"] == staff["id"] or owning_queue in staff["teams"]:
        return False
    return staff["role"] == "admin" or approval["team"] in staff["teams"]


def eligible_reviewers(db, team: str, owning_queue: str, requester_id: int) -> set[int]:
    return team_member_ids(db, team) - team_member_ids(db, owning_queue) - {requester_id}


def request_approval(db, staff: dict, ticket, team: str, request: str) -> None:
    if ticket["status"] == "resolved":
        raise Invalid("Reopen the ticket before asking another team to approve it.")
    if team not in QUEUES or team in (ticket["queue"], "triage"):
        raise Invalid("Ask a team other than Triage or the team that owns this ticket.")
    request = _note(request, "what the team should approve")
    if db.execute("SELECT 1 FROM approvals WHERE ticket_id = ? AND team = ? AND status = 'pending'", (ticket["id"], team)).fetchone():
        raise Invalid(f"A request to the {team_name(team)} is already pending.")
    reviewers = eligible_reviewers(db, team, ticket["queue"], staff["id"])
    if not reviewers:
        raise Invalid(f"The {team_name(team)} has no active member outside the {team_name(ticket['queue'])} who can approve this.")
    db.execute(
        "INSERT INTO approvals(ticket_id, team, requested_by, request, created_at) VALUES (?, ?, ?, ?, ?)",
        (ticket["id"], team, staff["id"], request, utc_now().isoformat()),
    )
    audit(db, ticket["id"], staff["id"], "Approval requested", f"{team_name(team)}: {request}")
    notify(db, reviewers, ticket["id"], f"{staff['name']} asked your team to approve {ticket['reference']}: {request}")


def _pending(db, ticket, approval_id: int):
    if not -2 ** 63 <= approval_id < 2 ** 63:
        raise NotFound("That approval request could not be found.")
    row = db.execute("SELECT * FROM approvals WHERE id = ? AND ticket_id = ?", (approval_id, ticket["id"])).fetchone()
    if not row:
        raise NotFound("That approval request could not be found.")
    if row["status"] != "pending":
        raise Invalid("This request was already decided. Reload the ticket to see the result.")
    return row


def decide_approval(db, staff: dict, ticket, approval_id: int, decision: str, note: str) -> None:
    row = _pending(db, ticket, approval_id)
    if decision not in ("approved", "declined"):
        raise Invalid("Choose approve or decline.")
    if row["requested_by"] == staff["id"]:
        raise Invalid("Someone other than the requester must decide this request.")
    if not can_decide(staff, row, ticket["queue"]):
        raise Invalid(f"Only a {team_name(row['team'])} member or an admin outside the {team_name(ticket['queue'])} can decide this request.")
    if decision == "declined":
        note = _note(note, "a reason for declining")
    else:
        note = _note(note, "a note") if clean_text(note) else ""
    db.execute(
        "UPDATE approvals SET status = ?, decided_by = ?, decision_note = ?, decided_at = ? WHERE id = ? AND status = 'pending'",
        (decision, staff["id"], note, utc_now().isoformat(), row["id"]),
    )
    verb = APPROVAL_STATUSES[decision].lower()
    audit(db, ticket["id"], staff["id"], f"Approval {verb}", f"{team_name(row['team'])}. {note}".strip())
    notify(db, [row["requested_by"], ticket["assignee_id"]], ticket["id"],
           f"{team_name(row['team'])} {verb} the request on {ticket['reference']}.", actor_id=staff["id"])


def withdraw_approval(db, staff: dict, ticket, approval_id: int) -> None:
    row = _pending(db, ticket, approval_id)
    if staff["role"] != "admin" and row["requested_by"] != staff["id"]:
        raise Invalid("Only the requester or an admin can withdraw this request.")
    db.execute(
        "UPDATE approvals SET status = 'withdrawn', decided_by = ?, decided_at = ? WHERE id = ? AND status = 'pending'",
        (staff["id"], utc_now().isoformat(), row["id"]),
    )
    audit(db, ticket["id"], staff["id"], "Approval withdrawn", team_name(row["team"]))


def warn_orphaned_approvals(db, actor_id: int, *, asked=(), owned=(), ticket_id: int | None = None) -> None:
    """Tell requesters when a change leaves nobody able to decide their pending request.

    Only the requests a change can affect are checked: those addressed to the
    ``asked`` teams (a reviewer left), those on tickets the ``owned`` teams own (a
    reviewer joined the owning team, so can't decide), and those on a transferred
    ticket. Call it after the change, because reviewers are counted from the
    current teams. The request stays pending so nothing is approved by default.
    The requester or an admin can withdraw it, or an admin can add a reviewer.
    """
    for row in db.execute(
        "SELECT a.team, a.ticket_id, a.requested_by, t.queue, t.reference FROM approvals a JOIN tickets t ON t.id = a.ticket_id "
        f"WHERE a.status = 'pending' AND (a.team IN ({_marks(asked)}) OR t.queue IN ({_marks(owned)}) OR t.id = ?)",
        (*asked, *owned, ticket_id),
    ).fetchall():
        if not eligible_reviewers(db, row["team"], row["queue"], row["requested_by"]):
            notify(db, [row["requested_by"]], row["ticket_id"],
                   f"Nobody in the {team_name(row['team'])} can decide your request on {row['reference']} now. Withdraw it or ask an admin to add a reviewer.",
                   actor_id=actor_id)


# Customer context -----------------------------------------------------------

def customer_history(db, staff: dict, ticket, limit: int = 8) -> tuple[list[dict], int]:
    """The customer's other tickets that this viewer can open, and a count of the rest.

    Customer email addresses are not verified, so tickets the viewer can't open
    are counted but never listed.
    """
    visible, args = visible_condition(staff)
    same_customer = "t.email = ? COLLATE NOCASE AND t.id != ?"
    rows = [dict(row) for row in db.execute(
        f"SELECT t.reference, t.subject, t.queue, t.status, t.created_at FROM tickets t WHERE {same_customer} AND {visible} "
        "ORDER BY t.id DESC LIMIT ?",
        (ticket["email"], ticket["id"], *args, limit),
    )]
    hidden = db.execute(f"SELECT count(*) FROM tickets t WHERE {same_customer} AND NOT {visible}", (ticket["email"], ticket["id"], *args)).fetchone()[0]
    return rows, hidden
