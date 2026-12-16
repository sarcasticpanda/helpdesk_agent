"""Regression tests for defects found by the multi-agent QA sweep."""

import json
import logging
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import teams
from app.auth import bootstrap_staff, staff_record
from app.classification import Classification
from app.db import Database
from app.intake import create_ticket, validated_submission
from app.main import create_app
from app.settings import Settings


PASSWORDS = {name: f"test-{name}-password" for name in ("admin", "agent", "security_lead", "account_agent")}


class FixedClassifier:
    def __init__(self, category):
        self.category = category

    def predict(self, subject, body):
        return Classification("en", "latin", self.category, "normal", 0.99, 0.99, 0.99)


@pytest.fixture
def desk(tmp_path, monkeypatch):
    for username, password in PASSWORDS.items():
        monkeypatch.setenv(f"HELPDESK_{username.upper()}_PASSWORD", password)
    database = Database(tmp_path / "helpdesk.db")
    database.initialize()
    bootstrap_staff(database, demo_accounts=True)
    app = create_app(Settings(database=tmp_path / "helpdesk.db", samples=Path("missing.jsonl"), seed_samples=False))
    with TestClient(app) as public:
        yield app, database, public


def signed_in(app, username):
    client = TestClient(app)
    challenge = re.search(r'name="challenge" value="([\w-]+)"', client.get("/staff/sign-in").text).group(1)
    response = client.post("/staff/sign-in", data={"challenge": challenge, "username": username, "password": PASSWORDS[username]})
    return client, re.search(r'name="csrf" value="([\w-]+)"', response.text).group(1)


def new_ticket(database, category, email="c@example.com"):
    return create_ticket(database, FixedClassifier(category), validated_submission(email, f"A {category} issue", "Please help")).reference


def staff(database, username):
    with database.connect() as db:
        return staff_record(db, db.execute("SELECT id FROM staff WHERE username = ?", (username,)).fetchone()[0])


def act(database, function, *args):
    with database.connect(write=True) as db:
        return function(db, *args)


def ticket_row(database, reference):
    with database.connect() as db:
        return db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone()


def test_withdrawn_approval_request_removes_the_asked_teams_access(desk):
    app, database, _ = desk
    reference = new_ticket(database, "billing")
    agent = staff(database, "agent")
    act(database, teams.request_approval, agent, ticket_row(database, reference), "security", "Check this refund")
    lead, _ = signed_in(app, "security_lead")
    assert lead.get(f"/staff/tickets/{reference}").status_code == 200
    with database.connect() as db:
        approval_id = db.execute("SELECT id FROM approvals").fetchone()[0]
    act(database, teams.withdraw_approval, agent, ticket_row(database, reference), approval_id)
    assert lead.get(f"/staff/tickets/{reference}").status_code == 404
    assert f"/staff/tickets/{reference}" not in lead.get("/staff/queues?view=shared").text


def test_approval_cannot_be_requested_on_a_resolved_ticket(desk):
    app, database, _ = desk
    reference = new_ticket(database, "billing")
    with database.connect(write=True) as db:
        db.execute("UPDATE tickets SET status = 'resolved' WHERE reference = ?", (reference,))
    agent, csrf = signed_in(app, "agent")
    response = agent.post(f"/staff/tickets/{reference}/approvals", data={"csrf": csrf, "team": "security", "request": "Late check"})
    assert response.status_code == 422 and "Reopen the ticket" in response.text


@pytest.mark.parametrize("path", ["/staff/people/99999999999999999999999", "/staff/people/abc", "/staff/tickets/HD-0/approvals/abc"])
def test_malformed_or_huge_ids_get_an_html_not_found_page(desk, path):
    app, _, _ = desk
    admin, csrf = signed_in(app, "admin")
    response = admin.post(path, data={"csrf": csrf, "display_name": "X", "role": "agent", "decision": "approved"})
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/html")


def test_oversized_request_gets_an_html_error_page(desk):
    _, _, public = desk
    response = public.post("/tickets", content=b"x", headers={"content-length": str(3_000_000), "content-type": "application/x-www-form-urlencoded"})
    assert response.status_code == 413 and response.headers["content-type"].startswith("text/html")


def test_notifications_about_tickets_you_can_no_longer_open_are_hidden(desk):
    app, database, _ = desk
    reference = new_ticket(database, "billing")
    act(database, teams.request_approval, staff(database, "agent"), ticket_row(database, reference), "security", "Secret refund rule")
    lead_record = staff(database, "security_lead")
    with database.connect() as db:
        assert teams.unread_count(db, lead_record) == 1
    admin, csrf = signed_in(app, "admin")
    admin.post("/staff/teams/security", data={"csrf": csrf, "user_id": str(lead_record["id"]), "role": ""})
    lead, _ = signed_in(app, "security_lead")
    page = lead.get("/staff/notifications").text
    assert "Secret refund rule" not in page and reference not in page


def test_repeat_import_outside_your_teams_hides_the_queue(desk):
    app, _, _ = desk
    row = {"message_id": "m-1", "from": "c@example.com", "subject": "Refund", "body": "Please refund my invoice payment"}
    admin, csrf = signed_in(app, "admin")
    admin.post("/staff/import", data={"csrf": csrf, "payload": json.dumps({"messages": [row]})})
    member, member_csrf = signed_in(app, "account_agent")
    page = member.post("/staff/import", data={"csrf": member_csrf, "payload": json.dumps({"messages": [row]})}).text
    assert "Already imported" in page and "HD-" not in page


def test_invalid_assignee_is_an_error_not_an_unassign(desk):
    app, database, _ = desk
    reference = new_ticket(database, "security")
    lead, csrf = signed_in(app, "security_lead")
    lead.post(f"/staff/tickets/{reference}/assign", data={"csrf": csrf, "assignee": "me"})
    assert ticket_row(database, reference)["assignee_id"] is not None
    response = lead.post(f"/staff/tickets/{reference}/assign", data={"csrf": csrf, "assignee": "not-a-number"})
    assert response.status_code == 422 and "valid assignee" in response.text
    assert ticket_row(database, reference)["assignee_id"] is not None


def test_control_characters_are_removed_from_names_and_notes(desk):
    app, database, _ = desk
    admin, csrf = signed_in(app, "admin")
    form = {"csrf": csrf, "username": "riya", "display_name": "Ri\x00ya", "role": "agent", "team_billing": "member"}
    assert admin.post("/staff/people", data=form).status_code == 200
    with database.connect() as db:
        assert db.execute("SELECT display_name FROM staff WHERE username = 'riya'").fetchone()[0] == "Riya"


def test_bogus_team_role_is_rejected_not_ignored(desk):
    app, database, _ = desk
    admin, csrf = signed_in(app, "admin")
    form = {"csrf": csrf, "username": "dev", "display_name": "Dev", "role": "agent", "team_billing": "overlord"}
    response = admin.post("/staff/people", data=form)
    assert response.status_code == 422 and "valid role" in response.text


def test_agents_cannot_probe_which_staff_ids_exist(desk):
    app, _, _ = desk
    agent, csrf = signed_in(app, "agent")
    real = agent.post("/staff/people/1/password", data={"csrf": csrf})
    missing = agent.post("/staff/people/9999/password", data={"csrf": csrf})
    assert real.status_code == missing.status_code == 403


def test_customer_link_errors_follow_the_customers_language(desk):
    _, _, public = desk
    response = public.get("/customer/not-a-real-token?lang=hi")
    assert response.status_code == 404 and "यह निजी टिकट लिंक नहीं मिला।" in response.text


def test_health_reports_schema_and_requests_are_logged(desk, caplog):
    _, database, public = desk
    with caplog.at_level(logging.INFO, logger="helpdesk"):
        health = public.get("/health").json()
        public.get("/")
    assert health["schema_version"] == database.schema_version() >= 3 and health["classifier_ready"]
    assert any("method=GET path=/ status=200" in record.getMessage() for record in caplog.records)


def test_requester_is_warned_when_the_last_reviewer_is_deactivated(desk):
    app, database, _ = desk
    reference = new_ticket(database, "security")
    lead = staff(database, "security_lead")
    act(database, teams.request_approval, lead, ticket_row(database, reference), "account", "Confirm identity")
    reviewer = staff(database, "account_agent")
    admin, csrf = signed_in(app, "admin")
    admin.post(f"/staff/people/{reviewer['id']}", data={"csrf": csrf, "display_name": "Account agent", "role": "agent"})
    with database.connect() as db:
        bodies = [row[0] for row in db.execute("SELECT body FROM notifications WHERE user_id = ?", (lead["id"],))]
        status = db.execute("SELECT status FROM approvals").fetchone()[0]
    assert status == "pending"  # never approved by default
    assert any("Nobody in the Account team can decide" in body for body in bodies)
