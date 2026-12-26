"""People and teams directory, account administration, and notifications."""

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from ..errors import Invalid
from ..labels import TEAMS
from ..people import ROLES, create_person, directory, reset_password, set_membership, update_person
from ..teams import mark_all_read, notification_list, team_roster
from ..web import acting_staff, database, form_int, form_text, page, require_staff, staff_form


router = APIRouter()
SAVED = {"person": "Person updated.", "team": "Team membership updated."}
# Domain errors that are about one field, so the page can mark that field. Anything else shows for the whole form.
FIELD_ERRORS = {
    "Enter a display name of 1 to 60 characters.": "display_name",
    "Use 3 to 40 lowercase letters, numbers, dots, dashes, or underscores for the username.": "username",
    "That username is already taken.": "username",
    "Choose a valid role.": "role",
    "Choose a person.": "user_id",
}


def team_choices(form) -> dict[str, str]:
    """Every submitted team role, unfiltered, so the domain rejects bad values instead of ignoring them."""
    return {key[len("team_"):]: form_text(form, key) for key in form.keys() if key.startswith("team_")}


def people_page(request: Request, *, error=None, error_at=None, draft=None, saved=None, saved_team=None, issued=None, unled=()):
    """The directory. ``error_at`` names the form an error came from (``add``, ``person-3``, ``team-billing``)."""
    staff = require_staff(request)
    with database(request).connect() as db:
        people = directory(db)
        rosters = {team: team_roster(db, team) for team in TEAMS}
    # Agents first: admins already see every ticket, so they rarely need a team.
    is_admin = staff["role"] == "admin"
    # Leads add plain agents only. Admins are managed by admins.
    candidates = {team: sorted((person for person in people if person["active"] and team not in person["teams"]
                                and (is_admin or person["role"] == "agent")),
                               key=lambda person: (person["role"] == "admin", person["name"].lower())) for team in TEAMS}
    manages = set(TEAMS) if is_admin else {team for team, role in staff["teams"].items() if role == "lead"}
    # Admins edit agents, and only the owner also edits admins. Every other row is read-only.
    editable = {person["id"] for person in people if is_admin and (person["role"] == "agent" or staff["is_owner"])}
    places = {f"person-{person_id}" for person_id in editable} | {f"team-{team}" for team in manages} | ({"add"} if is_admin else set())
    if error_at not in places:
        error_at = None  # the error shows at the top of the page instead
    # Checked against the rosters, so a crafted link can't show a false warning.
    leaderless = [team for team in TEAMS if team in unled and all(member["role"] != "lead" for member in rosters[team])]
    return page(request, "people.html", status=422 if error else 200, people=people, rosters=rosters, roles=ROLES,
                candidates=candidates, error=error, error_at=error_at, error_field=FIELD_ERRORS.get(error) if error_at else None,
                draft=draft or {}, saved=saved, saved_team=saved_team if saved_team in TEAMS else None, issued=issued, manages=manages, editable=editable, leaderless=leaderless)


def saved_redirect(saved: str, unled: list[str], anchor: str = "") -> RedirectResponse:
    """Back to the directory with the saved notice, naming any team the change left without a lead."""
    warning = f"&unled={','.join(unled)}" if unled else ""
    team = f"&team={anchor.removeprefix('#team-')}" if anchor.startswith("#team-") else ""
    return RedirectResponse(f"/staff/people?saved={saved}{warning}{team}{anchor}", 303)


async def people_action(request: Request, action, *, max_fields: int = 16, place: str | None = None, keep_input: bool = False):
    """Run one people action in a worker thread (password hashing is slow) inside a write transaction.

    Returns (result, None) on success or (None, error page) for a fixable problem. The error shows in the form
    named by ``place``; with ``keep_input`` the add-person form keeps what was typed.
    """
    staff, form = await staff_form(request, max_fields=max_fields)

    def run():
        with database(request).connect(write=True) as db:
            return action(db, acting_staff(db, staff), form)

    try:
        return await run_in_threadpool(run), None
    except Invalid as exc:
        typed = {key: form_text(form, key) for key in ("username", "display_name", "role")} | {
            "teams": team_choices(form), "active": form_text(form, "active") == "on"}
        return None, people_page(request, error=str(exc), error_at=place, draft=typed if keep_input else None)


@router.get("/staff/people")
def people_directory(request: Request, saved: str = "", unled: str = "", team: str = ""):
    # "team" names the card just changed, so its notice shows in that card, where the page scrolls to.
    return people_page(request, saved=SAVED.get(saved), saved_team=team, unled=unled.split(","))


@router.post("/staff/people")
async def add_person(request: Request):
    def action(db, staff, form):
        username = form_text(form, "username").lower()
        password = create_person(db, staff, username, form_text(form, "display_name"), form_text(form, "role"), team_choices(form))
        return {"username": username, "password": password, "new": True}

    issued, failure = await people_action(request, action, max_fields=24, place="add", keep_input=True)
    # Show the temporary password once. It is never stored in plain text or put in a URL.
    return failure or people_page(request, issued=issued)


@router.post("/staff/people/{user_id}")
async def edit_person(request: Request, user_id: int):
    def action(db, staff, form):
        return update_person(db, staff, user_id, form_text(form, "display_name"), form_text(form, "role"),
                             form_text(form, "active") == "on", team_choices(form))

    unled, failure = await people_action(request, action, max_fields=24, place=f"person-{user_id}", keep_input=True)
    return failure or saved_redirect("person", unled)


@router.post("/staff/people/{user_id}/password")
async def issue_password(request: Request, user_id: int):
    def action(db, staff, form):
        password = reset_password(db, staff, user_id)
        username = db.execute("SELECT username FROM staff WHERE id = ?", (user_id,)).fetchone()[0]
        return {"username": username, "password": password, "new": False}

    issued, failure = await people_action(request, action, max_fields=24, place=f"person-{user_id}")
    return failure or people_page(request, issued=issued)


@router.post("/staff/teams/{team}")
async def edit_membership(request: Request, team: str):
    def action(db, staff, form):
        user_id = form_int(form, "user_id")
        if user_id is None:
            raise Invalid("Choose a person.")
        return set_membership(db, staff, team, user_id, form_text(form, "role") or None)

    unled, failure = await people_action(request, action, place=f"team-{team}")
    return failure or saved_redirect("team", unled, f"#team-{team}")


@router.get("/staff/notifications")
def notifications_page(request: Request):
    staff = require_staff(request)
    with database(request).connect() as db:
        items = notification_list(db, staff)
    return page(request, "notifications.html", items=items)


@router.post("/staff/notifications/read")
async def read_notifications(request: Request):
    staff, _ = await staff_form(request)
    with database(request).connect(write=True) as db:
        mark_all_read(db, staff["id"])
    return RedirectResponse("/staff/notifications", 303)
