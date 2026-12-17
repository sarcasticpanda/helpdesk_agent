"""Teams, team-scoped access, and cross-team work: sharing, assignment, transfers, approvals, people."""

import json
import re
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import teams
from app.auth import bootstrap_staff, hashed_password
from app.classification import Classification
from app.db import MIGRATIONS, Database
from app.errors import Forbidden, NotFound
from app.intake import create_ticket, validated_submission
from app.main import create_app
from app.people import create_person, reset_password, set_membership, update_person
from app.reports import summarize
from app.routing import QUEUES
from app.settings import Settings


PASSWORDS = {name: f"test-{name}-password" for name in ("admin", "agent", "security_lead", "account_agent")}
INCIDENT = "mera account hack ho gaya"


class FixedClassifier:
    """Confident predictions, so a ticket routes to its category's default queue."""

    def __init__(self, category, urgency="normal"):
        self.category, self.urgency = category, urgency

    def predict(self, subject, body):
        return Classification("en", "latin", self.category, self.urgency, 0.99, 0.99, 0.99)


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """An app with the owner, the all-teams agent, a Security lead, and an Account member."""
    for username, password in PASSWORDS.items():
        monkeypatch.setenv(f"HELPDESK_{username.upper()}_PASSWORD", password)
    path = tmp_path / "helpdesk.db"
    database = Database(path)
    database.initialize()
    bootstrap_staff(database, demo_accounts=True)
    app = create_app(Settings(database=path, samples=Path("missing.jsonl"), seed_samples=False))
    with TestClient(app) as public:
        yield SimpleNamespace(app=app, db=database, public=public)


def hidden(response, name):
    return re.search(fr'name="{name}" value="([\w-]+)"', response.text).group(1)


class Staff:
    """One signed-in person with their own cookie jar. Posts carry the CSRF field and don't follow redirects."""

    def __init__(self, app, username, password=None):
        self.client = TestClient(app)
        challenge = hidden(self.client.get("/staff/sign-in"), "challenge")
        response = self.client.post(
            "/staff/sign-in", follow_redirects=False,
            data={"challenge": challenge, "username": username, "password": password or PASSWORDS[username]},
        )
        assert response.status_code == 303, response.text
        self.csrf = hidden(self.client.get("/staff/queues"), "csrf")

    def get(self, path, **options):
        return self.client.get(path, **options)

    def post(self, path, data=None):
        return self.client.post(path, data={"csrf": self.csrf, **(data or {})}, follow_redirects=False)


def person(database, username):
    """The staff dict the app builds for a signed-in person (see ``auth.current_user``)."""
    with database.connect() as db:
        row = db.execute(
            "SELECT id, username, role, display_name, is_owner, must_change_password FROM staff WHERE username = ?", (username,),
        ).fetchone()
        member_of = dict(db.execute("SELECT team, role FROM team_members WHERE user_id = ? ORDER BY team", (row["id"],)).fetchall())
    return {**dict(row), "name": row["display_name"] or row["username"], "teams": member_of}


def link(reference):
    """A ticket row link in a queue listing. The search box echoes the query, so match the link."""
    return f'href="/staff/tickets/{reference}"'


def staff_id(desk, username):
    with desk.db.connect() as db:
        return db.execute("SELECT id FROM staff WHERE username = ?", (username,)).fetchone()[0]


def ticket(desk, reference):
    with desk.db.connect() as db:
        return db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone()


def run(desk, function, *args):
    """Call a domain function inside one write transaction, as the routes do."""
    with desk.db.connect(write=True) as db:
        return function(db, *args)


def act(desk, function, staff, reference, *args):
    """Call a teams action on a fresh read of the ticket inside one write transaction."""
    with desk.db.connect(write=True) as db:
        row = db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone()
        return function(db, staff, row, *args)


def web_incident(desk, email="customer@example.com"):
    """Submit an account-compromise report through the public form. It routes to Security as Urgent."""
    response = desk.public.post("/tickets", data={"email": email, "subject": "Account problem", "body": INCIDENT}, follow_redirects=False)
    assert response.status_code == 303
    with desk.db.connect() as db:
        return db.execute("SELECT reference FROM tickets ORDER BY id DESC LIMIT 1").fetchone()[0]


def new_ticket(desk, category, *, urgency="normal", email="customer@example.com", subject=None, source="web", external_id=None):
    submission = validated_submission(email, subject or f"A {category} question", "Please help with this.", source, external_id)
    return create_ticket(desk.db, FixedClassifier(category, urgency), submission).reference


def notifications(desk, username):
    with desk.db.connect() as db:
        return [row[0] for row in db.execute(
            "SELECT body FROM notifications JOIN staff ON staff.id = user_id WHERE username = ? ORDER BY notifications.id", (username,),
        )]


def shares(desk, reference):
    with desk.db.connect() as db:
        return dict(db.execute(
            "SELECT team, reason FROM ticket_shares JOIN tickets ON tickets.id = ticket_id WHERE reference = ?", (reference,),
        ).fetchall())


def settings_form(row, **changes):
    """The ticket settings form with the ticket's current values."""
    form = {key: row[key] or "" for key in ("queue", "status", "language", "script", "category", "urgency")}
    form.update(review_queue="", reason="")
    form.update(changes)
    return form


def approval(desk, reference, team):
    with desk.db.connect() as db:
        return db.execute(
            "SELECT approvals.* FROM approvals JOIN tickets ON tickets.id = ticket_id WHERE reference = ? AND team = ? ORDER BY approvals.id DESC",
            (reference, team),
        ).fetchone()


# 1. Team scoping --------------------------------------------------------------

def test_people_only_see_tickets_owned_by_or_shared_with_their_teams(desk):
    billing = new_ticket(desk, "billing")
    technical = new_ticket(desk, "technical")
    security = web_incident(desk)
    account = Staff(desk.app, "account_agent")
    for reference, queue in ((billing, "billing"), (technical, "technical")):
        assert account.get(f"/staff/tickets/{reference}").status_code == 404
        note = {"body": "Peeking.", "visibility": "internal", "action_id": f"peek-{queue}"}
        assert account.post(f"/staff/tickets/{reference}/reply", note).status_code == 404
        assert link(reference) not in account.get(f"/staff/queues?search={reference}").text
        assert link(reference) not in account.get(f"/staff/queues?queue={queue}").text
    listing = account.get("/staff/queues").text
    assert link(billing) not in listing and link(technical) not in listing

    lead = Staff(desk.app, "security_lead")
    assert lead.get(f"/staff/tickets/{security}").status_code == 200
    assert link(security) in lead.get("/staff/queues?queue=security").text
    assert link(security) in lead.get(f"/staff/queues?search={security}").text
    assert lead.get(f"/staff/tickets/{billing}").status_code == 404
    assert link(billing) not in lead.get("/staff/queues").text

    with desk.db.connect() as db:
        for username, expected in (("admin", "work"), ("agent", "work"), ("security_lead", None), ("account_agent", None)):
            assert teams.ticket_access(db, person(desk.db, username), ticket(desk, billing)) == expected


# 2. Share rules at intake -------------------------------------------------------

def test_security_incident_is_shared_with_account_team_for_collaboration_only(desk):
    reference = web_incident(desk)
    row = ticket(desk, reference)
    assert (row["queue"], row["category"], row["urgency"]) == ("security", "security", "urgent")
    assert set(shares(desk, reference)) == {"account"}
    with desk.db.connect() as db:
        assert teams.ticket_access(db, person(desk.db, "account_agent"), row) == "collaborate"
        assert teams.ticket_access(db, person(desk.db, "security_lead"), row) == "work"

    account = Staff(desk.app, "account_agent")
    url = f"/staff/tickets/{reference}"
    page = account.get(url)
    assert page.status_code == 200 and "shared with you" in page.text
    note = account.post(url + "/reply", {"body": "Account team will reset access.", "visibility": "internal", "action_id": "note-1"})
    assert note.status_code == 303
    blocked = {
        "/reply": {"body": "Hello from Account.", "visibility": "public", "action_id": "reply-1"},
        "/settings": settings_form(row, status="resolved"),
        "/draft": {"body": ""},
        "/private-link": {},
        "/assign": {"assignee": "me"},
        "/share": {"team": "billing", "reason": "Billing should know."},
        "/approvals": {"team": "billing", "request": "Confirm the refund."},
    }
    for action, form in blocked.items():
        assert account.post(url + action, form).status_code == 403, action

    after = ticket(desk, reference)
    assert (after["status"], after["access_hash"], after["assignee_id"]) == (row["status"], row["access_hash"], None)
    with desk.db.connect() as db:
        messages = db.execute("SELECT visibility, body FROM messages WHERE ticket_id = ? AND author = 'agent'", (row["id"],)).fetchall()
    assert [tuple(message) for message in messages] == [("internal", "Account team will reset access.")]
    assert set(shares(desk, reference)) == {"account"}

    assert link(reference) in account.get("/staff/queues?view=shared").text
    lead = Staff(desk.app, "security_lead")
    assert link(reference) not in lead.get("/staff/queues?view=shared").text


# 3. Notifications ---------------------------------------------------------------

def test_urgent_web_ticket_notifies_owning_team_and_shared_team(desk):
    reference = web_incident(desk)
    urgent = f"Urgent ticket {reference} arrived in Security."
    assert notifications(desk, "security_lead") == [urgent]
    # The agent is in Security and Account, so they get the urgent alert once and no share alert.
    assert notifications(desk, "agent") == [urgent]
    assert notifications(desk, "account_agent") == [f"{reference} in Security was shared with your team."]
    assert notifications(desk, "admin") == []


def test_normal_and_sample_tickets_create_no_notifications(desk):
    new_ticket(desk, "billing")
    sample = new_ticket(desk, "security", urgency="urgent", subject="Account hacked", source="sample", external_id="sample-1")
    assert set(shares(desk, sample)) == {"account"}
    with desk.db.connect() as db:
        assert db.execute("SELECT count(*) FROM notifications").fetchone()[0] == 0


def test_actor_is_never_notified_about_their_own_action(desk):
    reference = new_ticket(desk, "billing")
    url = f"/staff/tickets/{reference}"
    agent = Staff(desk.app, "agent")  # a member of every team, including the ones they notify

    assert agent.post(url + "/share", {"team": "security", "reason": "Possible card fraud"}).status_code == 303
    assert notifications(desk, "security_lead") == [f"Support agent shared {reference} with your team: Possible card fraud"]
    assert agent.post(url + "/assign", {"assignee": "me"}).status_code == 303
    move = settings_form(ticket(desk, reference), queue="account", review_queue="handoff", reason="Account handles refunds")
    assert agent.post(url + "/settings", move).status_code == 303
    assert notifications(desk, "account_agent") == [f"Support agent transferred {reference} to Account: Account handles refunds"]
    assert notifications(desk, "agent") == []

    agent_id, lead_id, account_id = (staff_id(desk, name) for name in ("agent", "security_lead", "account_agent"))
    with desk.db.connect(write=True) as db:
        db.execute("UPDATE staff SET active = 0 WHERE id = ?", (account_id,))
        teams.notify(db, [agent_id, lead_id, lead_id, account_id, None], ticket(desk, reference)["id"], "Direct note", actor_id=agent_id)
    assert notifications(desk, "agent") == []
    assert notifications(desk, "security_lead")[1:] == ["Direct note"]
    assert "Direct note" not in notifications(desk, "account_agent")


def test_mark_all_notifications_read(desk):
    reference = web_incident(desk)
    lead = Staff(desk.app, "security_lead")
    page = lead.get("/staff/notifications")
    assert page.status_code == 200 and f"Urgent ticket {reference} arrived in Security." in page.text
    assert lead.client.post("/staff/notifications/read", data={}, follow_redirects=False).status_code == 403
    response = lead.post("/staff/notifications/read")
    assert response.status_code == 303 and response.headers["location"] == "/staff/notifications"
    with desk.db.connect() as db:
        assert teams.unread_count(db, person(desk.db, "security_lead")) == 0
        assert teams.unread_count(db, person(desk.db, "agent")) == 1
        assert db.execute("SELECT count(*) FROM notifications WHERE read_at IS NOT NULL").fetchone()[0] == 1


# 4. Assignment --------------------------------------------------------------------

def test_members_take_and_release_while_leads_assign_any_member(desk):
    reference = web_incident(desk)
    url = f"/staff/tickets/{reference}"
    agent_id, lead_id, account_id = (staff_id(desk, name) for name in ("agent", "security_lead", "account_agent"))
    agent, lead = Staff(desk.app, "agent"), Staff(desk.app, "security_lead")

    def assignee():
        return ticket(desk, reference)["assignee_id"]

    assert agent.post(url + "/assign", {"assignee": "me"}).status_code == 303
    assert assignee() == agent_id
    assert agent.post(url + "/assign", {"assignee": ""}).status_code == 303
    assert assignee() is None

    other = agent.post(url + "/assign", {"assignee": str(lead_id)})
    assert other.status_code == 422 and "Only a team lead or an admin" in other.text
    assert assignee() is None

    assert lead.post(url + "/assign", {"assignee": "me"}).status_code == 303
    assert assignee() == lead_id
    for choice in ("me", ""):  # neither steal nor release someone else's ticket
        refused = agent.post(url + "/assign", {"assignee": choice})
        assert refused.status_code == 422 and "Already assigned to Security lead." in refused.text
        assert assignee() == lead_id

    assert lead.post(url + "/assign", {"assignee": str(agent_id)}).status_code == 303
    assert assignee() == agent_id
    assert f"Security lead assigned {reference} to you." in notifications(desk, "agent")

    outsider = lead.post(url + "/assign", {"assignee": str(account_id)})
    assert outsider.status_code == 422 and "Choose an active member of the Security team" in outsider.text
    assert assignee() == agent_id
    assert not any("assigned" in body for body in notifications(desk, "security_lead"))

    # An admin outside every team can assign too, but still only to a team member.
    act(desk, teams.assign, person(desk.db, "admin"), reference, lead_id)
    assert assignee() == lead_id
    with pytest.raises(ValueError, match="active member"):
        act(desk, teams.assign, person(desk.db, "admin"), reference, account_id)


# 5. Transfers -------------------------------------------------------------------

def test_transfer_notifies_receiver_keeps_previous_team_read_access_and_clears_outside_assignee(desk):
    reference = web_incident(desk)
    url = f"/staff/tickets/{reference}"
    lead = Staff(desk.app, "security_lead")
    assert lead.post(url + "/assign", {"assignee": "me"}).status_code == 303
    missing_reason = lead.post(url + "/settings", settings_form(ticket(desk, reference), queue="account", review_queue="handoff"))
    assert missing_reason.status_code == 422 and ticket(desk, reference)["queue"] == "security"

    move = settings_form(ticket(desk, reference), queue="account", review_queue="handoff", reason="Identity reset needed")
    moved = lead.post(url + "/settings", move)
    # The Security lead keeps read access through the previous-owner share, so they return to the ticket.
    assert moved.status_code == 303 and moved.headers["location"] == url + "?done=saved"

    row = ticket(desk, reference)
    assert (row["queue"], row["assignee_id"]) == ("account", None)
    assert set(shares(desk, reference)) == {"security"}  # Account now owns it, so its share-rule row is gone
    body = f"Security lead transferred {reference} to Account: Identity reset needed"
    assert body in notifications(desk, "account_agent") and body in notifications(desk, "agent")
    assert body not in notifications(desk, "security_lead")
    with desk.db.connect() as db:
        assert teams.ticket_access(db, person(desk.db, "security_lead"), row) == "collaborate"
        events = [r[0] for r in db.execute("SELECT event FROM audit_events WHERE ticket_id = ?", (row["id"],))]
    assert "Queue changed" in events and "Unassigned" in events
    page = lead.get(url)
    assert page.status_code == 200 and "shared with you" in page.text
    assert lead.post(url + "/assign", {"assignee": "me"}).status_code == 403

    account = Staff(desk.app, "account_agent")
    assert account.post(url + "/reply", {"body": "We restored your access.", "action_id": "reply-1"}).status_code == 303


def test_mover_left_without_access_is_sent_back_to_queues(desk, monkeypatch):
    monkeypatch.setattr("app.people._temporary_password", lambda: "triage-temporary")
    run(desk, create_person, person(desk.db, "admin"), "triager", "Triage desk", "agent", {"triage": "member"})
    with desk.db.connect(write=True) as db:
        db.execute("UPDATE staff SET must_change_password = 0 WHERE username = 'triager'")
    desk.public.post("/tickets", data={"email": "c@example.com", "subject": "Question", "body": "Where is my order?"})
    with desk.db.connect() as db:
        reference = db.execute("SELECT reference FROM tickets ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert ticket(desk, reference)["queue"] == "triage"

    triager = Staff(desk.app, "triager", "triage-temporary")
    move = settings_form(ticket(desk, reference), queue="billing", category="billing", reason="Order payment question")
    response = triager.post(f"/staff/tickets/{reference}/settings", move)
    assert response.status_code == 303 and response.headers["location"] == f"/staff/queues?moved={reference}"
    assert f"{reference} moved to a team you" in triager.get(response.headers["location"]).text
    # A crafted link shows no notice, whether the reference is made up or another team's ticket.
    for crafted in ("HD-0123456789", new_ticket(desk, "billing")):
        assert "moved to a team you" not in triager.get(f"/staff/queues?moved={crafted}").text
    assert shares(desk, reference) == {}  # Triage keeps no read access
    assert triager.get(f"/staff/tickets/{reference}").status_code == 404
    assert f"Triage desk transferred {reference} to Billing: Order payment question" in notifications(desk, "agent")


# 6. Approvals ---------------------------------------------------------------------

def test_approval_deciders_and_resolution_gate(desk):
    reference = web_incident(desk)  # owned by Security, shared with Account
    url = f"/staff/tickets/{reference}"
    requester = person(desk.db, "security_lead")
    for team in ("triage", "security"):
        with pytest.raises(ValueError, match="Ask a team other than Triage"):
            act(desk, teams.request_approval, requester, reference, team, "Confirm identity")
    act(desk, teams.request_approval, requester, reference, "account", "Confirm the identity was re-verified")
    asked = f"Security lead asked your team to approve {reference}: Confirm the identity was re-verified"
    assert asked in notifications(desk, "account_agent")
    assert asked not in notifications(desk, "agent")  # the agent is also in Security, the owning team
    with pytest.raises(ValueError, match="already pending"):
        act(desk, teams.request_approval, requester, reference, "account", "Again")
    approval_id = approval(desk, reference, "account")["id"]

    with pytest.raises(ValueError, match="other than the requester"):
        act(desk, teams.decide_approval, requester, reference, approval_id, "approved", "")
    with pytest.raises(ValueError, match="outside the Security team"):
        act(desk, teams.decide_approval, person(desk.db, "agent"), reference, approval_id, "approved", "")
    assert approval(desk, reference, "account")["status"] == "pending"

    lead = Staff(desk.app, "security_lead")
    blocked = lead.post(url + "/settings", settings_form(ticket(desk, reference), status="resolved"))
    assert blocked.status_code == 422 and "Wait for the Account team to decide before resolving." in blocked.text
    assert ticket(desk, reference)["status"] == "open"

    account = Staff(desk.app, "account_agent")
    assert link(reference) in account.get("/staff/queues?view=approvals").text
    decide = f"{url}/approvals/{approval_id}"
    no_note = account.post(decide, {"decision": "declined", "note": "   "})
    assert no_note.status_code == 422 and "Enter a reason for declining" in no_note.text
    assert approval(desk, reference, "account")["status"] == "pending"
    assert account.post(decide, {"decision": "declined", "note": "Identity not re-verified yet"}).status_code == 303
    decided = approval(desk, reference, "account")
    assert (decided["status"], decided["decided_by"], decided["decision_note"]) == (
        "declined", staff_id(desk, "account_agent"), "Identity not re-verified yet")
    assert f"Account team declined the request on {reference}." in notifications(desk, "security_lead")
    assert link(reference) not in account.get("/staff/queues?view=approvals").text

    again = account.post(decide, {"decision": "approved", "note": ""})
    assert again.status_code == 422 and "already decided" in again.text
    assert approval(desk, reference, "account")["status"] == "declined"

    # A declined request doesn't block resolving. Only pending requests do.
    resolved = lead.post(url + "/settings", settings_form(ticket(desk, reference), status="resolved"))
    assert resolved.status_code == 303 and ticket(desk, reference)["status"] == "resolved"


def test_approval_request_grants_access_and_can_be_withdrawn_or_decided_by_admin(desk):
    reference = new_ticket(desk, "billing")
    agent, lead, admin = (person(desk.db, name) for name in ("agent", "security_lead", "admin"))
    with desk.db.connect() as db:
        assert teams.ticket_access(db, lead, ticket(desk, reference)) is None
    act(desk, teams.request_approval, agent, reference, "security", "Check this payment for fraud")
    with desk.db.connect() as db:
        assert teams.ticket_access(db, lead, ticket(desk, reference)) == "collaborate"
        assert teams.pending_approval_teams(db, ticket(desk, reference)["id"]) == ["security"]
    first = approval(desk, reference, "security")["id"]

    with pytest.raises(ValueError, match="Only the requester or an admin"):
        act(desk, teams.withdraw_approval, lead, reference, first)
    act(desk, teams.withdraw_approval, agent, reference, first)
    assert approval(desk, reference, "security")["status"] == "withdrawn"
    with pytest.raises(ValueError, match="already decided"):
        act(desk, teams.decide_approval, lead, reference, first, "approved", "")
    with pytest.raises(NotFound):
        act(desk, teams.decide_approval, lead, reference, first + 100, "approved", "")

    act(desk, teams.request_approval, agent, reference, "security", "Second look at the payment")
    second = approval(desk, reference, "security")
    assert second["id"] != first
    act(desk, teams.decide_approval, admin, reference, second["id"], "approved", "")
    decided = approval(desk, reference, "security")
    assert (decided["status"], decided["decided_by"]) == ("approved", admin["id"])
    with desk.db.connect() as db:
        assert teams.pending_approval_teams(db, ticket(desk, reference)["id"]) == []


def test_transfer_to_the_asked_team_withdraws_its_pending_approval(desk):
    reference = new_ticket(desk, "billing")
    act(desk, teams.request_approval, person(desk.db, "agent"), reference, "security", "Check this payment for fraud")
    agent = Staff(desk.app, "agent")
    moved = agent.post(f"/staff/tickets/{reference}/settings", settings_form(ticket(desk, reference), queue="security", reason="Security owns fraud cases"))
    assert moved.status_code == 303
    assert approval(desk, reference, "security")["status"] == "withdrawn"
    resolved = agent.post(f"/staff/tickets/{reference}/settings", settings_form(ticket(desk, reference), status="resolved"))
    assert resolved.status_code == 303 and ticket(desk, reference)["status"] == "resolved"


def test_transfer_and_resolve_in_one_save_withdraws_the_receiving_teams_request(desk):
    reference = new_ticket(desk, "billing")
    act(desk, teams.request_approval, person(desk.db, "agent"), reference, "security", "Check this payment for fraud")
    move = settings_form(ticket(desk, reference), queue="security", status="resolved", reason="Security closed the fraud case")
    assert Staff(desk.app, "agent").post(f"/staff/tickets/{reference}/settings", move).status_code == 303
    assert (ticket(desk, reference)["status"], approval(desk, reference, "security")["status"]) == ("resolved", "withdrawn")


def test_requester_who_left_the_owning_team_can_still_withdraw_their_request(desk):
    reference = web_incident(desk)  # owned by Security, shared with Account
    url = f"/staff/tickets/{reference}"
    act(desk, teams.request_approval, person(desk.db, "security_lead"), reference, "account", "Confirm identity")
    approval_id = approval(desk, reference, "account")["id"]
    run(desk, set_membership, person(desk.db, "admin"), "security", staff_id(desk, "security_lead"), None)
    lead = Staff(desk.app, "security_lead")
    assert lead.get(url).status_code == 404

    withdrawn = lead.post(f"{url}/approvals/{approval_id}", {"decision": "withdraw"})
    assert withdrawn.status_code == 303 and withdrawn.headers["location"] == "/staff/queues"
    assert approval(desk, reference, "account")["status"] == "withdrawn"

    # Someone who isn't the requester still gets not found for a ticket they can't open.
    billing = new_ticket(desk, "billing")
    act(desk, teams.request_approval, person(desk.db, "agent"), billing, "account", "Confirm the account owner")
    other = approval(desk, billing, "account")["id"]
    assert lead.post(f"/staff/tickets/{billing}/approvals/{other}", {"decision": "withdraw"}).status_code == 404
    assert approval(desk, billing, "account")["status"] == "pending"


def test_requester_is_warned_when_a_change_leaves_nobody_to_decide(desk):
    stranded = "Nobody in the Account team can decide your request on {} now."
    admin, account_id = person(desk.db, "admin"), staff_id(desk, "account_agent")

    # Joining the owning team: the only Account reviewer joins Billing, so can't decide a Billing ticket's request.
    billing = new_ticket(desk, "billing")
    act(desk, teams.request_approval, person(desk.db, "agent"), billing, "account", "Confirm the account owner")
    run(desk, set_membership, admin, "billing", account_id, "member")
    assert any(stranded.format(billing) in body for body in notifications(desk, "agent"))

    # A transfer: the reviewer is also in Security, so moving the ticket there leaves Account with nobody to decide.
    technical = new_ticket(desk, "technical")
    act(desk, teams.request_approval, person(desk.db, "agent"), technical, "account", "Confirm the account owner")
    run(desk, set_membership, admin, "security", account_id, "member")
    assert not any(stranded.format(technical) in body for body in notifications(desk, "agent"))
    move = settings_form(ticket(desk, technical), queue="security", reason="Looks like account takeover")
    assert Staff(desk.app, "admin").post(f"/staff/tickets/{technical}/settings", move).status_code == 303
    assert approval(desk, technical, "account")["status"] == "pending"  # never approved by default
    warned = notifications(desk, "agent")
    assert any(stranded.format(technical) in body for body in warned)
    assert sum(stranded.format(billing) in body for body in warned) == 1  # other tickets aren't re-announced


def test_only_a_no_answer_on_a_transfer_records_a_route_review(desk):
    reference = new_ticket(desk, "technical")
    url = f"/staff/tickets/{reference}"
    agent = Staff(desk.app, "agent")
    page = agent.get(url).text
    assert '<select name="review_queue" required>' in page  # neutral default: the agent has to answer
    assert 'value="receiving" selected' not in page and 'value="handoff" selected' not in page

    def reviews():
        with desk.db.connect() as db:
            result = summarize(db, None, None)
        return result["reviewed"], result["correct"]

    for queue, answer in (("billing", ""), ("account", "handoff")):  # no answer, then a handoff
        move = settings_form(ticket(desk, reference), queue=queue, review_queue=answer, reason="Needs another team")
        assert agent.post(url + "/settings", move).status_code == 303
    assert reviews() == (0, 0)
    correction = settings_form(ticket(desk, reference), queue="general", review_queue="receiving", reason="General owns this")
    assert agent.post(url + "/settings", correction).status_code == 303
    assert reviews() == (1, 0)


def test_resubmitting_the_same_values_from_an_old_tab_is_not_an_error(desk):
    reference = new_ticket(desk, "billing")
    url = f"/staff/tickets/{reference}"
    agent = Staff(desk.app, "agent")
    form = settings_form(ticket(desk, reference), status="waiting", version=hidden(agent.get(url), "version"))
    assert agent.post(url + "/settings", form).status_code == 303
    assert agent.post(url + "/settings", form).status_code == 303  # a double click
    stale = agent.post(url + "/settings", {**form, "status": "in_progress"})
    assert stale.status_code == 422 and "Someone changed this ticket" in stale.text
    assert ticket(desk, reference)["status"] == "waiting"


# 7. People and teams -------------------------------------------------------------

def test_only_admins_manage_people_and_only_the_owner_manages_admins(desk):
    owner, agent = person(desk.db, "admin"), person(desk.db, "agent")
    with pytest.raises(Forbidden):
        run(desk, create_person, agent, "newbie", "New person", "agent", {})
    agent_browser = Staff(desk.app, "agent")
    form = {"username": "newbie", "display_name": "New person", "role": "agent", "team_billing": "member"}
    assert agent_browser.post("/staff/people", form).status_code == 403
    assert agent_browser.post(f"/staff/people/{agent['id']}/password").status_code == 403

    run(desk, create_person, owner, "second_admin", "Second admin", "admin", {})
    second = person(desk.db, "second_admin")
    with pytest.raises(Forbidden, match="Only the owner"):
        run(desk, create_person, second, "third_admin", "Third admin", "admin", {})
    with pytest.raises(Forbidden):
        run(desk, update_person, second, owner["id"], "Renamed", "admin", True, {})
    with pytest.raises(Forbidden):
        run(desk, reset_password, second, owner["id"])
    with pytest.raises(Forbidden):  # promoting an agent is an admin change
        run(desk, update_person, second, agent["id"], "Support agent", "admin", True, agent["teams"])
    with pytest.raises(Forbidden):  # demoting an admin is too
        run(desk, update_person, second, second["id"], "Second admin", "agent", True, {})

    run(desk, create_person, second, "helper", "Helper", "agent", {"billing": "member"})
    run(desk, reset_password, second, agent["id"])
    with desk.db.connect() as db:
        roles = dict(db.execute("SELECT username, role FROM staff").fetchall())
    assert (roles["helper"], roles["agent"], roles["admin"], roles["second_admin"]) == ("agent", "agent", "admin", "admin")
    assert "third_admin" not in roles and "newbie" not in roles


def test_owner_stays_an_active_admin_and_nobody_deactivates_themselves(desk):
    owner = person(desk.db, "admin")
    with pytest.raises(ValueError, match="owner always stays"):
        run(desk, update_person, owner, owner["id"], "Administrator", "agent", True, {})
    with pytest.raises(ValueError, match="owner always stays"):
        run(desk, update_person, owner, owner["id"], "Administrator", "admin", False, {})
    run(desk, create_person, owner, "second_admin", "Second admin", "admin", {})
    second = person(desk.db, "second_admin")
    with pytest.raises((ValueError, Forbidden)):
        run(desk, update_person, second, second["id"], "Second admin", "admin", False, {})
    with pytest.raises(ValueError, match="Change your own password from Account"):
        run(desk, reset_password, owner, owner["id"])

    browser = Staff(desk.app, "admin")
    refused = browser.post(f"/staff/people/{owner['id']}", {"display_name": "Administrator", "role": "admin"})
    assert refused.status_code == 422 and "The owner always stays an active admin." in refused.text
    with desk.db.connect() as db:
        rows = db.execute("SELECT role, active, is_owner FROM staff WHERE username IN ('admin', 'second_admin') ORDER BY id").fetchall()
    assert [tuple(row) for row in rows] == [("admin", 1, 1), ("admin", 1, 0)]


def test_deactivation_ends_sessions_and_unassigns_open_tickets(desk):
    reference = web_incident(desk)
    url = f"/staff/tickets/{reference}"
    lead_id = staff_id(desk, "security_lead")
    lead = Staff(desk.app, "security_lead")
    assert lead.post(url + "/assign", {"assignee": "me"}).status_code == 303
    assert ticket(desk, reference)["assignee_id"] == lead_id

    owner = Staff(desk.app, "admin")
    response = owner.post(f"/staff/people/{lead_id}", {"display_name": "Security lead", "role": "agent", "team_security": "lead"})
    # They were Security's only lead, so the saved notice warns about it.
    assert response.status_code == 303 and response.headers["location"] == "/staff/people?saved=person&unled=security"

    signed_out = lead.get("/staff/queues", follow_redirects=False)
    assert signed_out.status_code == 303 and signed_out.headers["location"] == "/staff/sign-in"
    assert ticket(desk, reference)["assignee_id"] is None
    with desk.db.connect() as db:
        assert db.execute("SELECT active FROM staff WHERE id = ?", (lead_id,)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM sessions WHERE user_id = ?", (lead_id,)).fetchone()[0] == 0
        detail = db.execute("SELECT detail FROM audit_events WHERE event = 'Unassigned' AND ticket_id = ?", (ticket(desk, reference)["id"],)).fetchone()
    assert detail[0] == "Security lead was deactivated."

    retry = TestClient(desk.app)
    challenge = hidden(retry.get("/staff/sign-in"), "challenge")
    denied = retry.post("/staff/sign-in", data={"challenge": challenge, "username": "security_lead", "password": PASSWORDS["security_lead"]})
    assert denied.status_code == 422
    # Inactive people are not alerted about new urgent tickets.
    second = web_incident(desk, "another@example.com")
    assert f"Urgent ticket {second} arrived in Security." not in notifications(desk, "security_lead")


def test_temporary_passwords_force_the_account_page_until_changed(desk, monkeypatch):
    issued = iter(["temporary-pass-0001", "temporary-pass-0002"])
    monkeypatch.setattr("app.people._temporary_password", lambda: next(issued))
    agent_id = staff_id(desk, "agent")
    agent = Staff(desk.app, "agent")
    owner = Staff(desk.app, "admin")

    created = owner.post("/staff/people", {"username": "New.Person", "display_name": "New person", "role": "agent", "team_billing": "member"})
    assert created.status_code == 200 and "temporary-pass-0001" in created.text
    newcomer = person(desk.db, "new.person")
    assert (newcomer["must_change_password"], newcomer["teams"]) == (1, {"billing": "member"})

    browser = Staff(desk.app, "new.person", "temporary-pass-0001")
    for path in ("/staff/queues", "/staff/people", "/staff/notifications", "/staff/import", "/staff/tickets/HD-0000000000"):
        response = browser.get(path, follow_redirects=False)
        assert response.status_code == 303 and response.headers["location"] == "/staff/account", path
    assert browser.post("/staff/notifications/read").headers["location"] == "/staff/account"
    account_page = browser.get("/staff/account")
    assert account_page.status_code == 200 and "temporary password" in account_page.text

    for wrong in ({"current": "not-my-password", "new": "a-brand-new-password", "confirm": "a-brand-new-password"},
                  {"current": "temporary-pass-0001", "new": "short", "confirm": "short"},
                  {"current": "temporary-pass-0001", "new": "a-brand-new-password", "confirm": "something-else-entirely"}):
        assert browser.post("/staff/account", wrong).status_code == 422
        assert browser.get("/staff/queues", follow_redirects=False).headers["location"] == "/staff/account"
    changed = browser.post("/staff/account", {"current": "temporary-pass-0001", "new": "a-brand-new-password", "confirm": "a-brand-new-password"})
    assert changed.status_code == 303 and changed.headers["location"] == "/staff/account?saved=1"
    assert browser.get("/staff/queues", follow_redirects=False).status_code == 200
    assert person(desk.db, "new.person")["must_change_password"] == 0

    # A reset ends the person's sessions and issues another temporary password.
    reset = owner.post(f"/staff/people/{agent_id}/password")
    assert reset.status_code == 200 and "temporary-pass-0002" in reset.text
    assert person(desk.db, "agent")["must_change_password"] == 1
    assert agent.get("/staff/queues", follow_redirects=False).headers["location"] == "/staff/sign-in"
    agent = Staff(desk.app, "agent", "temporary-pass-0002")
    assert agent.get("/staff/queues", follow_redirects=False).headers["location"] == "/staff/account"
    signed_out = agent.post("/staff/sign-out")
    assert signed_out.status_code == 303 and signed_out.headers["location"] == "/staff/sign-in"


def test_leads_change_plain_members_of_their_own_team_only(desk):
    agent_id, lead_id, account_id = (staff_id(desk, name) for name in ("agent", "security_lead", "account_agent"))
    lead = Staff(desk.app, "security_lead")

    added = lead.post("/staff/teams/security", {"user_id": str(account_id), "role": "member"})
    assert added.status_code == 303 and added.headers["location"].startswith("/staff/people?saved=team")
    assert person(desk.db, "account_agent")["teams"] == {"account": "member", "security": "member"}

    refused = (
        ("security", account_id, "lead"),  # appointing a lead
        ("account", account_id, ""),  # another team
        ("billing", lead_id, "member"),  # adding themselves to another team
        ("security", lead_id, "member"),  # stepping down as lead
        ("security", lead_id, ""),  # leaving the team they lead
    )
    for team, user_id, role in refused:
        assert lead.post(f"/staff/teams/{team}", {"user_id": str(user_id), "role": role}).status_code == 403, (team, role)
    assert person(desk.db, "account_agent")["teams"] == {"account": "member", "security": "member"}
    assert person(desk.db, "security_lead")["teams"] == {"security": "lead"}
    roster = lead.get("/staff/people").text
    assert 'aria-label="Remove Account agent from Security"' in roster and 'aria-label="Remove Security lead from Security"' not in roster

    # Removing a member also removes their assignment in that team.
    reference = web_incident(desk)
    act(desk, teams.assign, person(desk.db, "security_lead"), reference, account_id)
    assert lead.post("/staff/teams/security", {"user_id": str(account_id), "role": ""}).status_code == 303
    assert person(desk.db, "account_agent")["teams"] == {"account": "member"}
    assert ticket(desk, reference)["assignee_id"] is None

    run(desk, set_membership, person(desk.db, "admin"), "security", agent_id, "lead")
    for role in ("", "member"):  # leads can't remove or demote another lead
        assert lead.post("/staff/teams/security", {"user_id": str(agent_id), "role": role}).status_code == 403
    assert person(desk.db, "agent")["teams"]["security"] == "lead"
    with pytest.raises(Forbidden):
        run(desk, set_membership, person(desk.db, "account_agent"), "account", agent_id, None)


def test_removing_a_teams_last_lead_is_allowed_with_a_warning(desk):
    lead_id = staff_id(desk, "security_lead")
    owner = Staff(desk.app, "admin")
    removed = owner.post("/staff/teams/security", {"user_id": str(lead_id), "role": ""})
    assert removed.status_code == 303 and person(desk.db, "security_lead")["teams"] == {}
    notice = owner.get(removed.headers["location"]).text
    assert "Team membership updated. The Security team has no lead now." in notice

    # The warning is checked against the rosters, so a crafted link can't claim a led team has no lead.
    run(desk, set_membership, person(desk.db, "admin"), "security", lead_id, "lead")
    assert "has no lead now" not in owner.get("/staff/people?saved=team&unled=security").text
    # Deactivating the only lead warns too.
    assert run(desk, update_person, person(desk.db, "admin"), lead_id, "Security lead", "agent", False, {}) == ["security"]


# 8. Customer history -------------------------------------------------------------

def test_customer_history_lists_only_openable_tickets_and_counts_the_rest(desk):
    email = "repeat@example.com"
    current = new_ticket(desk, "account", email=email, subject="Change my login email")
    security = new_ticket(desk, "security", urgency="urgent", email="Repeat@Example.com", subject="Someone took over my account")
    billing = new_ticket(desk, "billing", email=email, subject="Refund for order 7731")
    technical = new_ticket(desk, "technical", email=email, subject="App crashes on launch")
    unrelated = new_ticket(desk, "account", email="someone-else@example.com", subject="Unrelated customer")

    with desk.db.connect() as db:
        rows, hidden_count = teams.customer_history(db, person(desk.db, "account_agent"), ticket(desk, current))
        assert [row["reference"] for row in rows] == [security] and hidden_count == 2
        rows, hidden_count = teams.customer_history(db, person(desk.db, "admin"), ticket(desk, current))
        assert {row["reference"] for row in rows} == {security, billing, technical} and hidden_count == 0

    page = Staff(desk.app, "account_agent").get(f"/staff/tickets/{current}").text
    assert security in page and "Someone took over my account" in page
    for secret in (billing, technical, unrelated, "Refund for order 7731", "App crashes on launch"):
        assert secret not in page
    assert "2 more tickets from this address" in page


# 9. Import ----------------------------------------------------------------------

def test_import_hides_reference_and_link_for_rows_outside_my_teams(desk):
    account = Staff(desk.app, "account_agent")
    payload = {"messages": [{"message_id": "mail-1", "from": "c@example.com", "subject": "Hacked", "body": "My account was hacked."}]}
    response = account.post("/staff/import", {"payload": json.dumps(payload)})
    assert response.status_code == 200
    with desk.db.connect() as db:
        reference, queue = db.execute("SELECT reference, queue FROM tickets WHERE external_id = 'mail-1'").fetchone()
    assert queue == "security"
    for leak in (reference, "/customer/", "Private customer link", "/staff/tickets/None", "Already imported"):
        assert leak not in response.text, leak

    agent = Staff(desk.app, "agent")
    payload["messages"][0].update(message_id="mail-2", subject="Hacked again")
    shown = agent.post("/staff/import", {"payload": json.dumps(payload)})
    with desk.db.connect() as db:
        visible = db.execute("SELECT reference FROM tickets WHERE external_id = 'mail-2'").fetchone()[0]
    assert visible in shown.text and "Private customer link" in shown.text


def test_import_does_not_confirm_the_content_of_another_teams_ticket(desk):
    row = {"message_id": "vendor-7781", "from": "c@example.com", "subject": "Hacked", "body": "My account was hacked."}
    Staff(desk.app, "admin").post("/staff/import", {"payload": json.dumps({"messages": [row]})})
    account = Staff(desk.app, "account_agent")  # not in Security, which owns the ticket
    for body in (row["body"], "Different content under the same id."):
        page = account.post("/staff/import", {"payload": json.dumps({"messages": [{**row, "body": body}]})}).text
        assert "Already imported." in page and "different content" not in page


# 10. Migration upgrade -----------------------------------------------------------

def test_version_one_database_upgrades_once_and_keeps_existing_access(tmp_path):
    path = tmp_path / "legacy.db"
    legacy = sqlite3.connect(path)
    legacy.executescript((MIGRATIONS / "001_initial.sql").read_text(encoding="utf-8"))
    legacy.execute("PRAGMA user_version = 1")
    legacy.execute("INSERT INTO staff(username, password_hash, role) VALUES ('admin', ?, 'admin')", (hashed_password("legacy-admin-pass"),))
    legacy.execute("INSERT INTO staff(username, password_hash, role) VALUES ('agent', ?, 'agent')", (hashed_password("legacy-agent-pass"),))
    prediction = json.dumps({"language": "en", "script": "latin", "category": "billing", "urgency": "normal",
                             "language_confidence": 0.9, "category_confidence": 0.9, "urgency_confidence": 0.9})
    legacy.execute(
        "INSERT INTO tickets(reference, access_hash, source, email, subject, language, script, category, urgency, prediction, "
        "initial_queue, queue, routing_reason, routing_revision, created_at, due_at) "
        "VALUES ('HD-0123456789', 'legacy-hash', 'web', 'old@example.com', 'Old billing ticket', 'en', 'latin', 'billing', 'normal', ?, "
        "'billing', 'billing', 'Default category queue', 1, '2026-01-01T00:00:00+00:00', '2026-01-02T00:00:00+00:00')",
        (prediction,),
    )
    legacy.commit()
    legacy.close()

    latest = max(int(script.name[:3]) for script in MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
    database = Database(path)

    def snapshot():
        with database.connect() as db:
            return (
                db.execute("PRAGMA user_version").fetchone()[0],
                [tuple(row) for row in db.execute("SELECT username, role, is_owner, active, must_change_password FROM staff ORDER BY id")],
                sorted(tuple(row) for row in db.execute("SELECT username, team, team_members.role FROM team_members JOIN staff ON staff.id = user_id")),
                [tuple(row) for row in db.execute("SELECT language, category, urgency, team, enabled FROM share_rules")],
                [tuple(row) for row in db.execute("SELECT reference, queue, assignee_id FROM tickets")],
            )

    database.initialize()
    upgraded = snapshot()
    version, staff, memberships, rules, tickets = upgraded
    assert version == latest >= 2
    assert staff == [("admin", "admin", 1, 1, 0), ("agent", "agent", 0, 1, 0)]
    assert memberships == sorted(("agent", team, "member") for team in QUEUES)
    assert rules == [(None, "security", None, "account", 1)]
    assert tickets == [("HD-0123456789", "billing", None)]

    database.initialize()
    assert snapshot() == upgraded

    # The app starts on the upgraded database without re-bootstrapping, and the agent still works the old queue.
    app = create_app(Settings(database=path, samples=Path("missing.jsonl"), seed_samples=False))
    with TestClient(app):
        agent = Staff(app, "agent", "legacy-agent-pass")
        assert agent.get("/staff/tickets/HD-0123456789").status_code == 200
    assert snapshot()[1] == staff
