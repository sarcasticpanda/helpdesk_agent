"""Staff accounts and team membership, with the owner and admin safeguards.

Order of checks in every action: is the actor allowed to manage people at all,
does the target exist, and may the actor manage this particular target. That
order keeps agents from probing which staff ids exist.
"""

import re
import secrets

from .audit import audit
from .auth import end_sessions, hashed_password, verify_password
from .errors import Forbidden, Invalid, NotFound
from .labels import TEAM_ROLES, TEAMS
from .teams import team_name, team_roster, unassign_where, warn_orphaned_approvals
from .text import clean_text


ROLES = {"agent": "Agent", "admin": "Admin"}
USERNAME = re.compile(r"[a-z0-9][a-z0-9._-]{2,39}")
MIN_PASSWORD, MAX_PASSWORD = 10, 1024
SQLITE_INT = range(-2 ** 63, 2 ** 63)


def directory(db) -> list[dict]:
    people = [dict(row) for row in db.execute(
        "SELECT id, username, display_name, role, active, is_owner FROM staff "
        "ORDER BY is_owner DESC, active DESC, role = 'agent', lower(COALESCE(NULLIF(display_name, ''), username)), username"
    )]
    memberships: dict[int, dict] = {}
    for row in db.execute("SELECT user_id, team, role FROM team_members ORDER BY team"):
        memberships.setdefault(row["user_id"], {})[row["team"]] = row["role"]
    for person in people:
        person["name"] = person["display_name"] or person["username"]
        person["teams"] = memberships.get(person["id"], {})
    return people


def _temporary_password() -> str:
    return secrets.token_urlsafe(12)


def _clean_name(display_name) -> str:
    name = clean_text(display_name)
    if not 1 <= len(name) <= 60:
        raise Invalid("Enter a display name of 1 to 60 characters.")
    return name


def _clean_teams(teams: dict[str, str]) -> dict[str, str]:
    """Validate submitted team roles. An empty role means not in that team."""
    chosen = {team: role for team, role in teams.items() if role}
    if any(team not in TEAMS or role not in TEAM_ROLES for team, role in chosen.items()):
        raise Invalid("Choose a valid role for each team.")
    return chosen


def _require_admin(actor: dict) -> None:
    if actor["role"] != "admin":
        raise Forbidden("Only admins can manage people.")


def _require_owner_for(actor: dict, *roles: str) -> None:
    if "admin" in roles and not actor["is_owner"]:
        raise Forbidden("Only the owner can add, change, or reset admins.")


def _target(db, user_id: int):
    if user_id not in SQLITE_INT:
        raise NotFound("That person could not be found.")
    target = db.execute("SELECT * FROM staff WHERE id = ?", (user_id,)).fetchone()
    if not target:
        raise NotFound("That person could not be found.")
    return target


def _replace_teams(db, user_id: int, teams: dict[str, str]) -> None:
    db.execute("DELETE FROM team_members WHERE user_id = ?", (user_id,))
    db.executemany("INSERT INTO team_members(user_id, team, role) VALUES (?, ?, ?)", ((user_id, team, role) for team, role in teams.items()))


def _leaderless(db, teams) -> list[str]:
    """The teams among these that have no active lead, so the saved notice can warn about them."""
    return [team for team in sorted(teams) if all(member["role"] != "lead" for member in team_roster(db, team))]


def create_person(db, actor: dict, username: str, display_name: str, role: str, teams: dict[str, str]) -> str:
    """Create an account and return its one-time temporary password."""
    _require_admin(actor)
    if role not in ROLES:
        raise Invalid("Choose a valid role.")
    _require_owner_for(actor, role)
    username = clean_text(username).lower()
    if not USERNAME.fullmatch(username):
        raise Invalid("Use 3 to 40 lowercase letters, numbers, dots, dashes, or underscores for the username.")
    name, teams = _clean_name(display_name), _clean_teams(teams)
    if db.execute("SELECT 1 FROM staff WHERE username = ?", (username,)).fetchone():
        raise Invalid("That username is already taken.")
    password = _temporary_password()
    user_id = db.execute(
        "INSERT INTO staff(username, password_hash, role, display_name, must_change_password) VALUES (?, ?, ?, ?, 1)",
        (username, hashed_password(password), role, name),
    ).lastrowid
    _replace_teams(db, user_id, teams)
    audit(db, None, actor["id"], "Person added", f"{username} as {ROLES[role]}")
    return password


def update_person(db, actor: dict, user_id: int, display_name: str, role: str, active: bool, teams: dict[str, str]) -> list[str]:
    """Save an account and its teams. Returns the teams this change left without a lead."""
    _require_admin(actor)
    target = _target(db, user_id)
    if role not in ROLES:
        raise Invalid("Choose a valid role.")
    _require_owner_for(actor, target["role"], role)
    if target["is_owner"] and (role != "admin" or not active):
        raise Invalid("The owner always stays an active admin.")
    if target["id"] == actor["id"] and not active:
        raise Invalid("You can't deactivate your own account.")
    name, teams = _clean_name(display_name), _clean_teams(teams)
    if not active and not target["active"] and teams:
        raise Invalid("Reactivate this person before adding them to a team.")
    if not active:
        teams = {}  # An inactive person belongs to no team; an admin re-adds teams on reactivation.
    old_teams = dict(db.execute("SELECT team, role FROM team_members WHERE user_id = ?", (user_id,)).fetchall())
    db.execute("UPDATE staff SET display_name = ?, role = ?, active = ? WHERE id = ?", (name, role, int(active), user_id))
    _replace_teams(db, user_id, teams)
    if target["active"] and not active:
        end_sessions(db, user_id)
    # Nobody keeps a ticket in a queue they can no longer work.
    unassign_where(db, actor["id"], f"{name} is no longer in that team." if active else f"{name} was deactivated.",
                   "assignee_id = ? AND queue NOT IN (SELECT team FROM team_members WHERE user_id = ?)", (user_id, user_id))
    warn_orphaned_approvals(db, actor["id"], asked=old_teams.keys() - teams.keys(), owned=teams.keys() - old_teams.keys())
    changes = [f"{ROLES[target['role']]} → {ROLES[role]}"] if target["role"] != role else []
    if target["active"] != int(active):
        changes.append("activated" if active else "deactivated")
    audit(db, None, actor["id"], "Person updated", f"{target['username']}" + (f": {', '.join(changes)}" if changes else ""))
    return _leaderless(db, [team for team, old_role in old_teams.items() if old_role == "lead" and teams.get(team) != "lead"])


def reset_password(db, actor: dict, user_id: int) -> str:
    _require_admin(actor)
    target = _target(db, user_id)
    _require_owner_for(actor, target["role"])
    if target["id"] == actor["id"]:
        raise Invalid("Change your own password from Account.")
    if not target["active"]:
        raise Invalid("Reactivate this person before resetting their password.")
    password = _temporary_password()
    db.execute("UPDATE staff SET password_hash = ?, must_change_password = 1 WHERE id = ?", (hashed_password(password), user_id))
    end_sessions(db, user_id)
    audit(db, None, actor["id"], "Password reset", target["username"])
    return password


def set_membership(db, actor: dict, team: str, user_id: int, role: str | None) -> list[str]:
    """Add, change, or remove one person's membership in one team. Returns the team if it is left without a lead.

    Leads may add or remove plain members of their own team. Only admins appoint
    or remove leads, and that includes a lead stepping down.
    """
    if team not in TEAMS or (role is not None and role not in TEAM_ROLES):
        raise Invalid("Choose a valid team and role.")
    is_admin = actor["role"] == "admin"
    if not is_admin and actor["teams"].get(team) != "lead":
        raise Forbidden(f"Only admins and leads of the {team_name(team)} can change its members.")
    target = _target(db, user_id)
    current = db.execute("SELECT role FROM team_members WHERE user_id = ? AND team = ?", (user_id, team)).fetchone()
    was_lead = bool(current) and current["role"] == "lead"
    if not is_admin and (role == "lead" or was_lead):
        raise Forbidden("Only admins can appoint or remove team leads.")
    if not is_admin and target["role"] == "admin":
        raise Forbidden("Only admins can add an admin to a team or remove one.")
    if role and not target["active"]:
        raise Invalid("Reactivate this person before adding them to a team.")
    if role is None:
        db.execute("DELETE FROM team_members WHERE user_id = ? AND team = ?", (user_id, team))
        unassign_where(db, actor["id"], f"{target['username']} left the {team_name(team)}.", "assignee_id = ? AND queue = ?", (user_id, team))
        warn_orphaned_approvals(db, actor["id"], asked=[team])
        audit(db, None, actor["id"], "Team membership removed", f"{target['username']} from {team_name(team)}")
    else:
        db.execute(
            "INSERT INTO team_members(user_id, team, role) VALUES (?, ?, ?) ON CONFLICT (user_id, team) DO UPDATE SET role = excluded.role",
            (user_id, team, role),
        )
        if not current:  # A new member of the owning team can no longer decide its tickets' requests.
            warn_orphaned_approvals(db, actor["id"], owned=[team])
        audit(db, None, actor["id"], "Team membership changed", f"{target['username']} is {TEAM_ROLES[role].lower()} of {team_name(team)}")
    return _leaderless(db, [team]) if was_lead and role != "lead" else []


def change_own_password(db, user: dict, current: str, new: str, confirm: str, keep_token_hash: str) -> None:
    stored = db.execute("SELECT password_hash FROM staff WHERE id = ?", (user["id"],)).fetchone()[0]
    if len(current) > MAX_PASSWORD or not verify_password(stored, current):
        raise Invalid("Your current password was incorrect.")
    if new != confirm:
        raise Invalid("The new passwords don't match.")
    if len(new) < MIN_PASSWORD:
        raise Invalid(f"Use a new password of at least {MIN_PASSWORD} characters.")
    if len(new) > MAX_PASSWORD:
        raise Invalid(f"Use a new password of at most {MAX_PASSWORD} characters.")
    if verify_password(stored, new):
        raise Invalid("Choose a password different from your current one.")
    db.execute("UPDATE staff SET password_hash = ?, must_change_password = 0 WHERE id = ?", (hashed_password(new), user["id"]))
    # Sign out other devices but keep the current session.
    db.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?", (user["id"], keep_token_hash))
    audit(db, None, user["id"], "Password changed", user["username"])
