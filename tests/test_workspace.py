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


def saved_reply_id(database, title, language, script):
    with database.connect() as db:
        return db.execute("SELECT id FROM saved_replies WHERE title = ? AND language = ? AND script = ?", (title, language, script)).fetchone()[0]


def test_saved_replies_in_the_tickets_writing_form_come_first_and_insert_without_sending(desk):
    app, database, _ = desk
    reference = make_ticket(database)
    with database.connect(write=True) as db:
        db.execute("UPDATE tickets SET language = 'hi', script = 'latin' WHERE reference = ?", (reference,))
    agent, csrf = signed_in(app, "agent")
    url = f"/staff/tickets/{reference}"
    page = agent.get(url).text
    picker = re.search(r'<select name="reply_id">(.*?)</select>', page, re.S).group(1)
    groups = re.findall(r'<optgroup label="([^"]+)">', picker)
    assert groups[0] == "Hinglish (this ticket)" and groups[1] == "Hindi" and len(groups) == 5
    # Within the ticket's own form, its category (billing) comes first.
    first = re.search(r'<optgroup label="Hinglish \(this ticket\)">\s*<option value="(\d+)"', page).group(1)
    refund = saved_reply_id(database, "Double charge or refund check", "hi", "latin")
    assert int(first) == refund
    with database.connect() as db:
        before = db.execute("SELECT count(*) FROM messages").fetchone()[0]
    inserted = agent.post(url + "/insert-reply", data={"csrf": csrf, "body": "Namaste,", "reply_id": str(refund), "then_status": "waiting"})
    assert inserted.status_code == 200 and "Saved reply added. Check and edit it before sending." in inserted.text
    assert "Namaste,\n\nAapke paise do baar kat gaye" in inserted.text  # typed text kept, reply added below it
    assert f'<option value="{refund}" selected>' in inserted.text
    assert re.search(r'<option value="waiting"\s+selected', inserted.text)
    with database.connect() as db:
        assert db.execute("SELECT count(*) FROM messages").fetchone()[0] == before  # nothing was sent


def test_another_teams_saved_reply_cannot_be_inserted_and_typed_text_is_kept(desk):
    from app.replies import save_reply
    app, database, _ = desk
    reference = make_ticket(database, category="account", subject="Cannot sign in")
    with database.connect(write=True) as db:
        secret = save_reply(db, staff(database, "admin"), None, {
            "title": "Security team only", "body": "Internal security wording.", "language": "en", "script": "latin",
            "category": "", "team": "security"})
    agent, csrf = signed_in(app, "account_agent")  # Account only, not Security
    url = f"/staff/tickets/{reference}"
    assert "Security team only" not in agent.get(url).text
    refused = agent.post(url + "/insert-reply", data={"csrf": csrf, "body": "Keep me", "reply_id": str(secret)})
    assert refused.status_code == 422 and "That saved reply could not be found." in refused.text
    assert "Internal security wording." not in refused.text and ">Keep me</textarea>" in refused.text
    assert agent.post(url + "/insert-reply", data={"csrf": csrf, "body": "", "reply_id": "nine"}).status_code == 422
    # People who only collaborate on a shared ticket write internal notes, so they get no saved replies.
    lead, csrf = signed_in(app, "security_lead")
    with database.connect(write=True) as db:
        from app import teams
        teams.share_with_team(db, staff(database, "account_agent"), row(database, reference), "security", "Please look")
    shared = lead.get(url).text
    assert shared.count('name="reply_id"') == 0 and "Add an internal note" in shared
    assert lead.post(url + "/insert-reply", data={"csrf": csrf, "body": "", "reply_id": str(secret)}).status_code == 403


def test_show_in_english_says_when_only_the_start_of_a_long_message_was_translated(desk, monkeypatch):
    app, database, _ = desk
    reference = make_ticket(database, subject="Lamba sandesh", body="Mera paisa kat gaya. " * 120)  # about 2,500 characters
    with database.connect(write=True) as db:
        db.execute("UPDATE tickets SET language = 'hi', script = 'latin' WHERE reference = ?", (reference,))
        message_id = db.execute("SELECT id FROM messages").fetchone()[0]
    monkeypatch.setattr("app.drafts.translate_to_english", lambda text, model: "My money was deducted.")
    agent, csrf = signed_in(app, "agent")
    page = agent.post(f"/staff/tickets/{reference}/translate", data={"csrf": csrf, "message_id": message_id}).text
    assert "Only the first 2,000 characters were translated." in page


def version_of(page_text: str) -> str:
    return re.search(r'name="version" value="([^"]+)"', page_text).group(1)


def test_internal_notes_do_not_change_when_the_customer_replied(desk):
    app, database, _ = desk
    reference = make_ticket(database)
    agent, csrf = signed_in(app, "agent")
    url = f"/staff/tickets/{reference}"
    agent.post(url + "/reply", data={"csrf": csrf, "body": "Please send the order number.", "action_id": action_id(agent.get(url))})
    with database.connect(write=True) as db:
        db.execute("UPDATE messages SET created_at = '2026-01-01T00:00:00+00:00' WHERE author = 'customer'")
        db.execute("INSERT INTO messages(ticket_id, author, visibility, body, created_at) VALUES (?, 'customer', 'public', 'Order 7', '2026-01-02T00:00:00+00:00')",
                   (row(database, reference)["id"],))
    replied = re.compile(r"Customer replied ([^<]+)<")
    before = replied.search(agent.get("/staff/queues?view=replied").text).group(1)
    agent.post(url + "/reply", data={"csrf": csrf, "body": "Checked the payment log.", "visibility": "internal", "action_id": action_id(agent.get(url))})
    assert replied.search(agent.get("/staff/queues?view=replied").text).group(1) == before != "just now"


def test_labels_changed_by_routing_say_so_and_only_staff_edits_say_set_by_staff(desk):
    app, database, _ = desk
    vague = create_ticket(database, __import__("test_hardening").FixedClassifier("billing"),
                          validated_submission("c@example.com", "Hello", "Please help")).reference
    agent, _ = signed_in(app, "agent")
    page = agent.get(f"/staff/tickets/{vague}").text
    assert "Set by routing" in page and "Set by staff" not in page
    with database.connect(write=True) as db:
        ticket = row(database, vague)
        db.execute("UPDATE tickets SET category = 'account' WHERE id = ?", (ticket["id"],))
        db.execute("INSERT INTO audit_events(ticket_id, user_id, event, detail, created_at) VALUES (?, ?, 'Labels updated', 'Account', ?)",
                   (ticket["id"], staff(database, "agent")["id"], "2026-12-25T10:00:00+00:00"))
    assert "Set by staff" in agent.get(f"/staff/tickets/{vague}").text


def test_show_in_english_keeps_the_note_being_written_and_its_mode(desk, monkeypatch):
    app, database, _ = desk
    reference = make_ticket(database, subject="Paisa kat gaya", body="Mera paisa do baar kat gaya")
    with database.connect(write=True) as db:
        db.execute("UPDATE tickets SET language = 'hi', script = 'latin' WHERE reference = ?", (reference,))
        message_id = db.execute("SELECT id FROM messages").fetchone()[0]
    agent, csrf = signed_in(app, "agent")
    url = f"/staff/tickets/{reference}"
    page = agent.get(url).text
    # The button posts the message box's form, so the box's text, mode and next status travel with it.
    assert re.search(r'<button[^>]+form="composer"[^>]+formaction="[^"]+/translate"[^>]+formnovalidate', page)
    typed = {"csrf": csrf, "message_id": message_id, "body": "Fraud team flagged this card", "visibility": "internal", "then_status": ""}

    def broken(text, model):
        raise DraftError("The translation model could not translate this message right now.")

    for fake in (lambda text, model: "My money was taken twice", broken):
        monkeypatch.setattr("app.drafts.translate_to_english", fake)
        shown = agent.post(url + "/translate", data=typed).text
        assert ">Fraud team flagged this card</textarea>" in shown
        assert re.search(r'value="internal"\s+checked', shown)
    monkeypatch.setattr("app.drafts.translate_to_english", lambda text, model: "My money was taken twice")
    shown = agent.post(url + "/translate", data={**typed, "visibility": "public", "then_status": "waiting"}).text
    assert re.search(r'value="public"\s+checked', shown) and re.search(r'<option value="waiting"\s+selected', shown)


def test_a_blocked_resolve_is_not_left_selected_and_resolved_tickets_offer_no_approval_request(desk):
    app, database, _ = desk
    reference = make_ticket(database)
    agent, csrf = signed_in(app, "agent")
    url = f"/staff/tickets/{reference}"
    assert "Only the Billing team can see this ticket." in agent.get(url).text
    agent.post(url + "/approvals", data={"csrf": csrf, "team": "account", "request": "Confirm the refund"})
    page = agent.post(url + "/reply", data={"csrf": csrf, "body": "Done.", "then_status": "resolved", "action_id": action_id(agent.get(url))})
    assert page.status_code == 422 and not re.search(r'value="resolved"\s+selected', page.text)
    assert "Only the Billing team can see this ticket." not in page.text  # Account was asked, so it can read it
    with database.connect() as db:
        approval = db.execute("SELECT id FROM approvals").fetchone()[0]
    withdrawn = agent.post(url + f"/approvals/{approval}", data={"csrf": csrf, "decision": "withdraw"}, follow_redirects=False)
    assert withdrawn.headers["location"] == url + "?done=withdrawn"
    assert "Approval request withdrawn." in agent.get(url + "?done=withdrawn").text
    with database.connect(write=True) as db:
        db.execute("UPDATE tickets SET status = 'resolved' WHERE reference = ?", (reference,))
    resolved = agent.get(url).text
    assert "Another team must sign off first?" not in resolved and "Reopen the ticket to ask another team" in resolved


def test_failed_transfers_and_label_fixes_reopen_with_the_choices_kept(desk):
    app, database, _ = desk
    reference = make_ticket(database)
    agent, csrf = signed_in(app, "agent")
    url = f"/staff/tickets/{reference}"
    ticket = row(database, reference)
    common = {"csrf": csrf, "version": version_of(agent.get(url).text), "status": ticket["status"], "language": ticket["language"],
              "script": ticket["script"], "category": ticket["category"], "urgency": ticket["urgency"]}
    failed = agent.post(url + "/settings", data={**common, "panel": "transfer", "queue": "technical", "review_queue": "handoff", "reason": "   "})
    assert failed.status_code == 422
    transfer = re.search(r'<details class="nested" open>\s*<summary>Transfer to another team</summary>(.*?)</details>', failed.text, re.S)
    assert transfer and 'role="alert"' in transfer.group(1)
    assert re.search(r'<option value="technical"\s+selected', transfer.group(1)) and re.search(r'value="handoff"\s+selected', transfer.group(1))
    failed = agent.post(url + "/settings", data={**common, "panel": "labels", "queue": ticket["queue"], "urgency": "urgent",
                                                 "review_queue": "account", "reason": ""})
    assert failed.status_code == 422
    labels = re.search(r'<details class="surface details-panel"\s+open>\s*<summary>Correct the labels</summary>(.*?)</details>', failed.text, re.S)
    assert labels and 'role="alert"' in labels.group(1)
    assert re.search(r'<option value="urgent"\s+selected', labels.group(1)) and re.search(r'<option value="account"\s+selected', labels.group(1))


def test_default_list_and_deadline_cards_cover_own_teams_and_search_reaches_shared_tickets(desk):
    from test_hardening import FixedClassifier
    app, database, _ = desk
    shared = create_ticket(database, FixedClassifier("security"), validated_submission("c@example.com", "Someone is in my account", "Strange logins")).reference
    own = make_ticket(database, category="account", subject="Cannot change my phone number")
    with database.connect(write=True) as db:
        db.execute("UPDATE tickets SET due_at = '2020-01-01T00:00:00+00:00'")
        db.execute("UPDATE tickets SET language = 'hi', script = 'mixed' WHERE reference = ?", (own,))
    account, _ = signed_in(app, "account_agent")
    assert shared in account.get("/staff/queues?view=shared").text  # the default share rule shares security with Account
    listed = account.get("/staff/queues").text
    assert own in listed and shared not in listed
    overdue = account.get("/staff/queues?sla=overdue").text
    assert own in overdue and shared not in overdue
    assert shared in account.get(f"/staff/queues?search={shared}").text
    mixed = account.get("/staff/queues?writing=mixed").text
    assert own in mixed and "Mixed or uncertain" in mixed
    assert own not in account.get("/staff/queues?writing=hi").text


def test_signing_out_clears_drafts_kept_in_the_browser(desk):
    app, _, _ = desk
    agent, csrf = signed_in(app, "agent")
    signed_out = agent.post("/staff/sign-out", data={"csrf": csrf}, follow_redirects=False)
    assert signed_out.status_code == 303 and signed_out.headers["clear-site-data"] == '"storage"'
