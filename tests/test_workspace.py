"""The 1.1.0 agent workspace: queue filters, Take next ticket, the composer, translation, and notifications."""

import re

from app.drafts import DraftError
from app.intake import create_ticket, validated_submission
from test_hardening import FixedClassifier, desk, new_ticket, signed_in, staff  # noqa: F401  (desk is a fixture)


def make_ticket(database, category="billing", subject="A billing issue", body="Please help", urgency="normal"):
    reference = create_ticket(database, FixedClassifier(category), validated_submission("c@example.com", subject, body)).reference
    with database.connect(write=True) as db:
        db.execute("UPDATE tickets SET urgency = ? WHERE reference = ?", (urgency, reference))
    return reference


def row(database, reference):
    with database.connect() as db:
        return db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone()


def action_id(page) -> str:
    return re.search(r'name="action_id" value="([\w-]+)"', page.text).group(1)


def test_take_next_assigns_the_ticket_due_soonest_in_my_teams(desk):
    app, database, _ = desk
    later = make_ticket(database, urgency="normal")
    sooner = make_ticket(database, urgency="urgent")
    with database.connect(write=True) as db:
        db.execute("UPDATE tickets SET due_at = '2026-01-01T10:00:00+00:00' WHERE reference = ?", (sooner,))
        db.execute("UPDATE tickets SET due_at = '2026-01-01T12:00:00+00:00' WHERE reference = ?", (later,))
    lead, csrf = signed_in(app, "security_lead")  # Security only: billing tickets are not theirs to take
    assert lead.post("/staff/queues/next", data={"csrf": csrf}, follow_redirects=False).headers["location"] == "/staff/queues?done=none"
    agent, csrf = signed_in(app, "agent")
    taken = agent.post("/staff/queues/next", data={"csrf": csrf}, follow_redirects=False)
    assert taken.headers["location"] == f"/staff/tickets/{sooner}?done=taken"
    assert row(database, sooner)["assignee_id"] == staff(database, "agent")["id"] and row(database, later)["assignee_id"] is None
    admin, csrf = signed_in(app, "admin")  # admins are in no team, so they can't hold tickets
    assert "Take next ticket" not in admin.get("/staff/queues").text
    assert admin.post("/staff/queues/next", data={"csrf": csrf}).status_code == 403


def test_queue_filters_search_messages_and_find_overdue_and_follow_ups(desk):
    app, database, public = desk
    overdue = make_ticket(database, subject="Card charged twice", body="Order 4471 was charged twice")
    fresh = make_ticket(database, subject="Invoice copy")
    with database.connect(write=True) as db:
        db.execute("UPDATE tickets SET due_at = '2020-01-01T00:00:00+00:00' WHERE reference = ?", (overdue,))
        db.execute("UPDATE tickets SET due_at = '2999-01-01T00:00:00+00:00', language = 'hi', script = 'latin' WHERE reference = ?", (fresh,))
    agent, csrf = signed_in(app, "agent")
    listed = agent.get("/staff/queues?sla=overdue").text
    assert overdue in listed and fresh not in listed
    assert agent.get("/staff/queues?search=4471").text.count("/staff/tickets/") == 1  # found by message text
    hinglish = agent.get("/staff/queues?writing=hinglish").text
    assert fresh in hinglish and overdue not in hinglish
    # A customer writing again after a reply puts the ticket in Customer replied.
    page = agent.get(f"/staff/tickets/{fresh}")
    agent.post(f"/staff/tickets/{fresh}/reply", data={"csrf": csrf, "body": "Here is your copy.", "action_id": action_id(page)})
    assert fresh not in agent.get("/staff/queues?view=replied").text
    with database.connect(write=True) as db:
        db.execute("INSERT INTO messages(ticket_id, author, visibility, body, created_at) VALUES (?, 'customer', 'public', 'Thanks, one more thing', '2026-12-25T10:00:00+00:00')",
                   (row(database, fresh)["id"],))
    assert fresh in agent.get("/staff/queues?view=replied").text
    past_end = agent.get("/staff/queues?page_no=40").text
    assert "This page is past the end of the list" in past_end and "Go to the first page" in past_end


def test_first_reply_assigns_an_unowned_ticket_and_can_set_waiting_in_one_step(desk):
    app, database, _ = desk
    reference = make_ticket(database)
    agent, csrf = signed_in(app, "agent")
    url = f"/staff/tickets/{reference}"
    sent = agent.post(url + "/reply", data={"csrf": csrf, "body": "Please send the order number.", "then_status": "waiting",
                                            "action_id": action_id(agent.get(url))}, follow_redirects=False)
    assert sent.headers["location"] == url + "?done=replied_waiting"
    ticket = row(database, reference)
    assert ticket["status"] == "waiting" and ticket["assignee_id"] == staff(database, "agent")["id"] and ticket["first_reply_at"]
    page = agent.get(url + "?done=replied_waiting").text
    assert "Reply from Support agent" in page and "Reply sent. The ticket is waiting for the customer." in page


def test_send_and_resolve_is_undone_when_an_approval_is_pending(desk):
    app, database, _ = desk
    from app import teams
    reference = make_ticket(database, category="security")
    with database.connect(write=True) as db:
        lead = staff(database, "security_lead")
        teams.request_approval(db, lead, db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone(), "account", "Confirm identity")
    client, csrf = signed_in(app, "security_lead")
    url = f"/staff/tickets/{reference}"
    refused = client.post(url + "/reply", data={"csrf": csrf, "body": "Your access is restored.", "then_status": "resolved",
                                                "action_id": action_id(client.get(url))})
    assert refused.status_code == 422 and "Your access is restored.</textarea>" in refused.text
    with database.connect() as db:
        assert db.execute("SELECT count(*) FROM messages WHERE author = 'agent'").fetchone()[0] == 0
    assert row(database, reference)["status"] != "resolved"


def test_customers_never_see_staff_names(desk):
    app, database, public = desk
    receipt = create_ticket(database, FixedClassifier("billing"), validated_submission("c@example.com", "Refund", "Where is my refund?"))
    agent, csrf = signed_in(app, "agent")
    url = f"/staff/tickets/{receipt.reference}"
    agent.post(url + "/reply", data={"csrf": csrf, "body": "We are checking.", "action_id": action_id(agent.get(url))})
    customer_page = public.get(f"/customer/{receipt.token}").text
    assert "We are checking." in customer_page and "Support agent" not in customer_page


def test_opening_a_ticket_marks_its_notifications_read(desk):
    app, database, _ = desk
    from app.teams import notify
    reference = make_ticket(database)
    agent_id = staff(database, "agent")["id"]
    with database.connect(write=True) as db:
        notify(db, [agent_id], row(database, reference)["id"], "The customer replied.")
    with database.connect() as db:
        assert db.execute("SELECT count(*) FROM notifications WHERE user_id = ? AND read_at IS NULL", (agent_id,)).fetchone()[0] == 1
    agent, _ = signed_in(app, "agent")
    agent.get(f"/staff/tickets/{reference}")
    with database.connect() as db:
        assert db.execute("SELECT count(*) FROM notifications WHERE user_id = ? AND read_at IS NULL", (agent_id,)).fetchone()[0] == 0


def test_show_in_english_translates_one_customer_message_for_staff_only(desk, monkeypatch):
    app, database, _ = desk
    reference = make_ticket(database, subject="Paisa kat gaya", body="Mera paisa do baar kat gaya")
    with database.connect(write=True) as db:
        db.execute("UPDATE tickets SET language = 'hi', script = 'latin' WHERE reference = ?", (reference,))
        message_id = db.execute("SELECT id FROM messages").fetchone()[0]
    seen = []

    def fake_translate(text, model):
        seen.append(text)
        return "My money was taken twice"

    monkeypatch.setattr("app.drafts.translate_to_english", fake_translate)
    agent, csrf = signed_in(app, "agent")
    url = f"/staff/tickets/{reference}"
    assert "Show in English" in agent.get(url).text
    page = agent.post(url + "/translate", data={"csrf": csrf, "message_id": message_id}).text
    assert "My money was taken twice" in page and "the customer never sees it" in page
    assert seen == ["Mera paisa do baar kat gaya"]
    with database.connect() as db:  # nothing is stored
        assert db.execute("SELECT count(*) FROM messages").fetchone()[0] == 1

    def broken(text, model):
        raise DraftError("The draft model is unreachable. Try again or write the reply manually.")

    monkeypatch.setattr("app.drafts.translate_to_english", broken)
    failed = agent.post(url + "/translate", data={"csrf": csrf, "message_id": message_id})
    assert failed.status_code == 422 and "The original message is unchanged." in failed.text
    assert agent.post(url + "/translate", data={"csrf": csrf, "message_id": 99999}).status_code == 422
