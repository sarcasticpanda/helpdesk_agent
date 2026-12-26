"""Integrations: connection keys, the JSON ticket API under /api/v1, and signed webhook deliveries."""

import hashlib
import hmac
import json
import re
import threading
import time
from datetime import timedelta

import httpx
import pytest

from app import background, integrations
from app.integrations import (BACKOFF, LEASE, MAX_ATTEMPTS, authenticate, create_connection, deliver_webhooks, revoke_connection,
                              set_webhook, webhook_job)
from app.intake import create_ticket, validated_submission
from app.routes import api
from app.sla import utc_now
from app.tickets import SettingsChange, append_message, update_settings
from tests.test_teams import INCIDENT, FixedClassifier, Staff, act, desk, new_ticket, person, run  # noqa: F401  (desk is a fixture)


HOOK = "https://bot.example.com/deskline"
TICKET = {"email": "customer@example.com", "subject": "Card charged twice", "body": "My card was charged twice for one order."}


def connect(desk, name="Website chat", webhook=None):
    """Add a connection as the owner. Returns its id, API key, and signing secret (None without a webhook)."""
    admin = person(desk.db, "admin")
    with desk.db.connect(write=True) as db:
        connection_id, key = create_connection(db, admin, name)
        secret = set_webhook(db, admin, connection_id, webhook) if webhook else None
    return connection_id, key, secret


def call(desk, method, path, key=None, **options):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    return desk.public.request(method, path, headers={**headers, **options.pop("headers", {})}, **options)


def create(desk, key, **fields):
    return call(desk, "POST", "/api/v1/tickets", key, json={**TICKET, **fields})


def row(desk, reference):
    with desk.db.connect() as db:
        return db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone()


def agent_message(desk, reference, body="We are checking this now.", *, internal=False, action="reply-1"):
    agent = person(desk.db, "agent")
    number = row(desk, reference)["id"]
    run(desk, lambda db: append_message(db, number, user_id=agent["id"], body=body, internal=internal, action_id=action))


def set_status(desk, reference, status):
    ticket = row(desk, reference)
    labels = {key: ticket[key] for key in ("language", "script", "category", "urgency")}
    act(desk, update_settings, person(desk.db, "agent"), reference, SettingsChange(ticket["queue"], status, labels, "", ""))


def deliveries(desk):
    with desk.db.connect() as db:
        return [{**dict(item), "payload": json.loads(item["payload"])} for item in db.execute("SELECT * FROM webhook_deliveries ORDER BY id")]


class Receiver:
    """A webhook receiver on an httpx.MockTransport. It checks each signature and answers with ``status``."""

    def __init__(self, secret, status=200, *, delay=0.0):
        self.secret, self.status, self.delay = secret, status, delay
        self.requests, self.verified = [], []
        self.lock = threading.Lock()

    def __call__(self, request: httpx.Request):
        time.sleep(self.delay)
        timestamp = request.headers["X-Deskline-Timestamp"]
        expected = "sha256=" + hmac.new(self.secret.encode(), f"{timestamp}.".encode() + request.content, hashlib.sha256).hexdigest()
        with self.lock:
            self.requests.append(request)
            self.verified.append(hmac.compare_digest(request.headers["X-Deskline-Signature"], expected))
        if isinstance(self.status, Exception):
            raise self.status
        return httpx.Response(self.status, headers={"Location": "https://elsewhere.example.com/"} if 300 <= self.status < 400 else {})

    def client(self):
        return httpx.Client(transport=httpx.MockTransport(self), follow_redirects=False)


@pytest.fixture
def billing(desk):
    """Route API tickets as confident billing questions."""
    desk.app.state.classifier = FixedClassifier("billing")
    return desk


# Keys and authentication -------------------------------------------------------------

def test_the_admin_page_shows_a_new_key_once_and_stores_only_its_digest(desk):
    admin = Staff(desk.app, "admin")
    response = admin.post("/staff/integrations", {"name": "Website chat"})
    assert response.status_code == 200 and "Copy this API key now" in response.text
    key = re.search(r'<code class="secret">(dsk_[\w-]+)</code>', response.text).group(1)
    assert len(key) > 40
    with desk.db.connect() as db:
        stored = dict(db.execute("SELECT * FROM connections").fetchone())
    assert stored["key_hash"] == hashlib.sha256(key.encode()).hexdigest() and stored["key_prefix"] == key[:12]
    assert key not in json.dumps(stored)
    page = admin.get("/staff/integrations").text
    assert key not in page and f"{key[:12]}…" in page and "Website chat" in page and "Not used yet" in page
    assert create(desk, key).status_code == 201


def test_missing_wrong_and_revoked_keys_get_401_as_json(desk):
    connection_id, key, _ = connect(desk)
    attempts = [
        call(desk, "GET", "/api/v1/tickets/HD-0000000000"),
        call(desk, "GET", "/api/v1/tickets/HD-0000000000", headers={"Authorization": f"Basic {key}"}),
        call(desk, "GET", "/api/v1/tickets/HD-0000000000", "dsk_not-a-real-key"),
        call(desk, "POST", "/api/v1/tickets", "dsk_not-a-real-key", json=TICKET),
    ]
    with desk.db.connect(write=True) as db:
        revoke_connection(db, person(desk.db, "admin"), connection_id)
    attempts.append(create(desk, key))
    for response in attempts:
        assert response.status_code == 401 and response.headers["content-type"] == "application/json"
        assert response.json()["error"].endswith(".") and response.headers["www-authenticate"].startswith("Bearer")
    with desk.db.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 0


def test_a_staff_session_does_not_open_the_api(desk):
    admin = Staff(desk.app, "admin")
    response = admin.client.post("/api/v1/tickets", json=TICKET)
    assert response.status_code == 401 and response.json() == {"error": "Send the connection key in the Authorization header, as Bearer and then the key."}


def test_last_used_is_recorded_at_most_once_a_minute(desk):
    connection_id, key, _ = connect(desk)
    with desk.db.connect() as db:
        assert authenticate(db, key)["id"] == connection_id
        first = db.execute("SELECT last_used_at FROM connections").fetchone()[0]
        db.execute("UPDATE connections SET last_used_at = ?", ((utc_now() - timedelta(seconds=30)).isoformat(),))
        authenticate(db, key)
        recent = db.execute("SELECT last_used_at FROM connections").fetchone()[0]
        db.execute("UPDATE connections SET last_used_at = ?", ((utc_now() - timedelta(minutes=2)).isoformat(),))
        authenticate(db, key)
        renewed = db.execute("SELECT last_used_at FROM connections").fetchone()[0]
        assert authenticate(db, key.upper()) is None and authenticate(db, "") is None
    assert first and recent < first <= renewed


# Creating tickets ----------------------------------------------------------------

def test_an_api_ticket_is_classified_routed_and_remembers_its_connection(billing):
    connection_id, key, _ = connect(billing)
    response = create(billing, key, external_id="chat-1")
    assert response.status_code == 201
    body = response.json()
    assert re.fullmatch(r"HD-[0-9A-F]{10}", body["reference"])
    assert {key: body[key] for key in ("status", "queue", "category", "urgency", "language", "external_id", "created")} == {
        "status": "open", "queue": "billing", "category": "billing", "urgency": "normal", "language": "en", "external_id": "chat-1", "created": True}
    assert body["customer_url"].startswith("http://127.0.0.1:8000/customer/")
    ticket = row(billing, body["reference"])
    assert (ticket["source"], ticket["external_id"], ticket["connection_id"], ticket["connection_external_id"]) == ("json", None, connection_id, "chat-1")
    customer_page = billing.public.get(body["customer_url"].removeprefix("http://127.0.0.1:8000"))
    assert customer_page.status_code == 200 and "My card was charged twice" in customer_page.text
    # The routing rules apply too: an account-compromise report goes to Security as urgent.
    incident = create(billing, key, subject="Account problem", body=INCIDENT).json()
    assert (incident["queue"], incident["urgency"], incident["external_id"]) == ("security", "urgent", None)


def test_a_retry_returns_the_same_ticket_and_reused_ids_conflict(billing):
    _, key, _ = connect(billing)
    _, other_key, _ = connect(billing, "WhatsApp bot")
    first = create(billing, key, external_id="chat-1").json()
    again = create(billing, key, external_id="chat-1")
    assert again.status_code == 200 and again.json() == {**first, "customer_url": None, "created": False}
    conflict = create(billing, key, external_id="chat-1", body="Something else entirely.")
    assert conflict.status_code == 409 and "different" in conflict.json()["error"]
    # Ids are per connection, and imports keep their own ids, so neither reuses this ticket.
    other = create(billing, other_key, external_id="chat-1")
    assert other.status_code == 201 and other.json()["reference"] != first["reference"]
    imported = create_ticket(billing.db, FixedClassifier("billing"), validated_submission(TICKET["email"], TICKET["subject"], TICKET["body"], "json", "chat-1"))
    assert imported.token and imported.reference not in (first["reference"], other.json()["reference"])
    with billing.db.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 3


@pytest.mark.parametrize("payload, status, error", [
    ({**TICKET, "email": "not an email"}, 422, "Enter a valid email address."),
    ({**TICKET, "subject": ""}, 422, "The subject must have 1 to 160 characters."),
    ({"email": "customer@example.com", "subject": "Hello"}, 422, "The message must have 1 to 6,000 characters."),
    ({**TICKET, "body": 42}, 422, "The message must have 1 to 6,000 characters."),
    ({**TICKET, "external_id": ""}, 422, "The external_id must be text of 1 to 160 characters."),
    ({**TICKET, "external_id": 7}, 422, "The external_id must be text of 1 to 160 characters."),
    ([TICKET], 400, "The request body must be a JSON object."),
])
def test_invalid_tickets_get_a_plain_json_error(billing, payload, status, error):
    _, key, _ = connect(billing)
    response = call(billing, "POST", "/api/v1/tickets", key, json=payload)
    assert (response.status_code, response.json()) == (status, {"error": error})


# Reading and following up ----------------------------------------------------------

def test_a_connection_reads_and_writes_only_its_own_tickets(billing):
    _, key, _ = connect(billing)
    _, other_key, _ = connect(billing, "WhatsApp bot")
    reference = create(billing, key).json()["reference"]
    web_reference = new_ticket(billing, "billing")
    agent_message(billing, reference, "Internal: check the payment gateway.", internal=True, action="note-1")
    agent_message(billing, reference, "We are checking the payment now.")
    response = call(billing, "GET", f"/api/v1/tickets/{reference}", key)
    assert response.status_code == 200
    body = response.json()
    assert body["reference"] == reference and body["status"] == "in_progress"
    assert [(message["author"], message["body"]) for message in body["messages"]] == [
        ("customer", TICKET["body"]), ("agent", "We are checking the payment now.")]
    assert "Internal" not in response.text and "Support agent" not in response.text and TICKET["email"] not in response.text
    for path in (f"/api/v1/tickets/{reference}", f"/api/v1/tickets/{web_reference}", "/api/v1/tickets/HD-0000000000"):
        used = key if reference not in path else other_key
        assert call(billing, "GET", path, used).status_code == 404
        refused = call(billing, "POST", f"{path}/messages", used, json={"body": "Hello?", "external_id": "m-1"})
        assert refused.status_code == 404 and refused.json() == {"error": "This connection has no ticket with that reference."}
    assert len(call(billing, "GET", f"/api/v1/tickets/{reference}", key).json()["messages"]) == 2


def test_a_follow_up_reopens_a_waiting_ticket_and_a_retry_adds_nothing(billing):
    _, key, _ = connect(billing)
    reference = create(billing, key).json()["reference"]
    agent_message(billing, reference)
    set_status(billing, reference, "waiting")
    follow_up = {"body": "It happened again today.", "external_id": "msg-77"}
    response = call(billing, "POST", f"/api/v1/tickets/{reference}/messages", key, json=follow_up)
    assert response.status_code == 201
    assert response.json() == {"reference": reference, "status": "in_progress", "created": True,
                               "message": {"author": "customer", "body": "It happened again today.", "created_at": response.json()["message"]["created_at"]}}
    again = call(billing, "POST", f"/api/v1/tickets/{reference}/messages", key, json=follow_up)
    assert again.status_code == 200 and again.json()["created"] is False and again.json()["message"] == response.json()["message"]
    changed = call(billing, "POST", f"/api/v1/tickets/{reference}/messages", key, json={**follow_up, "body": "Different words."})
    assert changed.status_code == 409
    missing_id = call(billing, "POST", f"/api/v1/tickets/{reference}/messages", key, json={"body": "No id"})
    assert missing_id.status_code == 422 and missing_id.json() == {"error": "The external_id must be text of 1 to 80 characters."}
    empty = call(billing, "POST", f"/api/v1/tickets/{reference}/messages", key, json={"body": "  ", "external_id": "msg-78"})
    assert empty.status_code == 422
    with billing.db.connect() as db:
        bodies = [item[0] for item in db.execute("SELECT body FROM messages WHERE ticket_id = ? ORDER BY id", (row(billing, reference)["id"],))]
        notices = [item[0] for item in db.execute("SELECT body FROM notifications")]
    assert bodies.count("It happened again today.") == 1 and len(bodies) == 3
    assert notices.count(f"The customer replied on {reference}.") >= 1


# Webhook events --------------------------------------------------------------------

def test_agent_replies_and_status_changes_queue_webhooks_but_notes_and_customer_messages_do_not(billing):
    _, key, _ = connect(billing, webhook=HOOK)
    reference = create(billing, key, external_id="chat-9").json()["reference"]
    agent_message(billing, reference, "Internal: refund approved by finance.", internal=True, action="note-1")
    call(billing, "POST", f"/api/v1/tickets/{reference}/messages", key, json={"body": "Any news?", "external_id": "m-1"})
    assert deliveries(billing) == []
    agent_message(billing, reference, "Your refund is on its way.")
    set_status(billing, reference, "waiting")
    queued = deliveries(billing)
    assert [item["event"] for item in queued] == ["ticket.replied", "ticket.status_changed"]
    assert all(item["status"] == "pending" and item["attempts"] == 0 for item in queued)
    replied, changed = (item["payload"] for item in queued)
    assert replied["id"] == queued[0]["event_id"] and replied["id"].startswith("evt_") and replied["event"] == "ticket.replied"
    assert replied["ticket"] == {"reference": reference, "status": "in_progress", "queue": "billing", "category": "billing",
                                 "urgency": "normal", "language": "en", "external_id": "chat-9"}
    assert replied["message"]["body"] == "Your refund is on its way." and replied["message"]["created_at"]
    assert changed["ticket"]["status"] == "waiting" and changed["previous_status"] == "in_progress" and "message" not in changed
    assert set(replied) == {"id", "event", "occurred_at", "ticket", "message"} and set(replied["message"]) == {"body", "created_at"}
    assert set(changed) == {"id", "event", "occurred_at", "ticket", "previous_status"}
    text = json.dumps([item["payload"] for item in queued])
    assert "Internal" not in text and "Support agent" not in text and TICKET["email"] not in text
    # The customer writing again reopens the ticket, which the bot hears about as a status change.
    call(billing, "POST", f"/api/v1/tickets/{reference}/messages", key, json={"body": "Still waiting.", "external_id": "m-2"})
    assert deliveries(billing)[-1]["payload"]["previous_status"] == "waiting"


def test_no_webhooks_for_web_tickets_other_connections_or_revoked_ones(billing):
    hooked_id, hooked_key, _ = connect(billing, webhook=HOOK)
    _, quiet_key, _ = connect(billing, "Email forwarder")
    web_reference = new_ticket(billing, "billing")
    quiet_reference = create(billing, quiet_key).json()["reference"]
    hooked_reference = create(billing, hooked_key).json()["reference"]
    agent_message(billing, web_reference)
    agent_message(billing, quiet_reference)
    assert deliveries(billing) == []
    agent_message(billing, hooked_reference)
    assert [item["ticket_id"] for item in deliveries(billing)] == [row(billing, hooked_reference)["id"]]
    with billing.db.connect(write=True) as db:
        revoke_connection(db, person(billing.db, "admin"), hooked_id)
    assert deliveries(billing)[0]["status"] == "failed" and deliveries(billing)[0]["last_error"] == "The connection was revoked."
    set_status(billing, hooked_reference, "resolved")
    assert len(deliveries(billing)) == 1


# Delivery ----------------------------------------------------------------------------

def queued_reply(desk, webhook=HOOK):
    """A connection with a webhook, one of its tickets, and one queued reply delivery. Returns the secret and the reference."""
    _, key, secret = connect(desk, webhook=webhook)
    reference = create(desk, key).json()["reference"]
    agent_message(desk, reference)
    return secret, reference


def test_a_delivery_is_signed_and_marked_sent(billing):
    secret, reference = queued_reply(billing)
    receiver = Receiver(secret)
    moment = utc_now() + timedelta(seconds=1)
    assert deliver_webhooks(billing.db, client=receiver.client(), clock=lambda: moment) == 1
    request, = receiver.requests
    sent, = deliveries(billing)
    assert receiver.verified == [True] and str(request.url) == HOOK and request.method == "POST"
    assert request.headers["content-type"] == "application/json" and request.headers["user-agent"] == "Deskline-Webhooks/1.2"
    assert request.headers["x-deskline-event"] == "ticket.replied" and request.headers["x-deskline-delivery"] == sent["event_id"]
    assert request.headers["x-deskline-timestamp"] == str(int(moment.timestamp()))
    assert json.loads(request.content) == sent["payload"] and sent["payload"]["ticket"]["reference"] == reference
    assert (sent["status"], sent["attempts"], sent["last_status_code"], sent["last_error"], sent["sent_at"]) == ("sent", 1, 200, None, moment.isoformat())
    assert deliver_webhooks(billing.db, client=receiver.client(), clock=lambda: moment + timedelta(hours=1)) == 0


def test_a_failing_receiver_is_retried_with_backoff_then_marked_failed(billing):
    secret, _ = queued_reply(billing)
    receiver = Receiver(secret, 500)
    moment = utc_now() + timedelta(seconds=1)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        assert deliver_webhooks(billing.db, client=receiver.client(), clock=lambda: moment) == 1
        delivery, = deliveries(billing)
        assert (delivery["attempts"], delivery["last_status_code"], delivery["last_error"]) == (attempt, 500, "The receiver answered 500.")
        if attempt < MAX_ATTEMPTS:
            wait = BACKOFF[attempt - 1]
            assert delivery["status"] == "pending" and delivery["next_attempt_at"] == (moment + wait).isoformat()
            assert deliver_webhooks(billing.db, client=receiver.client(), clock=lambda: moment + wait - timedelta(seconds=1)) == 0
            moment += wait
    assert delivery["status"] == "failed" and len(receiver.requests) == MAX_ATTEMPTS == 6 and all(receiver.verified)
    assert [wait.total_seconds() for wait in BACKOFF] == [60, 300, 1800, 7200, 21600]
    assert deliver_webhooks(billing.db, client=receiver.client(), clock=lambda: moment + timedelta(days=2)) == 0


@pytest.mark.parametrize("answer, error", [
    (302, "The receiver answered 302, a redirect. Webhooks don't follow redirects, so use the final address."),
    (httpx.ConnectError("connection refused"), "Could not connect: connection refused."),
    (httpx.ReadTimeout("slow"), "No answer within 10 seconds."),
])
def test_redirects_and_network_errors_count_as_failed_attempts(billing, answer, error):
    secret, _ = queued_reply(billing)
    receiver = Receiver(secret, answer)
    assert deliver_webhooks(billing.db, client=receiver.client(), clock=lambda: utc_now() + timedelta(seconds=1)) == 1
    delivery, = deliveries(billing)
    assert (delivery["status"], delivery["attempts"], delivery["last_error"]) == ("pending", 1, error)
    assert len(receiver.requests) == 1


def test_a_leased_delivery_is_not_sent_twice(billing):
    secret, _ = queued_reply(billing)
    receiver = Receiver(secret)
    moment = utc_now() + timedelta(seconds=1)
    assert integrations.claim(billing.db, moment) is not None  # another process is sending it
    assert deliver_webhooks(billing.db, client=receiver.client(), clock=lambda: moment + timedelta(seconds=30)) == 0
    # If that process died, the lease runs out and the delivery is sent once.
    assert deliver_webhooks(billing.db, client=receiver.client(), clock=lambda: moment + LEASE + timedelta(seconds=1)) == 1
    assert len(receiver.requests) == 1 and deliveries(billing)[0]["status"] == "sent"


def test_two_workers_running_together_send_each_delivery_once(billing):
    _, key, secret = connect(billing, webhook=HOOK)
    for number in range(4):
        agent_message(billing, create(billing, key, external_id=f"chat-{number}").json()["reference"], action=f"reply-{number}")
    receiver = Receiver(secret, delay=0.05)
    workers = [threading.Thread(target=deliver_webhooks, args=(billing.db,), kwargs={"client": receiver.client()}) for _ in range(2)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    sent = [request.headers["x-deskline-delivery"] for request in receiver.requests]
    assert sorted(sent) == sorted(item["event_id"] for item in deliveries(billing)) and len(set(sent)) == 4
    assert {item["status"] for item in deliveries(billing)} == {"sent"}


def test_the_background_job_uses_the_shared_client_factory(billing, monkeypatch):
    secret, _ = queued_reply(billing)
    receiver = Receiver(secret)
    monkeypatch.setattr(integrations, "client_factory", receiver.client)
    assert ("webhooks", webhook_job) in background.JOBS
    webhook_job(billing.db, billing.app.state.settings)
    assert receiver.verified == [True] and deliveries(billing)[0]["status"] == "sent"


def test_a_removed_webhook_address_stops_waiting_deliveries(billing):
    _, reference = queued_reply(billing)
    connection_id = row(billing, reference)["connection_id"]
    with billing.db.connect(write=True) as db:
        assert set_webhook(db, person(billing.db, "admin"), connection_id, "") is None
    assert deliveries(billing)[0]["status"] == "failed" and deliveries(billing)[0]["last_error"] == "The webhook address was removed."
    agent_message(billing, reference, "Another reply.", action="reply-2")
    assert len(deliveries(billing)) == 1


# The admin page --------------------------------------------------------------------

def test_the_integrations_page_is_for_admins_and_checks_the_csrf_token(desk):
    anonymous = desk.public.get("/staff/integrations", follow_redirects=False)
    assert anonymous.status_code == 303 and anonymous.headers["location"] == "/staff/sign-in"
    agent = Staff(desk.app, "agent")
    assert agent.get("/staff/integrations").status_code == 403
    assert agent.post("/staff/integrations", {"name": "Sneaky"}).status_code == 403
    admin = Staff(desk.app, "admin")
    forged = admin.client.post("/staff/integrations", data={"csrf": "forged", "name": "Website chat"}, follow_redirects=False)
    assert forged.status_code == 403
    connection_id, _, _ = connect(desk)
    for path in (f"/staff/integrations/{connection_id}/revoke", f"/staff/integrations/{connection_id}/webhook", f"/staff/integrations/{connection_id}/secret"):
        assert agent.post(path, {"webhook_url": HOOK}).status_code == 403
        assert admin.client.post(path, data={"csrf": "forged", "webhook_url": HOOK}).status_code == 403
    with desk.db.connect() as db:
        assert [tuple(item) for item in db.execute("SELECT name, webhook_url, revoked_at FROM connections")] == [("Website chat", None, None)]
    page = admin.get("/staff/integrations").text
    assert "No connections yet" not in page and "No deliveries yet." in page


def test_admin_sets_a_webhook_sees_the_secret_once_replaces_it_and_revokes(desk):
    admin = Staff(desk.app, "admin")
    empty = admin.get("/staff/integrations").text
    assert "No connections yet" in empty and 'href="/staff/integrations/api-guide"' in empty and 'style="' not in empty and "<script>" not in empty
    assert "\u2013" not in empty and "\u2014" not in empty
    added = admin.post("/staff/integrations", {"name": "WhatsApp bot"})
    key = re.search(r'<code class="secret">(dsk_[\w-]+)</code>', added.text).group(1)
    duplicate = admin.post("/staff/integrations", {"name": "whatsapp BOT"})
    assert duplicate.status_code == 422 and "A connection with this name already exists." in duplicate.text
    with desk.db.connect() as db:
        connection_id = db.execute("SELECT id FROM connections").fetchone()[0]
    for bad in ("ftp://bot.example.com/hook", "javascript:alert(1)", "https://user:pass@bot.example.com/", "bot.example.com", "https://" + "a" * 500):
        refused = admin.post(f"/staff/integrations/{connection_id}/webhook", {"webhook_url": bad})
        assert refused.status_code == 422 and f'id="webhook-{connection_id}-error"' in refused.text
    saved = admin.post(f"/staff/integrations/{connection_id}/webhook", {"webhook_url": HOOK})
    secret = re.search(r'<code class="secret">(whsec_[\w-]+)</code>', saved.text).group(1)
    assert "Copy this signing secret now" in saved.text and 'data-clean-url="/staff/integrations"' in saved.text
    moved = admin.post(f"/staff/integrations/{connection_id}/webhook", {"webhook_url": HOOK + "/v2"})
    assert moved.status_code == 303 and moved.headers["location"] == f"/staff/integrations?done=webhook#connection-{connection_id}"
    page = admin.get(moved.headers["location"]).text
    assert secret not in page and HOOK + "/v2" in page and "Deliveries keep the same signing secret." in page
    replaced = admin.post(f"/staff/integrations/{connection_id}/secret")
    new = re.search(r'<code class="secret">(whsec_[\w-]+)</code>', replaced.text).group(1)
    assert new != secret and "New signing secret for WhatsApp bot." in replaced.text
    with desk.db.connect() as db:
        assert tuple(db.execute("SELECT webhook_url, webhook_secret FROM connections").fetchone()) == (HOOK + "/v2", new)
    revoked = admin.post(f"/staff/integrations/{connection_id}/revoke")
    assert revoked.status_code == 303 and create(desk, key).status_code == 401
    page = admin.get("/staff/integrations").text
    assert "Revoked" in page and f'action="/staff/integrations/{connection_id}/webhook"' not in page
    assert admin.post(f"/staff/integrations/{connection_id}/secret").status_code == 422
    assert admin.post("/staff/integrations/999/revoke").status_code == 404
    with desk.db.connect() as db:
        events = [item[0] for item in db.execute("SELECT event FROM audit_events WHERE ticket_id IS NULL ORDER BY id")]
    assert events == ["Connection added", "Webhook address set", "Webhook address set", "Webhook secret replaced", "Connection revoked"]


def test_recent_deliveries_list_failures_and_retry_now_queues_one_more_try(billing):
    admin = Staff(billing.app, "admin")
    secret, reference = queued_reply(billing)
    with billing.db.connect(write=True) as db:
        db.execute("UPDATE webhook_deliveries SET status = 'failed', attempts = ?, last_status_code = 503, last_error = 'The receiver answered 503.'",
                   (MAX_ATTEMPTS,))
    page = admin.get("/staff/integrations").text
    assert f'href="/staff/tickets/{reference}"' in page and "The receiver answered 503." in page and "Retry now" in page
    delivery_id = deliveries(billing)[0]["id"]
    retried = admin.post(f"/staff/integrations/deliveries/{delivery_id}/retry")
    assert retried.status_code == 303 and deliveries(billing)[0]["status"] == "pending"
    assert admin.post(f"/staff/integrations/deliveries/{delivery_id}/retry").status_code == 422  # only failed ones
    receiver = Receiver(secret)
    assert deliver_webhooks(billing.db, client=receiver.client(), clock=lambda: utc_now() + timedelta(seconds=1)) == 1
    assert deliveries(billing)[0]["status"] == "sent" and receiver.verified == [True]


def test_the_ticket_page_names_the_connection_a_ticket_came_through(billing):
    _, key, _ = connect(billing, "Telegram bot")
    reference = create(billing, key).json()["reference"]
    agent = Staff(billing.app, "agent")
    assert "Came in through the Telegram bot connection." in agent.get(f"/staff/tickets/{reference}").text
    assert "Came in through" not in agent.get(f"/staff/tickets/{new_ticket(billing, 'billing')}").text


# Errors and limits -------------------------------------------------------------------

def test_errors_under_the_api_are_json_and_keep_the_security_headers(billing):
    _, key, _ = connect(billing)
    answers = {
        "unknown path": (call(billing, "GET", "/api/v1/nothing-here", key), 404),
        "wrong method": (call(billing, "DELETE", "/api/v1/tickets", key), 405),
        "bad json": (call(billing, "POST", "/api/v1/tickets", key, content=b"{not json", headers={"Content-Type": "application/json"}), 400),
        "not utf-8": (call(billing, "POST", "/api/v1/tickets", key, content=b'{"email": "\xff"}'), 400),
    }
    for name, (response, status) in answers.items():
        assert response.status_code == status, name
        assert response.headers["content-type"] == "application/json" and set(response.json()) == {"error"}, name
        assert response.headers["x-content-type-options"] == "nosniff" and "default-src 'self'" in response.headers["content-security-policy"]
        assert response.headers["cache-control"] == "no-store" and "set-cookie" not in response.headers
    # Pages outside the API keep their HTML error pages.
    page = billing.public.get("/staff/nothing-here")
    assert page.status_code == 404 and page.headers["content-type"].startswith("text/html")


def test_a_server_error_under_the_api_is_json(billing, monkeypatch):
    _, key, _ = connect(billing)

    def broken(*args, **kwargs):
        raise RuntimeError("database exploded")

    monkeypatch.setattr(api, "thread", broken)
    response = call(billing, "GET", f"/api/v1/tickets/{create(billing, key).json()['reference']}", key)
    assert response.status_code == 500 and response.json() == {"error": "Something went wrong on our side. Try again in a moment."}
    assert "database exploded" not in response.text


def test_bodies_over_64_kb_get_413(billing):
    _, key, _ = connect(billing)
    big = json.dumps({**TICKET, "body": "x" * (64 * 1024)})
    response = call(billing, "POST", "/api/v1/tickets", key, content=big, headers={"Content-Type": "application/json"})
    assert response.status_code == 413 and response.json() == {"error": "The request body must be 64 KB or smaller."}

    def chunks():  # no Content-Length, so the size is checked while reading
        for _ in range(70):
            yield b"x" * 1024

    streamed = call(billing, "POST", "/api/v1/tickets", key, content=chunks())
    assert streamed.status_code == 413
    huge = call(billing, "POST", "/api/v1/tickets", key, content=b"x" * 2_000_000)
    assert huge.status_code == 413 and huge.headers["content-type"] == "application/json"
    with billing.db.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 0


def test_each_key_has_its_own_rate_limit(billing, monkeypatch):
    _, key, _ = connect(billing)
    _, other_key, _ = connect(billing, "WhatsApp bot")
    start = (int(time.time()) // 60) * 60 + 1  # early in a minute, so the window can't roll over mid-test
    monkeypatch.setattr("app.auth.time.time", lambda: start)
    monkeypatch.setattr(api, "RATE_LIMIT", 3)
    answers = [call(billing, "GET", "/api/v1/tickets/HD-0000000000", key).status_code for _ in range(4)]
    assert answers == [404, 404, 404, 429]
    limited = call(billing, "GET", "/api/v1/tickets/HD-0000000000", key)
    assert limited.json() == {"error": "Too many requests with this key. Wait a minute and try again."} and limited.headers["retry-after"] == "59"
    assert call(billing, "GET", "/api/v1/tickets/HD-0000000000", other_key).status_code == 404


def test_the_api_guide_is_served_by_the_app_to_admins_only(desk):
    guide = Staff(desk.app, "admin").get("/staff/integrations/api-guide")
    assert guide.status_code == 200 and guide.headers["content-type"].startswith("text/plain")
    assert "X-Deskline-Signature" in guide.text and "/api/v1/tickets" in guide.text
    assert Staff(desk.app, "agent").get("/staff/integrations/api-guide").status_code == 403

