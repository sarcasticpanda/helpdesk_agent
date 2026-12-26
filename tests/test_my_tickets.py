"""My tickets: sign-in by email without telling anyone which addresses have tickets, one-time links, sessions scoped
to one address, replies, and the Tickets on this device list on the support page."""

import logging
import re
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import mail
from app.customer_access import CONFIRM_COOKIE, CUSTOMER_COOKIE
from app.customer_copy import COPY
from app.main import safe_path
from tests.test_customer_email import MAIL_ON, emails, make_desk, reply, ticket_row
from tests.test_teams import desk, new_ticket, notifications  # noqa: F401  (desk is a fixture)


@pytest.fixture(autouse=True)
def mail_off_afterwards():
    yield
    mail.MODE.enabled = False


def ask(client, email, lang="en"):
    return client.post(f"/my-tickets?lang={lang}", data={"email": email, "ui_language": lang}, follow_redirects=False)


def sign_in_link(database):
    return emails(database, kind="sign_in")[-1]["link_path"]


def open_link(client, path, lang=None):
    """Open a sign-in link the way a person does: load the confirm page, then press its button."""
    page = client.get(path)
    assert page.status_code == 200, page.text
    confirm = re.search(r'name="confirm" value="([\w-]+)"', page.text).group(1)
    return client.post(path, data={"confirm": confirm, "ui_language": lang or path.rsplit("=", 1)[-1]}, follow_redirects=False)


def logins(database):
    with database.connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM customer_logins ORDER BY id")]


def signed_in_client(desk, email="customer@example.com"):
    client = TestClient(desk.app)
    ask(client, email)
    response = open_link(client, sign_in_link(desk.db))
    assert response.status_code == 303
    return client


def form_value(page, name):
    return re.search(fr'name="{name}" value="([\w-]+)"', page).group(1)


# Asking for a link ---------------------------------------------------------------

def test_asking_shows_the_same_page_whether_or_not_the_address_has_tickets(desk):
    new_ticket(desk, "billing", email="known@example.com")
    new_ticket(desk, "billing", email="sample@example.com", source="sample", external_id="S-1")
    known, unknown, sample = ask(desk.public, "KNOWN@example.com"), ask(desk.public, "nobody@example.com"), ask(desk.public, "sample@example.com")
    assert known.status_code == unknown.status_code == sample.status_code == 303
    assert known.headers["location"] == unknown.headers["location"] == "/my-tickets/sent?lang=en"
    page = desk.public.get(known.headers["location"]).text
    assert "If we have tickets for this address, we sent a sign-in link. It works for 30 minutes." in page
    [sent] = emails(desk.db, kind="sign_in")
    # Sent to the address on file, in the page language, with a single-use link that lasts 30 minutes.
    assert (sent["recipient"], sent["ticket_id"], sent["status"]) == ("known@example.com", None, "kept")
    [login] = logins(desk.db)
    assert (login["purpose"], login["email"], login["ticket_id"]) == ("sign_in", "known@example.com", None)
    assert abs(login["expires_at"] - (time.time() + 1800)) < 60


def test_asking_in_hindi_sends_a_hindi_email_and_shows_hindi_pages(desk):
    new_ticket(desk, "billing", email="asha@example.com")
    form = desk.public.get("/my-tickets?lang=hi").text
    assert COPY["hi"]["my_intro"] in form and 'lang="hi"' in form
    response = ask(desk.public, "asha@example.com", "hi")
    assert COPY["hi"]["my_sent"] in desk.public.get(response.headers["location"]).text
    sent = emails(desk.db, kind="sign_in")[0]
    assert sent["language"] == "hi" and sent["subject"] == COPY["hi"]["mail_sign_in_subject"] and sent["link_path"].endswith("?lang=hi")
    bad = ask(desk.public, "not-an-email", "bn")
    assert bad.status_code == 422 and COPY["bn"]["error_email"] in bad.text and 'aria-invalid="true"' in bad.text


def test_asking_is_rate_limited_per_address_and_per_email(desk):
    new_ticket(desk, "billing", email="known@example.com")
    for _ in range(5):
        assert ask(desk.public, "known@example.com").status_code == 303
    limited = ask(desk.public, "Known@Example.com", "hi")
    assert limited.status_code == 429 and COPY["hi"]["error_rate"] in limited.text
    assert len(emails(desk.db, kind="sign_in")) == 5
    for number in range(4):
        assert ask(desk.public, f"other{number}@example.com").status_code == 303
    assert ask(desk.public, "another@example.com").status_code == 429  # the 11th request from this address in 10 minutes


# Opening the link ----------------------------------------------------------------

def test_opening_the_link_only_shows_a_button_and_the_button_uses_it_once(desk):
    new_ticket(desk, "billing")
    ask(desk.public, "customer@example.com")
    path = sign_in_link(desk.db)
    # Link scanners open links before people do: that must not use the link.
    for _ in range(3):
        assert desk.public.get(path).status_code == 200
    assert logins(desk.db)[0]["used_at"] is None
    response = open_link(desk.public, path)
    assert response.status_code == 303 and response.headers["location"] == "/my-tickets?lang=en"
    assert logins(desk.db)[0]["used_at"]
    cookie = response.headers["set-cookie"]
    assert f"{CUSTOMER_COOKIE}=" in cookie and "HttpOnly" in cookie and "Path=/my-tickets" in cookie and "SameSite=lax" in cookie
    assert "Max-Age=604800" in cookie and "Secure" not in cookie
    # Used: the link now shows the sign-in form with the reason, and the button can't use it again.
    again = TestClient(desk.app).get(path)
    assert again.status_code == 404 and "This sign-in link doesn’t work." in again.text and 'name="email"' in again.text
    replay = TestClient(desk.app)
    replay.cookies.set(CONFIRM_COOKIE, "x", path="/my-tickets/open")
    assert replay.post(path, data={"confirm": "x"}, follow_redirects=False).status_code == 404


def test_the_button_needs_this_browsers_confirm_cookie(desk):
    new_ticket(desk, "billing")
    ask(desk.public, "customer@example.com")
    path = sign_in_link(desk.db)
    page = desk.public.get(path)
    confirm = form_value(page.text, "confirm")
    # Another site posting the form (the cookie is not sent cross-site) can't sign this browser in to someone else's tickets.
    other = TestClient(desk.app)
    refused = other.post(path, data={"confirm": confirm}, follow_redirects=False)
    assert refused.status_code == 403 and logins(desk.db)[0]["used_at"] is None
    assert CUSTOMER_COOKIE not in refused.headers.get("set-cookie", "")


def test_an_expired_link_does_not_work(desk):
    new_ticket(desk, "billing")
    ask(desk.public, "customer@example.com", "bn")
    path = sign_in_link(desk.db)
    page = desk.public.get(path)
    with desk.db.connect(write=True) as db:
        db.execute("UPDATE customer_logins SET expires_at = ?", (int(time.time()) - 1,))
    expired = desk.public.post(path, data={"confirm": form_value(page.text, "confirm"), "ui_language": "bn"}, follow_redirects=False)
    assert expired.status_code == 404 and COPY["bn"]["error_sign_in"] in expired.text
    assert desk.public.get(path).status_code == 404 and logins(desk.db)[0]["used_at"] is None


def test_the_reply_email_link_opens_that_ticket_and_works_until_it_expires(desk):
    reference = new_ticket(desk, "billing")
    reply(desk, reference, "Please try again now.")
    path = emails(desk.db, kind="reply")[0]["link_path"]
    for _ in range(2):
        client = TestClient(desk.app)
        response = open_link(client, path)
        assert response.status_code == 303 and response.headers["location"] == f"/my-tickets/{reference}?lang=en"
        assert "Please try again now." in client.get(response.headers["location"]).text


# Signed in -----------------------------------------------------------------------

def test_signed_in_customers_see_only_their_own_tickets(desk):
    first = new_ticket(desk, "billing", subject="Double charge")
    second = new_ticket(desk, "technical", email="CUSTOMER@example.com", subject="App crash")
    other = new_ticket(desk, "billing", email="someone@example.com", subject="Not yours")
    client = signed_in_client(desk)
    listing = client.get("/my-tickets").text
    assert "Signed in as <strong>CUSTOMER@example.com</strong>" in listing  # the address on the newest ticket
    assert listing.index(second) < listing.index(first) and "Double charge" in listing and "App crash" in listing
    assert other not in listing and "Not yours" not in listing
    assert client.get(f"/my-tickets/{other}").status_code == 404
    assert client.get("/my-tickets/HD-NOPE").status_code == 404
    with desk.db.connect(write=True) as db:
        db.execute("UPDATE customer_sessions SET expires_at = ?", (int(time.time()) - 1,))
    expired = client.get(f"/my-tickets/{first}", follow_redirects=False)
    assert expired.status_code == 303 and expired.headers["location"] == "/my-tickets?lang=en"


def test_customers_read_the_public_thread_and_answer_it(desk):
    reference = new_ticket(desk, "billing")
    reply(desk, reference, "Checking with the bank.", internal=True, action_id="note")
    reply(desk, reference, "Please send the receipt.", action_id="r1")
    client = signed_in_client(desk)
    page = client.get(f"/my-tickets/{reference}?lang=bn").text
    assert "Please send the receipt." in page and "Checking with the bank." not in page
    assert "Support agent" not in page and COPY["bn"]["agent"] in page and COPY["bn"]["my_all"] in page
    form = {"csrf": form_value(page, "csrf"), "action_id": form_value(page, "action_id"), "body": "Here it is.", "ui_language": "bn"}
    forged = client.post(f"/my-tickets/{reference}?lang=bn", data={**form, "csrf": "wrong"}, follow_redirects=False)
    assert forged.status_code == 403 and COPY["bn"]["error_reload"] in forged.text
    sent = client.post(f"/my-tickets/{reference}", data=form, follow_redirects=False)
    assert sent.status_code == 303 and sent.headers["location"] == f"/my-tickets/{reference}?lang=bn"
    assert client.post(f"/my-tickets/{reference}", data=form, follow_redirects=False).status_code == 303  # a double click adds nothing
    with desk.db.connect() as db:
        bodies = [row[0] for row in db.execute("SELECT body FROM messages WHERE ticket_id = ? AND author = 'customer'",
                                               (ticket_row(desk.db, reference)["id"],))]
    assert bodies == ["Please help with this.", "Here it is."]
    assert f"The customer replied on {reference}." in notifications(desk, "agent")
    empty = client.post(f"/my-tickets/{reference}", data={**form, "action_id": "another", "body": "  "}, follow_redirects=False)
    assert empty.status_code == 422 and COPY["bn"]["error_message"] in empty.text
    # Another address's ticket can't be answered, and a signed-out browser is sent to sign in.
    other = new_ticket(desk, "billing", email="someone@example.com")
    assert client.post(f"/my-tickets/{other}", data={**form, "action_id": "x"}, follow_redirects=False).status_code == 404
    stranger = TestClient(desk.app).post(f"/my-tickets/{reference}", data={**form, "action_id": "y"}, follow_redirects=False)
    assert stranger.status_code == 303 and stranger.headers["location"] == "/my-tickets?lang=bn"


def test_signing_out_ends_the_session(desk):
    new_ticket(desk, "billing")
    client = signed_in_client(desk)
    page = client.get("/my-tickets?lang=hi").text
    assert COPY["hi"]["my_sign_out"] in page
    assert client.post("/my-tickets/sign-out", data={"csrf": "wrong"}, follow_redirects=False).status_code == 403
    response = client.post("/my-tickets/sign-out", data={"csrf": form_value(page, "csrf"), "ui_language": "hi"}, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/my-tickets?lang=hi"
    with desk.db.connect() as db:
        assert db.execute("SELECT count(*) FROM customer_sessions").fetchone()[0] == 0
    assert 'name="email"' in client.get("/my-tickets").text


def test_session_cookie_is_secure_when_the_site_is_https(tmp_path, monkeypatch):
    secure = make_desk(tmp_path, monkeypatch, secure_cookies=True)
    with TestClient(secure.app, base_url="https://testserver") as client:
        new_ticket(secure, "billing")
        ask(client, "customer@example.com")
        response = open_link(client, sign_in_link(secure.db))
        assert "Secure" in response.headers["set-cookie"]


def test_sign_in_links_never_reach_the_logs(desk, caplog):
    assert safe_path("/my-tickets/open/secret-token") == "/my-tickets/open/..."
    assert safe_path("/my-tickets/HD-1234") == "/my-tickets/HD-1234"
    new_ticket(desk, "billing")
    ask(desk.public, "customer@example.com")
    path = sign_in_link(desk.db)
    token = path.split("/")[-1].split("?")[0]
    with caplog.at_level(logging.INFO, logger="helpdesk"):
        open_link(desk.public, path)
    assert any("path=/my-tickets/open/..." in record.getMessage() for record in caplog.records)
    assert not any(token in record.getMessage() for record in caplog.records)


# The support page ----------------------------------------------------------------

def test_support_page_has_my_tickets_and_the_device_list_in_the_page_language(desk):
    page = desk.public.get("/?lang=bn").text
    assert f'<a href="/my-tickets?lang=bn">{COPY["bn"]["my_tickets_link"]}</a>' in page
    shelf = re.search(r"<section class=\"device-tickets\"[^>]*>", page).group(0)
    for key, attribute in (("device_title", "title"), ("device_hint", "hint"), ("device_forget", "forget"), ("device_forgotten", "forgotten")):
        assert f'data-{attribute}="{COPY["bn"][key]}"' in shelf
    assert "data-device-tickets" in shelf and " hidden" in shelf
    assert COPY["bn"]["receipt_hint"] in page and COPY["bn"]["receipt_hint_mail"] not in page
    # The private ticket page hands its reference and subject to the script, escaped like any other text.
    response = desk.public.post("/tickets", data={"email": "c@example.com", "subject": "Refund <b>late</b>", "body": "Still waiting"})
    assert '<div hidden data-device-ticket data-reference="HD-' in response.text
    assert 'data-subject="Refund &lt;b&gt;late&lt;/b&gt;"' in response.text


def test_support_page_says_the_link_is_emailed_when_mail_is_on(tmp_path, monkeypatch):
    on = make_desk(tmp_path, monkeypatch, **MAIL_ON)
    with TestClient(on.app) as client:
        page = client.get("/?lang=hi").text
    assert COPY["hi"]["receipt_hint_mail"] in page and COPY["hi"]["receipt_hint"] not in page


def test_device_list_script_keeps_ten_private_links_and_builds_text_safely():
    source = (Path(__file__).resolve().parents[1] / "app" / "static" / "customer.js").read_text(encoding="utf-8")
    assert "localStorage" in source and "'deskline-tickets'" in source and "DEVICE_LIMIT = 10" in source
    assert "innerHTML" not in source and "textContent" in source and "PRIVATE_PATH" in source
