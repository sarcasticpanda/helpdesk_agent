"""Regression tests for the 1.1.0 polish: logging privacy, errors, health, SLA, follow-ups, links."""

import json
import logging
import re
import sqlite3

from fastapi.testclient import TestClient

from app.intake import create_ticket, validated_submission
from app.sla import sla_state, sla_text
from test_hardening import FixedClassifier, desk, new_ticket, signed_in, staff  # noqa: F401  (desk is a fixture)


def customer_ticket(database, category="billing"):
    """Create a ticket and return its customer token, which only the receipt carries."""
    return create_ticket(database, FixedClassifier(category), validated_submission("c@example.com", "Card charged twice", "Charged twice.")).token


def test_crashes_keep_security_headers_and_never_log_a_customer_link(desk, caplog, monkeypatch):
    app, database, _ = desk
    import app.routes.public as public_routes

    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    token = customer_ticket(database)
    monkeypatch.setattr(public_routes, "thread", broken)
    client = TestClient(app, raise_server_exceptions=False)
    with caplog.at_level(logging.INFO, logger="helpdesk"):
        response = client.get(f"/customer/{token}")
    assert response.status_code == 500 and "Something went wrong on our side" in response.text
    assert response.headers["X-Request-ID"] and "default-src 'self'" in response.headers["Content-Security-Policy"]
    logged = "\n".join(record.getMessage() for record in caplog.records)
    assert token not in logged and "path=/customer/..." in logged


def test_framework_errors_use_plain_words(desk):
    _, _, public = desk
    missing = public.get("/staff/no-such-page")
    assert missing.status_code == 404 and "That page could not be found." in missing.text and "Not Found" not in missing.text
    wrong_method = public.post("/health")
    assert wrong_method.status_code == 405 and "Method Not Allowed" not in wrong_method.text


def test_health_is_degraded_without_a_classifier_and_down_without_a_database(desk, monkeypatch):
    app, database, public = desk
    health = public.get("/health")
    assert health.status_code == 200 and health.json()["status"] == "degraded"

    def unreadable(*args, **kwargs):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(app.state.database, "connect", unreadable)
    down = public.get("/health")
    assert down.status_code == 503 and down.json() == {"status": "down", "database": "unavailable"}


def test_sla_clock_stops_when_a_ticket_is_closed_without_a_reply():
    created, due = "2026-01-01T10:00:00+00:00", "2026-01-01T10:15:00+00:00"
    assert sla_text(due, None, status="resolved") == "Closed without a reply"
    assert sla_state(created, due, None, status="resolved") == "closed"
    # A reply still decides the result, whatever the status.
    assert sla_state(created, due, "2026-01-01T10:05:00+00:00", status="resolved") == "met"


def test_follow_up_on_an_unassigned_resolved_ticket_reopens_it_and_tells_the_team(desk):
    app, database, public = desk
    token = customer_ticket(database)
    with database.connect(write=True) as db:
        db.execute("UPDATE tickets SET status = 'resolved', queue = 'account'")
        ticket = db.execute("SELECT * FROM tickets").fetchone()
    page = public.get(f"/customer/{token}")
    action_id = re.search(r'name="action_id" value="([\w-]+)"', page.text).group(1)
    sent = public.post(f"/customer/{token}", data={"body": "It happened again today.", "action_id": action_id, "ui_language": "en"})
    assert sent.status_code == 200
    with database.connect() as db:
        status = db.execute("SELECT status FROM tickets WHERE id = ?", (ticket["id"],)).fetchone()[0]
        events = [row[0] for row in db.execute("SELECT event FROM audit_events WHERE ticket_id = ?", (ticket["id"],))]
        told = {row[0] for row in db.execute(
            "SELECT username FROM notifications JOIN staff ON staff.id = user_id WHERE ticket_id = ? AND body LIKE 'The customer replied%'",
            (ticket["id"],))}
    assert status == "in_progress" and "Reopened by customer" in events
    assert told == {"agent", "account_agent"}


def test_password_reset_is_refused_for_a_deactivated_person(desk):
    app, database, _ = desk
    reviewer = staff(database, "account_agent")
    admin, csrf = signed_in(app, "admin")
    admin.post(f"/staff/people/{reviewer['id']}", data={"csrf": csrf, "display_name": "Account agent", "role": "agent"})
    response = admin.post(f"/staff/people/{reviewer['id']}/password", data={"csrf": csrf})
    assert response.status_code == 422 and "Reactivate this person before resetting their password." in response.text


def test_replaced_customer_link_survives_a_refresh_and_opens_in_the_ticket_language(desk):
    app, database, public = desk
    reference = new_ticket(database, "billing")
    with database.connect(write=True) as db:
        db.execute("UPDATE tickets SET language = 'hi' WHERE reference = ?", (reference,))
    agent, csrf = signed_in(app, "agent")
    url = f"/staff/tickets/{reference}"
    replaced = agent.post(url + "/private-link", data={"csrf": csrf}, follow_redirects=False)
    assert replaced.status_code == 303 and replaced.headers["location"] == url + "?done=link"
    shown = agent.get(url + "?done=link")
    link = re.search(r'/customer/[\w-]+\?lang=hi', shown.text).group(0)
    refreshed = agent.get(url + "?done=link")
    assert link in refreshed.text, "a refresh must show the same link, not replace it again"
    assert public.get(link).status_code == 200
    other_browser, _ = signed_in(app, "agent")
    assert "/customer/" not in other_browser.get(url + "?done=link").text


def test_imported_ticket_links_carry_the_ticket_language(desk):
    app, database, _ = desk
    admin, csrf = signed_in(app, "admin")
    batch = {"messages": [{"message_id": "m-1", "from": "a@example.com", "subject": "Hello", "body": "Please help"}]}
    page = admin.post("/staff/import", data={"csrf": csrf, "payload": json.dumps(batch)})
    assert re.search(r'href="/customer/[\w-]+\?lang=\w+">Private customer link', page.text)


def test_reply_mode_is_checked_and_a_failed_note_keeps_its_text(desk):
    app, database, _ = desk
    reference = new_ticket(database, "billing")
    agent, csrf = signed_in(app, "agent")
    url = f"/staff/tickets/{reference}/reply"
    odd = agent.post(url, data={"csrf": csrf, "body": "Hello", "visibility": "broadcast", "action_id": "odd-1"})
    assert odd.status_code == 422 and "Choose Reply to customer or Internal note." in odd.text
    long_note = "Checked the logs. " * 400
    failed = agent.post(url, data={"csrf": csrf, "body": long_note, "visibility": "internal", "action_id": "note-1"})
    assert failed.status_code == 422 and "Checked the logs." in failed.text
    with database.connect() as db:
        assert db.execute("SELECT count(*) FROM messages WHERE author = 'agent'").fetchone()[0] == 0


def test_import_survives_lone_surrogates_and_huge_numbers(desk):
    app, database, _ = desk
    admin, csrf = signed_in(app, "admin")
    surrogate = '{"messages": [{"message_id": "m-\\ud800", "from": "a@example.com", "subject": "Hi \\ud800", "body": "Help \\udfff"}]}'
    page = admin.post("/staff/import", data={"csrf": csrf, "payload": surrogate})
    assert page.status_code == 200 and "Private customer link" in page.text
    huge = '{"messages": [' + "1" * 5000 + "]}"
    refused = admin.post("/staff/import", data={"csrf": csrf, "payload": huge})
    assert refused.status_code == 422 and "valid UTF-8 JSON" in refused.text


def test_a_crafted_path_cannot_add_fields_to_the_request_log(desk, caplog):
    app, _, _ = desk
    with caplog.at_level(logging.INFO, logger="helpdesk"):
        TestClient(app).get("/qa-logtest%20status=303%20user=admin")
    line = next(record.getMessage() for record in caplog.records if "qa-logtest" in record.getMessage())
    assert "path=/qa-logtest%20status%3D303%20user%3Dadmin " in line and line.count(" status=") == 1 and line.count(" user=") == 1
