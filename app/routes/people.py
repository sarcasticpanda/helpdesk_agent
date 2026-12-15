"""People and teams directory, account administration, and notifications."""

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from ..auth import TEAMS
from ..people import ROLES, create_person, directory, reset_password, set_membership, update_person
from ..teams import TEAM_ROLES, mark_all_read, notification_list, team_roster
from ..web import database, form_int, page, require_staff, staff_form


router = APIRouter()
SAVED = {"person": "Person updated.", "team": "Team membership updated."}


def team_choices(form) -> dict[str, str]:
    return {team: role for team in TEAMS if (role := str(form.get(f"team_{team}", ""))) in TEAM_ROLES}


def people_page(request: Request, *, error=None, saved=None, issued=None, status=200):
    staff = require_staff(request)
    with database(request).connect() as db:
        people = directory(db)
        rosters = {team: team_roster(db, team) for team in TEAMS}
    # Agents first: admins already see every ticket, so they rarely need a team.
    candidates = {team: sorted((person for person in people if person["active"] and team not in person["teams"]),
                               key=lambda person: (person["role"] == "admin", person["name"].lower())) for team in TEAMS}
    return page(request, "people.html", status=422 if error else status, people=people, rosters=rosters, roles=ROLES,
                candidates=candidates, error=error, saved=saved, issued=issued,
                manages={team for team, role in staff["teams"].items() if role == "lead"} if staff["role"] != "admin" else set(TEAMS))


@router.get("/staff/people")
def people_directory(request: Request, saved: str = ""):
    return people_page(request, saved=SAVED.get(saved))


@router.post("/staff/people")
async def add_person(request: Request):
    staff, form = await staff_form(request, max_fields=24)
    username = str(form.get("username", ""))
    try:
        with database(request).connect(write=True) as db:
            password = create_person(db, staff, username, str(form.get("display_name", "")), str(form.get("role", "")), team_choices(form))
    except ValueError as exc:
        return people_page(request, error=str(exc))
    # Show the temporary password once. It is never stored in plain text or put in a URL.
    return people_page(request, issued={"username": username.strip().lower(), "password": password, "new": True})


@router.post("/staff/people/{user_id}")
async def edit_person(request: Request, user_id: int):
    staff, form = await staff_form(request, max_fields=24)
    try:
        with database(request).connect(write=True) as db:
            update_person(db, staff, user_id, str(form.get("display_name", "")), str(form.get("role", "")),
                          form.get("active") == "on", team_choices(form))
    except ValueError as exc:
        return people_page(request, error=str(exc))
    return RedirectResponse("/staff/people?saved=person", 303)


@router.post("/staff/people/{user_id}/password")
async def issue_password(request: Request, user_id: int):
    staff, _ = await staff_form(request)
    try:
        with database(request).connect(write=True) as db:
            password = reset_password(db, staff, user_id)
            username = db.execute("SELECT username FROM staff WHERE id = ?", (user_id,)).fetchone()[0]
    except ValueError as exc:
        return people_page(request, error=str(exc))
    return people_page(request, issued={"username": username, "password": password, "new": False})


@router.post("/staff/teams/{team}")
async def edit_membership(request: Request, team: str):
    staff, form = await staff_form(request)
    role = str(form.get("role", ""))
    try:
        user_id = form_int(form, "user_id")
        if user_id is None:
            raise ValueError("Choose a person.")
        with database(request).connect(write=True) as db:
            set_membership(db, staff, team, user_id, role or None)
    except ValueError as exc:
        return people_page(request, error=str(exc))
    return RedirectResponse(f"/staff/people?saved=team#team-{team}", 303)


@router.get("/staff/notifications")
def notifications_page(request: Request):
    staff = require_staff(request)
    with database(request).connect() as db:
        items = notification_list(db, staff["id"])
    return page(request, "notifications.html", items=items)


@router.post("/staff/notifications/read")
async def read_notifications(request: Request):
    staff, _ = await staff_form(request)
    with database(request).connect(write=True) as db:
        mark_all_read(db, staff["id"])
    return RedirectResponse("/staff/notifications", 303)
