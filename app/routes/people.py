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


def team_choices(form) -> dict[str, str]:
    """Every submitted team role, unfiltered, so the domain rejects bad values instead of ignoring them."""
    return {key[len("team_"):]: form_text(form, key) for key in form.keys() if key.startswith("team_")}


def people_page(request: Request, *, error=None, saved=None, issued=None, unled=()):
    staff = require_staff(request)
    with database(request).connect() as db:
        people = directory(db)
        rosters = {team: team_roster(db, team) for team in TEAMS}
    # Agents first: admins already see every ticket, so they rarely need a team.
    candidates = {team: sorted((person for person in people if person["active"] and team not in person["teams"]),
                               key=lambda person: (person["role"] == "admin", person["name"].lower())) for team in TEAMS}
    manages = set(TEAMS) if staff["role"] == "admin" else {team for team, role in staff["teams"].items() if role == "lead"}
    # Checked against the rosters, so a crafted link can't show a false warning.
    leaderless = [team for team in TEAMS if team in unled and all(member["role"] != "lead" for member in rosters[team])]
    return page(request, "people.html", status=422 if error else 200, people=people, rosters=rosters, roles=ROLES,
                candidates=candidates, error=error, saved=saved, issued=issued, manages=manages, leaderless=leaderless)


def saved_redirect(saved: str, unled: list[str], anchor: str = "") -> RedirectResponse:
    """Back to the directory with the saved notice, naming any team the change left without a lead."""
    warning = f"&unled={','.join(unled)}" if unled else ""
    return RedirectResponse(f"/staff/people?saved={saved}{warning}{anchor}", 303)


async def people_action(request: Request, action, *, max_fields: int = 16):
    """Run one people action in a worker thread (password hashing is slow) inside a write transaction.

    Returns (result, None) on success or (None, error page) for a fixable problem.
    """
    staff, form = await staff_form(request, max_fields=max_fields)

    def run():
        with database(request).connect(write=True) as db:
            return action(db, acting_staff(db, staff), form)

    try:
        return await run_in_threadpool(run), None
    except Invalid as exc:
        return None, people_page(request, error=str(exc))


@router.get("/staff/people")
def people_directory(request: Request, saved: str = "", unled: str = ""):
    return people_page(request, saved=SAVED.get(saved), unled=unled.split(","))


@router.post("/staff/people")
async def add_person(request: Request):
    def action(db, staff, form):
        username = form_text(form, "username").lower()
        password = create_person(db, staff, username, form_text(form, "display_name"), form_text(form, "role"), team_choices(form))
        return {"username": username, "password": password, "new": True}

    issued, failure = await people_action(request, action, max_fields=24)
    # Show the temporary password once. It is never stored in plain text or put in a URL.
    return failure or people_page(request, issued=issued)


@router.post("/staff/people/{user_id}")
async def edit_person(request: Request, user_id: int):
    def action(db, staff, form):
        return update_person(db, staff, user_id, form_text(form, "display_name"), form_text(form, "role"),
                             form_text(form, "active") == "on", team_choices(form))

    unled, failure = await people_action(request, action, max_fields=24)
    return failure or saved_redirect("person", unled)


@router.post("/staff/people/{user_id}/password")
async def issue_password(request: Request, user_id: int):
    def action(db, staff, form):
        password = reset_password(db, staff, user_id)
        username = db.execute("SELECT username FROM staff WHERE id = ?", (user_id,)).fetchone()[0]
        return {"username": username, "password": password, "new": False}

    issued, failure = await people_action(request, action, max_fields=24)
    return failure or people_page(request, issued=issued)


@router.post("/staff/teams/{team}")
async def edit_membership(request: Request, team: str):
    def action(db, staff, form):
        user_id = form_int(form, "user_id")
        if user_id is None:
            raise Invalid("Choose a person.")
        return set_membership(db, staff, team, user_id, form_text(form, "role") or None)

    unled, failure = await people_action(request, action)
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
