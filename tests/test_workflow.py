import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import Database
from app.main import create_app
from app.settings import Settings


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("HELPDESK_AGENT_PASSWORD", "test-agent-password")
    monkeypatch.setenv("HELPDESK_ADMIN_PASSWORD", "test-admin-password")
    db_path = tmp_path / "helpdesk.db"
    app = create_app(Settings(database=db_path, samples=Path("missing.jsonl"), seed_samples=False))
    with TestClient(app) as client:
        yield client, Database(db_path)


def hidden(response, name):
    return re.search(fr'name="{name}" value="([\w-]+)"', response.text).group(1)


def sign_in(client, role="agent"):
    challenge = hidden(client.get("/staff/sign-in"), "challenge")
    response = client.post("/staff/sign-in", data={"challenge": challenge, "username": role, "password": f"test-{role}-password"})
    assert response.status_code == 200
    return hidden(response, "csrf")


def submit(client, subject="Help me", body="I need more details."):
    response = client.post("/tickets", data={"email": "test@example.com", "subject": subject, "body": body}, follow_redirects=False)
    assert response.status_code == 303
    path = response.headers["location"]
    ticket = client.get(path)
    return path, re.search(r"HD-[0-9A-F]{10}", ticket.text).group()


def test_public_ticket_persists_and_staff_queue_requires_signin(workspace):
    client, db = workspace
    assert client.get("/staff/queues", follow_redirects=False).status_code == 303
    path, number = submit(client, "Hacked account", "mera account hack ho gaya")
    assert number in client.get(path).text
    assert client.get("/customer/wrong-token").status_code == 404
    sign_in(client)
    assert number in client.get("/staff/queues?queue=security").text
    with db.connect() as connection:
        ticket = connection.execute("SELECT urgency, initial_queue FROM tickets WHERE reference = ?", (number,)).fetchone()
        assert tuple(ticket) == ("urgent", "security")


def test_reroute_reply_note_and_report(workspace, monkeypatch):
    client, db = workspace
    customer_url, number = submit(client)
    staff_url = "/staff/tickets/" + number
    csrf = sign_in(client)
    form = {"csrf": csrf, "queue": "technical", "status": "in_progress", "language": "hi", "script": "latin", "category": "technical", "urgency": "normal", "reason": "Technical team owns this."}
    assert client.post(staff_url + "/settings", data=form).status_code == 200
    assert "Initial route reviewed" in client.get(staff_url).text
    mock_draft = lambda turns, language, script, **options: f"Draft in {language}/{script}"
    monkeypatch.setattr("app.drafts.generate_draft", mock_draft)
    assert "Draft in hi/latin" in client.post(staff_url + "/draft", data={"csrf": csrf}).text
    data = {"csrf": csrf, "body": "Internal investigation.", "visibility": "internal", "action_id": "note-1"}
    assert client.post(staff_url + "/reply", data=data).status_code == 200
    assert "Internal investigation." not in client.get(customer_url).text
    assert "Internal investigation." in client.get(staff_url).text
    with db.connect() as connection:
        assert connection.execute("SELECT first_reply_at FROM tickets").fetchone()[0] is None
    data.update(body="Edited customer response.", visibility="public", action_id="send-1")
    assert client.post(staff_url + "/reply", data=data).status_code == 200
    assert client.post(staff_url + "/reply", data=data).status_code == 200
    # Once in the server's page, and once in the portal's copy of the thread (docs/PORTAL.md).
    customer_page = client.get(customer_url).text
    server_page, _, portal_data = customer_page.partition('<script type="application/json" id="portal-data">')
    assert server_page.count("Edited customer response.") == 1
    assert [m["body"] for m in json.loads(portal_data.split("</script>")[0])["messages"]].count("Edited customer response.") == 1
    report = client.get("/staff/reports?start=&end=")
    assert report.status_code == 200 and "Dates are in UTC." in report.text
    # The ticket started in Triage, so moving it out is sorting, not a routing mistake.
    assert "Of 1 that started in Triage" in report.text and "No reviews yet" in report.text
    assert "From 1 first reply" in report.text and "1 of 1 on time" in report.text


def test_generated_draft_keeps_what_the_agent_already_typed(workspace, monkeypatch):
    client, db = workspace
    _, number = submit(client)
    with db.connect(write=True) as connection:
        connection.execute("UPDATE tickets SET language = 'en' WHERE reference = ?", (number,))
    csrf = sign_in(client)
    monkeypatch.setattr("app.drafts.generate_draft", lambda turns, language, script, **options: "Draft reply.")
    page = client.post(f"/staff/tickets/{number}/draft", data={"csrf": csrf, "body": "We refunded you on Monday."}).text
    assert "We refunded you on Monday.\n\nDraft reply.</textarea>" in page


def test_json_partial_failure_is_repeatable_and_staff_csrf_protects(workspace):
    client, db = workspace
    csrf = sign_in(client)
    payload = {"messages": [
        {"message_id": "mail-1", "from": "test@example.com", "subject": "Hacked account", "body": "My account was hacked."},
        {"message_id": "mail-2", "from": "invalid", "subject": "Cannot login", "body": "Please help"},
    ]}
    assert client.post("/staff/import", data={"payload": json.dumps(payload)}).status_code == 403
    options = {"csrf": csrf, "payload": json.dumps(payload)}
    first = client.post("/staff/import", data=options)
    assert "Private customer link" in first.text
    assert "Enter a valid email address" in first.text
    assert "Already imported" in client.post("/staff/import", data=options).text
    payload["messages"][0]["subject"] = "New content under the same ID"
    options["payload"] = json.dumps(payload)
    assert "already belongs to different content" in client.post("/staff/import", data=options).text
    with db.connect() as connection:
        assert connection.execute("SELECT count(*) FROM tickets").fetchone()[0] == 1


def test_admin_can_edit_threshold_agent_cannot(workspace):
    client, db = workspace
    csrf = sign_in(client)
    assert client.post("/staff/routing", data={"csrf": csrf, "action": "threshold", "threshold": ".5"}).status_code == 403
    client.post("/staff/sign-out", data={"csrf": csrf})
    csrf = sign_in(client, "admin")
    assert client.post("/staff/routing", data={"csrf": csrf, "action": "threshold", "threshold": ".55"}).status_code == 200
    rule = {"csrf": csrf, "action": "save", "name": "Hindi Billing", "priority": "12", "language": "hi", "queue": "billing", "enabled": "on"}
    assert "Hindi Billing" in client.post("/staff/routing", data=rule).text
    with db.connect() as connection:
        assert connection.execute("SELECT threshold FROM routing_settings").fetchone()[0] == 0.55


def test_public_form_rejects_invalid_and_throttles(workspace):
    client, db = workspace
    for _ in range(12):
        result = client.post("/tickets", data={"email": "no", "subject": "Hello", "body": "Test"})
        assert result.status_code == 422
    assert client.post("/tickets", data={"email": "no"}).status_code == 429
    with db.connect() as connection:
        assert connection.execute("SELECT count(*) FROM tickets").fetchone()[0] == 0


def test_failed_sign_ins_lock_only_that_username_and_successes_never_count(workspace):
    client, _ = workspace

    def attempt(username, password):
        client.cookies.clear()
        challenge = hidden(client.get("/staff/sign-in"), "challenge")
        return client.post("/staff/sign-in", data={"challenge": challenge, "username": username, "password": password},
                           follow_redirects=False).status_code

    assert all(attempt("admin", "test-admin-password") == 303 for _ in range(12))  # more than ten, all fine
    assert all(attempt("agent", "wrong password") == 422 for _ in range(10))
    assert attempt("agent", "test-agent-password") == 429  # this username waits now, even with the right password
    assert attempt("admin", "test-admin-password") == 303  # colleagues on the same address can still sign in
