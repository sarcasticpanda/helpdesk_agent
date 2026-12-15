"""Team-scoped ticket access, assignment, sharing, cross-team approvals, and notifications.

Functions take an open write connection so each action and its audit and
notification rows commit together.
"""

from .errors import NotFound
from .routing import QUEUES
from .sla import utc_now
from .tickets import audit


TEAM_ROLES = {"lead": "Lead", "member": "Member"}
APPROVAL_STATUSES = {"pending": "Pending", "approved": "Approved", "declined": "Declined", "withdrawn": "Withdrawn"}
SHARE_RULE_FIELDS = ("language", "category", "urgency")
WORK, COLLABORATE = "work", "collaborate"
MAX_NOTE = 400


def team_name(team: str) -> str:
    return f"{QUEUES[team]} team"


def _marks(values) -> str:
    return ",".join("?" * len(values))


def _note(text: str, field: str) -> str:
    cleaned = " ".join(str(text).split())
    if not 1 <= len(cleaned) <= MAX_NOTE:
        raise ValueError(f"Enter {field} of 1 to {MAX_NOTE} characters.")
    return cleaned


def staff_name(db, user_id: int) -> str:
    return db.execute("SELECT COALESCE(NULLIF(display_name, ''), username) FROM staff WHERE id = ?", (user_id,)).fetchone()[0]


# Access ---------------------------------------------------------------------

def ticket_access(db, staff: dict, ticket) -> str | None:
    """Work access lets staff change a ticket. Collaborate access lets them read it and add notes."""
    if staff["role"] == "admin" or ticket["queue"] in staff["teams"]:
        return WORK
    teams = tuple(staff["teams"])
    if teams and db.execute(
        f"SELECT 1 FROM ticket_shares WHERE ticket_id = ? AND team IN ({_marks(teams)}) "
        f"UNION ALL SELECT 1 FROM approvals WHERE ticket_id = ? AND team IN ({_marks(teams)}) LIMIT 1",
        (ticket["id"], *teams, ticket["id"], *teams),
    ).fetchone():
        return COLLABORATE
    return None


def shared_condition(staff: dict, alias: str = "t") -> tuple[str, tuple]:
    """Tickets that another team shared with, or sent for approval to, one of this person's teams."""
    teams = tuple(staff["teams"]) or ("",)
    return (
        f"(EXISTS (SELECT 1 FROM ticket_shares s WHERE s.ticket_id = {alias}.id AND s.team IN ({_marks(teams)})) "
        f"OR EXISTS (SELECT 1 FROM approvals ap WHERE ap.ticket_id = {alias}.id AND ap.team IN ({_marks(teams)})))",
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
    """SQL condition that limits a ticket query to tickets this person can open."""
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
        "SELECT staff.id, COALESCE(NULLIF(display_name, ''), username) AS name, team_members.role FROM team_members "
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


def unread_count(db, user_id: int) -> int:
    return db.execute("SELECT count(*) FROM notifications WHERE user_id = ? AND read_at IS NULL", (user_id,)).fetchone()[0]


def notification_list(db, user_id: int, limit: int = 60) -> list[dict]:
    return [dict(row) for row in db.execute(
        "SELECT n.id, n.body, n.created_at, n.read_at, t.reference FROM notifications n "
        "LEFT JOIN tickets t ON t.id = n.ticket_id WHERE n.user_id = ? ORDER BY n.read_at IS NOT NULL, n.id DESC LIMIT ?",
        (user_id, limit),
    )]


def mark_all_read(db, user_id: int) -> None:
    db.execute("UPDATE notifications SET read_at = ? WHERE user_id = ? AND read_at IS NULL", (utc_now().isoformat(), user_id))


# Intake ---------------------------------------------------------------------

def share_rules(db) -> list[dict]:
    return [dict(row) for row in db.execute("SELECT * FROM share_rules ORDER BY id")]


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
            raise ValueError("Only a team lead or an admin can assign this ticket to someone else.")
    if assignee_id is not None and not is_member(db, assignee_id, ticket["queue"]):
        raise ValueError(f"Choose an active member of the {team_name(ticket['queue'])}.")
    db.execute("UPDATE tickets SET assignee_id = ? WHERE id = ?", (assignee_id, ticket["id"]))
    if assignee_id is None:
        audit(db, ticket["id"], staff["id"], "Unassigned", "The ticket returned to the team queue.")
        return
    audit(db, ticket["id"], staff["id"], "Assigned", f"Assigned to {staff_name(db, assignee_id)}")
    notify(db, [assignee_id], ticket["id"], f"{staff['name']} assigned {ticket['reference']} to you.", actor_id=staff["id"])


def transfer(db, staff: dict, ticket, new_queue: str, reason: str) -> None:
    """Record the side effects of moving a ticket to another team's queue.

    The previous team keeps read access, except Triage, whose job ends at routing.
    An assignee outside the receiving team is removed.
    """
    previous = ticket["queue"]
    if previous != "triage":
        db.execute(
            "INSERT OR IGNORE INTO ticket_shares(ticket_id, team, added_by, reason, created_at) VALUES (?, ?, ?, ?, ?)",
            (ticket["id"], previous, staff["id"], f"Owned the ticket before it moved to {QUEUES[new_queue]}", utc_now().isoformat()),
        )
    db.execute("DELETE FROM ticket_shares WHERE ticket_id = ? AND team = ?", (ticket["id"], new_queue))
    # The owning team can't decide its own approval, so a request to the new owner would block resolving forever.
    if db.execute(
        "UPDATE approvals SET status = 'withdrawn', decided_by = ?, decided_at = ? WHERE ticket_id = ? AND team = ? AND status = 'pending'",
        (staff["id"], utc_now().isoformat(), ticket["id"], new_queue),
    ).rowcount:
        audit(db, ticket["id"], staff["id"], "Approval withdrawn", f"The {team_name(new_queue)} now owns the ticket.")
    if ticket["assignee_id"] and not is_member(db, ticket["assignee_id"], new_queue):
        db.execute("UPDATE tickets SET assignee_id = NULL WHERE id = ?", (ticket["id"],))
        audit(db, ticket["id"], staff["id"], "Unassigned", f"The previous assignee is not in the {team_name(new_queue)}.")
    notify(db, team_member_ids(db, new_queue), ticket["id"],
           f"{staff['name']} transferred {ticket['reference']} to {QUEUES[new_queue]}: {reason}", actor_id=staff["id"])


# Sharing --------------------------------------------------------------------

def shared_teams(db, ticket_id: int) -> list[dict]:
    return [dict(row) for row in db.execute(
        "SELECT s.team, s.reason, s.created_at, COALESCE(NULLIF(st.display_name, ''), st.username) AS added_by FROM ticket_shares s "
        "LEFT JOIN staff st ON st.id = s.added_by WHERE s.ticket_id = ? ORDER BY s.created_at",
        (ticket_id,),
    )]


def share_with_team(db, staff: dict, ticket, team: str, reason: str) -> None:
    if team not in QUEUES or team == ticket["queue"]:
        raise ValueError("Choose a team other than the one that owns this ticket.")
    reason = _note(reason, "a reason")
    inserted = db.execute(
        "INSERT OR IGNORE INTO ticket_shares(ticket_id, team, added_by, reason, created_at) VALUES (?, ?, ?, ?, ?)",
        (ticket["id"], team, staff["id"], reason, utc_now().isoformat()),
    ).rowcount
    if not inserted:
        raise ValueError(f"This ticket is already shared with the {team_name(team)}.")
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


def request_approval(db, staff: dict, ticket, team: str, request: str) -> None:
    if team not in QUEUES or team in (ticket["queue"], "triage"):
        raise ValueError("Ask a team other than Triage or the team that owns this ticket.")
    request = _note(request, "what the team should approve")
    if db.execute("SELECT 1 FROM approvals WHERE ticket_id = ? AND team = ? AND status = 'pending'", (ticket["id"], team)).fetchone():
        raise ValueError(f"A request to the {team_name(team)} is already pending.")
    reviewers = team_member_ids(db, team) - team_member_ids(db, ticket["queue"]) - {staff["id"]}
    if not reviewers:
        raise ValueError(f"The {team_name(team)} has no active member outside the {team_name(ticket['queue'])} who can approve this.")
    db.execute(
        "INSERT INTO approvals(ticket_id, team, requested_by, request, created_at) VALUES (?, ?, ?, ?, ?)",
        (ticket["id"], team, staff["id"], request, utc_now().isoformat()),
    )
    audit(db, ticket["id"], staff["id"], "Approval requested", f"{team_name(team)}: {request}")
    notify(db, reviewers, ticket["id"], f"{staff['name']} asked your team to approve {ticket['reference']}: {request}")


def _pending(db, ticket, approval_id: int):
    row = db.execute("SELECT * FROM approvals WHERE id = ? AND ticket_id = ?", (approval_id, ticket["id"])).fetchone()
    if not row:
        raise NotFound("That approval request could not be found.")
    if row["status"] != "pending":
        raise ValueError("This request was already decided. Reload the ticket to see the result.")
    return row


def decide_approval(db, staff: dict, ticket, approval_id: int, decision: str, note: str) -> None:
    row = _pending(db, ticket, approval_id)
    if decision not in ("approved", "declined"):
        raise ValueError("Choose approve or decline.")
    if row["requested_by"] == staff["id"]:
        raise ValueError("Someone other than the requester must decide this request.")
    if not can_decide(staff, row, ticket["queue"]):
        raise ValueError(f"Only a {team_name(row['team'])} member or an admin outside the {team_name(ticket['queue'])} can decide this request.")
    note = _note(note, "a reason for declining") if decision == "declined" or note.strip() else ""
    db.execute(
        "UPDATE approvals SET status = ?, decided_by = ?, decision_note = ?, decided_at = ? WHERE id = ?",
        (decision, staff["id"], note, utc_now().isoformat(), row["id"]),
    )
    verb = APPROVAL_STATUSES[decision].lower()
    audit(db, ticket["id"], staff["id"], f"Approval {verb}", f"{team_name(row['team'])}. {note}".strip())
    notify(db, [row["requested_by"], ticket["assignee_id"]], ticket["id"],
           f"{team_name(row['team'])} {verb} the request on {ticket['reference']}.", actor_id=staff["id"])


def withdraw_approval(db, staff: dict, ticket, approval_id: int) -> None:
    row = _pending(db, ticket, approval_id)
    if staff["role"] != "admin" and row["requested_by"] != staff["id"]:
        raise ValueError("Only the requester or an admin can withdraw this request.")
    db.execute(
        "UPDATE approvals SET status = 'withdrawn', decided_by = ?, decided_at = ? WHERE id = ?",
        (staff["id"], utc_now().isoformat(), row["id"]),
    )
    audit(db, ticket["id"], staff["id"], "Approval withdrawn", team_name(row["team"]))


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
