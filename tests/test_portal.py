"""The customer portal: the page wiring (bundle, fallback, data block) and every JSON endpoint under /portal-api/ and
/my-tickets/api/, including retries, abuse and the same privacy and session rules as the customer pages."""

import json
import logging
import re
import time

import pytest
from fastapi.testclient import TestClient

from app import mail, portal
from app.customer_access import CONFIRM_COOKIE, CUSTOMER_COOKIE
from app.customer_copy import COPY
from app.main import safe_path
from app.routes import portal_api
from app.text import clean_text
from tests.test_customer_email import emails, reply, ticket_row
from tests.test_customer_pages import FixedLanguage
from tests.test_my_tickets import ask, form_value, sign_in_link, signed_in_client
from tests.test_teams import desk, new_ticket, notifications  # noqa: F401  (desk is a fixture)


@pytest.fixture(autouse=True)
def mail_off_afterwards():
    yield
    mail.MODE.enabled = False


@pytest.fixture
def client(desk):
    desk.app.state.classifier = FixedLanguage("en")
    return desk.public


def new_request(client, *, request_id="request-0001-abcdef", lang="en", **fields):
    body = {"email": "asha@example.com", "subject": "App will not open", "body": "It closes at once.", "request_id": request_id}
    body.update(fields)
    return client.post(f"/portal-api/tickets?lang={lang}", json=body)


def token_of(url):
    return url.split("/customer/")[1].split("?")[0]


def tickets(desk):
    with desk.db.connect() as db:
        return [dict(row) for row in db.execute("SELECT reference, email, subject, status FROM tickets ORDER BY id")]


def page_data(html):
    match = re.search(r'<script type="application/json" id="portal-data">(.*?)</script>', html, re.S)
    assert match, "the page has no portal data block"
    return json.loads(match.group(1))


# The pages -----------------------------------------------------------------------

def test_customer_pages_link_the_built_bundle_and_keep_the_server_page(client):
    assets = portal.portal_assets()
    assert assets and assets["js"].startswith("/static/portal/assets/main-") and assets["css"]
    page = client.get("/?lang=hi").text
    assert f'<script type="module" src="{assets["js"]}"></script>' in page
    assert f'<link rel="stylesheet" href="{assets["css"][0]}" media="not all" data-portal-css>' in page
    assert '<link rel="stylesheet" href="/static/portal/boot.css" media="(scripting: enabled)">' in page
    # The server's form is still there, whole, for browsers without scripts.
    assert '<div id="portal-fallback" data-portal-fallback>' in page and 'action="/tickets?lang=hi"' in page
    assert '<div id="portal-root"></div>' in page
    data = page_data(page)
    assert (data["view"], data["lang"], data["chosen_language"]) == ("intake", "hi", "hi")
    assert data["copy"]["submit"] == COPY["hi"]["submit"] and not any(key.startswith("mail_") for key in data["copy"])
    for path in ("/static/portal/boot.css", assets["js"], assets["css"][0]):
        assert client.get(path).status_code == 200


def test_pages_work_without_a_built_bundle(client, monkeypatch):
    monkeypatch.setattr(portal, "MANIFEST", portal.PORTAL_DIR / "missing-manifest.json")
    page = client.get("/").text
    assert "portal-root" not in page and "portal-data" not in page and "/static/portal/" not in page
    assert '<div id="portal-fallback">' in page and 'name="email"' in page


def test_every_customer_page_carries_its_starting_state(client, desk):
    created = new_request(client).json()
    token = token_of(created["url"])
    reply(desk, created["reference"], "We are looking at it.", action_id="r1")
    reply(desk, created["reference"], "Checking the logs with the team.", internal=True, action_id="note")
    data = page_data(client.get(created["url"]).text)
    assert data["view"] == "ticket" and data["token"] == token and data["ticket"]["reference"] == created["reference"]
    assert [(m["author"], m["body"]) for m in data["messages"]] == [("customer", "It closes at once."), ("agent", "We are looking at it.")]
    assert all(set(message) == {"id", "author", "body", "created_at", "lang"} for message in data["messages"])
    assert re.fullmatch(r"[\w-]{20,}", data["action_id"])
    assert page_data(client.get("/my-tickets?lang=bn").text)["view"] == "my-email"
    assert page_data(client.get("/my-tickets/sent").text)["view"] == "my-sent"
    missing = client.get("/customer/not-a-real-token-at-all?lang=bn")
    error = page_data(missing.text)
    assert missing.status_code == 404 and (error["view"], error["lang"], error["error"]) == ("error", "bn", COPY["bn"]["error_link"])


def test_the_data_block_cannot_be_closed_by_customer_text(client):
    subject = "</script><script>alert(1)</script> & \u2028"
    created = new_request(client, subject=subject).json()
    html = client.get(created["url"]).text
    block = re.search(r'id="portal-data">(.*?)</script>', html, re.S).group(1)
    assert "<" not in block and ">" not in block and "\u2028" not in block
    assert page_data(html)["ticket"]["subject"] == clean_text(subject)


def test_the_page_only_carries_the_wording_that_matches_the_mail_setting(client):
    copy = page_data(client.get("/").text)["copy"]
    assert "receipt_hint" in copy and "receipt_hint_mail" not in copy and "private" in copy and "private_mail" not in copy


# New tickets -----------------------------------------------------------------------

def test_creating_a_ticket_returns_its_private_link(client, desk):
    response = new_request(client, lang="bn", ui_language="hi")
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["repeat"] is False and re.fullmatch(r"HD-\w+", created["reference"])
    assert re.fullmatch(r"/customer/[\w-]{20,}\?lang=hi", created["url"])
    assert client.get(created["url"]).status_code == 200
    assert tickets(desk) == [{"reference": created["reference"], "email": "asha@example.com", "subject": "App will not open", "status": "open"}]


def test_without_a_chosen_language_the_link_opens_in_the_tickets_language(client):
    client.app.state.classifier = FixedLanguage("bn")
    assert new_request(client, request_id="request-bn-000000001").json()["url"].endswith("?lang=bn")
    assert new_request(client, request_id="request-hi-000000001", ui_language="hi").json()["url"].endswith("?lang=hi")
    assert new_request(client, request_id="request-xx-000000001", ui_language="fr").json()["url"].endswith("?lang=bn")


def test_a_retried_request_returns_the_first_ticket_and_never_a_copy(client, desk):
    first = new_request(client)
    for _ in range(3):  # a double click, a retry after a lost answer, a reload that sends again
        again = new_request(client)
        assert again.status_code == 200 and again.json() == {**first.json(), "repeat": True}
    assert len(tickets(desk)) == 1
    # Each new request (a new id from the browser) is a new ticket.
    assert new_request(client, request_id="request-0002-abcdef").status_code == 201
    assert len(tickets(desk)) == 2
    # What the server keeps can't be used to open the ticket: a digest of the id, and the link sealed with it.
    with desk.db.connect() as db:
        rows = [dict(row) for row in db.execute("SELECT * FROM portal_requests")]
    token = token_of(first.json()["url"])
    assert len(rows) == 2 and not any("request-0001" in json.dumps(row) or token in json.dumps(row) for row in rows)


def test_the_same_request_id_with_other_details_is_refused(client, desk):
    new_request(client)
    changed = new_request(client, lang="hi", body="Something else entirely.")
    assert changed.status_code == 409 and changed.json() == {"error": COPY["hi"]["error_conflict"], "field": None}
    assert len(tickets(desk)) == 1


def test_a_request_still_being_created_is_not_created_twice(client, desk, monkeypatch):
    # The browser retries while the first copy is still classifying: the retry waits instead of creating.
    key = portal_api.digest("portal-request:request-0001-abcdef")
    fingerprint = portal_api.digest(json.dumps(["asha@example.com", "App will not open", "It closes at once."]))
    with desk.db.connect(write=True) as db:
        db.execute("INSERT INTO portal_requests(request_hash, fingerprint, created_at) VALUES (?, ?, ?)", (key, fingerprint, int(time.time())))
    busy = new_request(client, lang="bn")
    assert busy.status_code == 409 and busy.json()["error"] == COPY["bn"]["error_busy"] and tickets(desk) == []
    # A claim left behind by a request that never finished is taken over after two minutes.
    with desk.db.connect(write=True) as db:
        db.execute("UPDATE portal_requests SET created_at = ?", (int(time.time()) - portal_api.ABANDONED_SECONDS - 1,))
    assert new_request(client).status_code == 201 and len(tickets(desk)) == 1


def test_a_failed_create_can_be_retried(client, desk):
    class Broken:
        def predict(self, subject, body):
            raise RuntimeError("model unavailable")

    client.app.state.classifier = Broken()
    failed = new_request(client, lang="hi")
    assert failed.status_code == 500 and failed.json() == {"error": COPY["hi"]["error_server"]}
    with desk.db.connect() as db:
        assert db.execute("SELECT count(*) FROM portal_requests").fetchone()[0] == 0
    client.app.state.classifier = FixedLanguage("en")
    assert new_request(client).status_code == 201 and len(tickets(desk)) == 1


def test_requests_are_forgotten_after_an_hour(client, desk):
    new_request(client)
    with desk.db.connect(write=True) as db:
        db.execute("UPDATE portal_requests SET created_at = ?", (int(time.time()) - portal_api.REQUEST_SECONDS - 1,))
    new_request(client, request_id="request-0009-abcdef")
    with desk.db.connect() as db:
        assert db.execute("SELECT count(*) FROM portal_requests").fetchone()[0] == 1


@pytest.mark.parametrize("request_id", ["", "short", "has spaces in it ok", "x" * 101, 12345678901234567890])
def test_a_missing_or_malformed_request_id_is_refused(client, desk, request_id):
    response = new_request(client, request_id=request_id)
    assert response.status_code == 400 and response.json()["error"] == COPY["en"]["error_reload"]
    assert tickets(desk) == []


def test_invalid_fields_come_back_named_and_translated(client, desk):
    for field, value, key in (("email", "not-an-email", "error_email"), ("subject", "", "error_subject"), ("body", " ", "error_message"),
                              ("subject", "x" * 161, "error_subject"), ("body", "x" * 6001, "error_message")):
        response = new_request(client, lang="hi", **{field: value})
        assert response.status_code == 422 and response.json() == {"error": COPY["hi"][key], "field": field}
    assert tickets(desk) == []


def test_only_small_json_objects_with_the_expected_keys_are_read(client, desk):
    good = {"email": "a@example.com", "subject": "Hi", "body": "Help", "request_id": "request-0001-abcdef"}
    # A form post (what another site's page could send without asking) is refused.
    assert client.post("/portal-api/tickets", data=good).status_code == 415
    assert client.post("/portal-api/tickets", content=json.dumps(good), headers={"content-type": "text/plain"}).status_code == 415
    assert client.post("/portal-api/tickets?lang=bn", content=b"{not json", headers={"content-type": "application/json"}).json() == {
        "error": COPY["bn"]["error_reload"]}
    assert client.post("/portal-api/tickets", json=[good]).status_code == 400
    extra = client.post("/portal-api/tickets", json={**good, "source": "api"})
    assert extra.status_code == 400 and extra.json()["error"] == COPY["en"]["error_extra"]
    huge = client.post("/portal-api/tickets", content=b'{"body":"' + b"a" * 70_000 + b'"}', headers={"content-type": "application/json"})
    assert huge.status_code == 413 and huge.json()["error"] == COPY["en"]["error_too_large"]
    # Numbers and lists read as empty text, like files in a form.
    odd = client.post("/portal-api/tickets", json={**good, "subject": ["a"]})
    assert odd.status_code == 422 and odd.json()["field"] == "subject"
    assert tickets(desk) == []


def test_creating_shares_the_rate_limit_with_the_form(client, desk):
    for _ in range(12):
        client.post("/tickets", data={"email": "a@example.com", "subject": "Hi", "body": "Help"}, follow_redirects=False)
    limited = new_request(client, lang="hi")
    assert limited.status_code == 429 and limited.json() == {"error": COPY["hi"]["error_rate"]}
    assert len(tickets(desk)) == 12


# The private ticket link -----------------------------------------------------------

def test_the_thread_shows_only_public_messages_and_never_a_staff_name(client, desk):
    created = new_request(client).json()
    token = token_of(created["url"])
    reply(desk, created["reference"], "Please reinstall the app.", action_id="r1")
    reply(desk, created["reference"], "Agent thinks this is the March bug.", internal=True, action_id="note")
    response = client.get(f"/portal-api/customer/{token}")
    assert response.status_code == 200
    data = response.json()
    assert data["ticket"] == {**data["ticket"], "reference": created["reference"], "status": "in_progress", "subject": "App will not open"}
    assert [(m["author"], m["body"]) for m in data["messages"]] == [("customer", "It closes at once."), ("agent", "Please reinstall the app.")]
    text = response.text
    assert "March bug" not in text and "internal" not in text and "Support agent" not in text and "agent@" not in text
    with desk.db.connect() as db:
        names = [row[0] for row in db.execute("SELECT COALESCE(NULLIF(display_name, ''), username) FROM staff")]
    assert not any(f'"{name}"' in text for name in names)


def test_an_unknown_link_is_a_translated_json_404(client):
    response = client.get("/portal-api/customer/not-a-real-token-at-all?lang=bn")
    assert response.status_code == 404 and response.json() == {"error": COPY["bn"]["error_link"]}


def test_replying_adds_once_and_reopens_a_resolved_ticket(client, desk):
    created = new_request(client).json()
    token = token_of(created["url"])
    with desk.db.connect(write=True) as db:
        db.execute("UPDATE tickets SET status = 'resolved' WHERE reference = ?", (created["reference"],))
    path = f"/portal-api/customer/{token}/messages?lang=hi"
    message = {"body": "It broke again.", "action_id": "send-1", "ui_language": "hi"}
    first = client.post(path, json=message)
    assert first.status_code == 200 and first.json()["ticket"]["status"] == "in_progress"
    assert [m["body"] for m in first.json()["messages"]][-1] == "It broke again."
    assert client.post(path, json=message).json() == first.json()  # the same click twice adds nothing
    reused = client.post(path, json={**message, "body": "Something else"})
    assert reused.status_code == 422 and reused.json() == {"error": COPY["hi"]["error_action_used"], "field": None}
    empty = client.post(path, json={**message, "action_id": "send-2", "body": "   "})
    assert empty.status_code == 422 and empty.json() == {"error": COPY["hi"]["error_message"], "field": "body"}
    assert client.post(path, json={**message, "action_id": ""}).status_code == 422
    assert client.post(path, json={**message, "extra": 1}).status_code == 400
    assert client.post(path, data=message).status_code == 415
    assert client.post("/portal-api/customer/not-a-real-token-at-all/messages", json=message).status_code == 404
    with desk.db.connect() as db:
        bodies = [row[0] for row in db.execute("SELECT body FROM messages WHERE ticket_id = ? ORDER BY id", (ticket_row(desk.db, created["reference"])["id"],))]
    assert bodies == ["It closes at once.", "It broke again."]


def test_a_reply_notifies_the_team_like_the_form(client, desk):
    reference = new_ticket(desk, "billing")
    created = new_request(client).json()
    token = token_of(created["url"])
    client.post(f"/portal-api/customer/{token}/messages", json={"body": "Any news?", "action_id": "send-1"})
    assert reference and any(created["reference"] in note for note in notifications(desk, "agent"))


def test_replies_share_the_rate_limit_with_the_form(client):
    created = new_request(client).json()
    token = token_of(created["url"])
    for number in range(20):
        assert client.post(f"/portal-api/customer/{token}/messages", json={"body": "Ping", "action_id": f"a{number}"}).status_code == 200
    limited = client.post(f"/portal-api/customer/{token}/messages?lang=bn", json={"body": "Ping", "action_id": "late"})
    assert limited.status_code == 429 and limited.json() == {"error": COPY["bn"]["error_rate"]}


def test_private_links_never_reach_the_logs(client, caplog):
    assert safe_path("/portal-api/customer/secret-token") == "/portal-api/customer/..."
    assert safe_path("/portal-api/customer/secret-token/messages") == "/portal-api/customer/..."
    assert safe_path("/my-tickets/open/secret-token/confirm") == "/my-tickets/open/..."
    created = new_request(client).json()
    token = token_of(created["url"])
    with caplog.at_level(logging.INFO, logger="helpdesk"):
        client.get(f"/portal-api/customer/{token}")
        client.post(f"/portal-api/customer/{token}/messages", json={"body": "Hello", "action_id": "send-1"})
        client.get("/portal-api/customer/not-a-real-token-at-all")
    messages = [record.getMessage() for record in caplog.records]
    assert any("path=/portal-api/customer/..." in message for message in messages)
    assert not any(token in message or "not-a-real-token" in message or "asha@example.com" in message for message in messages)


# My tickets ------------------------------------------------------------------------

def ask_json(client, email, lang="en"):
    return client.post(f"/portal-api/my-tickets/link?lang={lang}", json={"email": email, "ui_language": lang})


def confirm_json(client, path, lang="en"):
    """Open a sign-in link like the portal does: load the page (which sets the confirm cookie), then post JSON."""
    page = client.get(path)
    assert page.status_code == 200
    token = path.split("/my-tickets/open/")[1].split("?")[0]
    return client.post(f"/my-tickets/open/{token}/confirm?lang={lang}", json={"confirm": form_value(page.text, "confirm"), "ui_language": lang})


def test_asking_for_a_link_gives_every_address_the_same_answer(desk):
    new_ticket(desk, "billing", email="known@example.com")
    new_ticket(desk, "billing", email="sample@example.com", source="sample", external_id="S-1")
    answers = [ask_json(desk.public, email, "hi") for email in ("KNOWN@example.com", "nobody@example.com", "sample@example.com")]
    assert all(answer.status_code == 202 for answer in answers)
    assert answers[0].json() == answers[1].json() == answers[2].json() == {"sent": True, "next": "/my-tickets/sent?lang=hi"}
    [sent] = emails(desk.db, kind="sign_in")
    assert (sent["recipient"], sent["language"]) == ("known@example.com", "hi")
    bad = ask_json(desk.public, "not-an-email", "bn")
    assert bad.status_code == 422 and bad.json() == {"error": COPY["bn"]["error_email"], "field": "email"}
    assert desk.public.post("/portal-api/my-tickets/link", data={"email": "known@example.com"}).status_code == 415


def test_asking_for_a_link_is_limited_per_address_and_shares_the_form_limit(desk):
    new_ticket(desk, "billing", email="known@example.com")
    for _ in range(3):
        assert ask_json(desk.public, "known@example.com").status_code == 202
    for _ in range(2):
        assert ask(desk.public, "known@example.com").status_code == 303  # the page form counts too
    limited = ask_json(desk.public, "Known@Example.com", "hi")
    assert limited.status_code == 429 and limited.json() == {"error": COPY["hi"]["error_rate"]}
    assert len(emails(desk.db, kind="sign_in")) == 5


def test_the_confirm_button_needs_this_browsers_cookie_and_works_once(desk):
    new_ticket(desk, "billing")
    ask(desk.public, "customer@example.com")
    path = sign_in_link(desk.db)
    token = path.split("/my-tickets/open/")[1].split("?")[0]
    confirm = form_value(desk.public.get(path).text, "confirm")
    stranger = TestClient(desk.app)
    refused = stranger.post(f"/my-tickets/open/{token}/confirm?lang=bn", json={"confirm": confirm})
    assert refused.status_code == 403 and refused.json() == {"error": COPY["bn"]["error_reload"]}
    assert CUSTOMER_COOKIE not in refused.headers.get("set-cookie", "")
    assert desk.public.post(f"/my-tickets/open/{token}/confirm", data={"confirm": confirm}).status_code == 415
    response = desk.public.post(f"/my-tickets/open/{token}/confirm?lang=hi", json={"confirm": confirm, "ui_language": "hi"})
    assert response.status_code == 200 and response.json() == {"next": "/my-tickets?lang=hi"}
    cookies = response.headers.get_list("set-cookie")
    session = next(cookie for cookie in cookies if cookie.startswith(f"{CUSTOMER_COOKIE}="))
    assert "HttpOnly" in session and "Path=/my-tickets" in session and "SameSite=lax" in session
    assert any(cookie.startswith(f'{CONFIRM_COOKIE}=""') and "Path=/my-tickets/open" in cookie for cookie in cookies)
    again = TestClient(desk.app)
    again.cookies.set(CONFIRM_COOKIE, "x", path="/my-tickets/open")
    used = again.post(f"/my-tickets/open/{token}/confirm?lang=bn", json={"confirm": "x"})
    assert used.status_code == 404 and used.json() == {"error": COPY["bn"]["error_sign_in"], "field": None}


def test_a_reply_email_link_opens_that_ticket(desk):
    reference = new_ticket(desk, "billing")
    reply(desk, reference, "Please try again now.")
    client = TestClient(desk.app)
    response = confirm_json(client, emails(desk.db, kind="reply")[0]["link_path"])
    assert response.json() == {"next": f"/my-tickets/{reference}?lang=en"}


def test_signed_out_browsers_get_a_translated_401(desk):
    reference = new_ticket(desk, "billing")
    stranger = TestClient(desk.app)
    for response in (stranger.get("/my-tickets/api/tickets?lang=hi"), stranger.get(f"/my-tickets/api/tickets/{reference}?lang=hi"),
                     stranger.post(f"/my-tickets/api/tickets/{reference}/messages?lang=hi", json={"body": "Hi", "action_id": "a", "csrf": "x"})):
        assert response.status_code == 401 and response.json() == {"error": COPY["hi"]["session_ended"]}
        assert "location" not in response.headers


def test_signed_in_customers_list_and_read_only_their_own_tickets(desk):
    first = new_ticket(desk, "billing", subject="Double charge")
    second = new_ticket(desk, "technical", email="CUSTOMER@example.com", subject="App crash")
    other = new_ticket(desk, "billing", email="someone@example.com", subject="Not yours")
    sample = new_ticket(desk, "billing", source="sample", external_id="S-9", subject="Sample ticket")
    reply(desk, first, "Refund is on its way.", action_id="r1")
    reply(desk, first, "Bank says three days.", internal=True, action_id="note")
    client = signed_in_client(desk)
    listing = client.get("/my-tickets/api/tickets")
    assert listing.status_code == 200
    data = listing.json()
    assert data["email"] == "CUSTOMER@example.com"
    assert [row["reference"] for row in data["tickets"]] == [second, first]
    assert set(data["tickets"][0]) == {"reference", "subject", "status", "created_at", "subject_lang", "updated_at"}
    thread = client.get(f"/my-tickets/api/tickets/{first}").json()
    assert [m["body"] for m in thread["messages"]] == ["Please help with this.", "Refund is on its way."]
    assert "Bank says" not in json.dumps(thread)
    for hidden in (other, sample, "HD-NOPE"):
        response = client.get(f"/my-tickets/api/tickets/{hidden}?lang=bn")
        assert response.status_code == 404 and response.json() == {"error": COPY["bn"]["error_not_found"]}


def test_signed_in_replies_need_the_form_token_and_add_once(desk):
    reference = new_ticket(desk, "billing")
    client = signed_in_client(desk)
    csrf = form_value(client.get(f"/my-tickets/{reference}").text, "csrf")
    path = f"/my-tickets/api/tickets/{reference}/messages?lang=bn"
    message = {"body": "Here is the receipt.", "action_id": "send-1", "csrf": csrf, "ui_language": "bn"}
    forged = client.post(path, json={**message, "csrf": "wrong"})
    assert forged.status_code == 403 and forged.json() == {"error": COPY["bn"]["error_reload"]}
    assert client.post(path, json={k: v for k, v in message.items() if k != "csrf"}).status_code == 403
    sent = client.post(path, json=message)
    assert sent.status_code == 200 and sent.json()["messages"][-1]["body"] == "Here is the receipt."
    assert client.post(path, json=message).json() == sent.json()
    empty = client.post(path, json={**message, "action_id": "send-2", "body": ""})
    assert empty.status_code == 422 and empty.json() == {"error": COPY["bn"]["error_message"], "field": "body"}
    other = new_ticket(desk, "billing", email="someone@example.com")
    assert client.post(f"/my-tickets/api/tickets/{other}/messages", json={**message, "action_id": "x"}).status_code == 404
    assert client.post(path, data=message).status_code == 415
    with desk.db.connect() as db:
        count = db.execute("SELECT count(*) FROM messages WHERE author = 'customer' AND ticket_id = ?", (ticket_row(desk.db, reference)["id"],)).fetchone()[0]
    assert count == 2
    assert f"The customer replied on {reference}." in notifications(desk, "agent")


def test_signing_out_needs_the_form_token(desk):
    reference = new_ticket(desk, "billing")
    client = signed_in_client(desk)
    csrf = form_value(client.get(f"/my-tickets/{reference}").text, "csrf")
    assert client.post("/my-tickets/api/sign-out", json={"csrf": "wrong"}).status_code == 403
    response = client.post("/my-tickets/api/sign-out?lang=hi", json={"csrf": csrf, "ui_language": "hi"})
    assert response.status_code == 200 and response.json() == {"next": "/my-tickets?lang=hi"}
    assert f'{CUSTOMER_COOKIE}=""' in response.headers["set-cookie"] and "Path=/my-tickets" in response.headers["set-cookie"]
    with desk.db.connect() as db:
        assert db.execute("SELECT count(*) FROM customer_sessions").fetchone()[0] == 0
    assert client.get("/my-tickets/api/tickets").status_code == 401
    # Signing out again, already signed out, is harmless.
    assert TestClient(desk.app).post("/my-tickets/api/sign-out", json={}).status_code == 200
