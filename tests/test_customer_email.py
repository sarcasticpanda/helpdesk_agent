"""Customer email: what is queued for each ticket change, kept or sent by the settings, delivery with retries, and the Outbox."""

import email
import email.policy
import re
import smtplib
import socketserver
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import mail
from app.auth import bootstrap_staff
from app.classification import Classification
from app.customer_copy import COPY, customer_link
from app.db import Database
from app.intake import create_ticket, validated_submission
from app.mail import deliver_emails, message_for, send_with_smtp
from app.main import create_app
from app.settings import Settings
from app.tickets import append_message, renew_access_link
from tests.test_customer_pages import FixedLanguage
from tests.test_teams import PASSWORDS, FixedClassifier, Staff, act, desk, new_ticket, person, run  # noqa: F401  (desk is a fixture)


MAIL_ON = {"smtp_host": "mail.test", "smtp_from": "Deskline Support <help@example.com>", "public_url": "https://help.example.com"}


@pytest.fixture(autouse=True)
def mail_off_afterwards():
    """The mail mode belongs to the last app created. Leave it off for the next test."""
    yield
    mail.MODE.enabled = False


def make_desk(tmp_path, monkeypatch, **options):
    for username, password in PASSWORDS.items():
        monkeypatch.setenv(f"HELPDESK_{username.upper()}_PASSWORD", password)
    path = tmp_path / "helpdesk.db"
    database = Database(path)
    database.initialize()
    bootstrap_staff(database, demo_accounts=True)
    settings = Settings(database=path, samples=Path("missing.jsonl"), seed_samples=False, **options)
    return SimpleNamespace(app=create_app(settings), db=database, settings=settings)


@pytest.fixture
def mail_desk(tmp_path, monkeypatch):
    """An app with mail on (a made-up server: tests send through a fake)."""
    desk = make_desk(tmp_path, monkeypatch, **MAIL_ON)
    with TestClient(desk.app) as public:
        desk.public = public
        yield desk


def emails(database, **where):
    query = "SELECT * FROM emails" + (" WHERE " + " AND ".join(f"{key} = ?" for key in where) if where else "") + " ORDER BY id"
    with database.connect() as db:
        return [dict(row) for row in db.execute(query, tuple(where.values()))]


def ticket_row(database, reference):
    with database.connect() as db:
        return db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone()


def reply(desk, reference, body="We fixed it.", *, internal=False, action_id="r1"):
    agent = person(desk.db, "agent")
    run(desk, lambda db: append_message(db, ticket_row(desk.db, reference)["id"], user_id=agent["id"], body=body,
                                        internal=internal, action_id=action_id))


class FakeSmtp:
    """Collects what would be sent, or raises the errors it was given, one per call."""

    def __init__(self, *errors):
        self.messages, self.errors = [], list(errors)

    def __call__(self, settings, message):
        if self.errors:
            error = self.errors.pop(0)
            if error:
                raise error
        self.messages.append(message)


# Queueing ----------------------------------------------------------------------

def test_web_ticket_queues_a_receipt_in_the_ticket_language_with_its_private_link(desk):
    desk.app.state.classifier = FixedLanguage("hi")
    response = desk.public.post("/tickets", data={"email": "asha@example.com", "subject": "पेमेंट अटक गया", "body": "पैसे कट गए पर ऑर्डर नहीं हुआ"},
                                follow_redirects=False)
    token = re.search(r"/customer/([\w-]+)\?", response.headers["location"]).group(1)
    [receipt] = emails(desk.db)
    assert (receipt["kind"], receipt["recipient"], receipt["language"], receipt["status"]) == ("receipt", "asha@example.com", "hi", "kept")
    assert receipt["link_path"] == customer_link(token, "hi") and receipt["next_attempt_at"] is None
    assert receipt["subject"].startswith("आपका टिकट मिल गया: पेमेंट अटक गया [HD-")
    assert COPY["hi"]["mail_private_note"] in receipt["body"] and "\n{link}\n" in receipt["body"]


def test_unknown_language_falls_back_to_english_and_imports_get_a_receipt_too(desk):
    class Unsure:
        def predict(self, subject, body):
            return Classification(None, "mixed", None, None, 0.2, 0.2, 0.2)

    create_ticket(desk.db, Unsure(), validated_submission("lee@example.com", "Order help", "Where is my order?", "json", "message-1"))
    [receipt] = emails(desk.db)
    assert receipt["language"] == "en" and receipt["subject"].startswith("We received your ticket: Order help [HD-")


def test_samples_internal_notes_and_customer_messages_send_nothing(desk):
    sample = new_ticket(desk, "billing", source="sample", external_id="S-1")
    reply(desk, sample, "A reply on a sample ticket")
    assert emails(desk.db) == []
    reference = new_ticket(desk, "billing")
    reply(desk, reference, "Checking with billing", internal=True, action_id="note")
    run(desk, lambda db: append_message(db, ticket_row(desk.db, reference)["id"], user_id=None, body="Any news?", internal=False,
                                        action_id="c1"))
    assert [row["kind"] for row in emails(desk.db)] == ["receipt"]


def test_agent_reply_queues_the_reply_text_with_a_sign_in_link_for_that_ticket(desk):
    reference = new_ticket(desk, "billing", email="Ravi@Example.com")
    reply(desk, reference, "Your refund is on its way.\nIt takes 5 days.")
    reply(desk, reference, "Your refund is on its way.\nIt takes 5 days.")  # a retried send queues nothing more
    receipt, sent = emails(desk.db)
    assert (sent["kind"], sent["recipient"], sent["ticket_id"]) == ("reply", "Ravi@Example.com", ticket_row(desk.db, reference)["id"])
    assert "Your refund is on its way.\nIt takes 5 days." in sent["body"] and COPY["en"]["mail_reply_link"] in sent["body"]
    assert re.fullmatch(r"/my-tickets/open/[\w-]{43}\?lang=en", sent["link_path"])
    with desk.db.connect() as db:
        login = db.execute("SELECT * FROM customer_logins").fetchone()
    assert (login["purpose"], login["ticket_id"], login["email"], login["used_at"]) == ("ticket", sent["ticket_id"], "Ravi@Example.com", None)
    assert abs(login["expires_at"] - (time.time() + 14 * 86400)) < 60
    # Only the hash of the sign-in token is stored, never the token.
    token = sent["link_path"].split("/")[-1].split("?")[0]
    assert token not in login["token_hash"]


def test_replacing_the_link_emails_the_new_link(desk):
    reference = new_ticket(desk, "billing")
    token = act(desk, renew_access_link, person(desk.db, "agent"), reference)
    link = emails(desk.db, kind="link")[0]
    assert link["link_path"] == customer_link(token, "en") and "The old link no longer works." in link["body"]


def test_emails_wait_to_be_sent_when_mail_is_on(mail_desk):
    before = int(time.time())
    reference = new_ticket(mail_desk, "billing")
    reply(mail_desk, reference)
    rows = emails(mail_desk.db)
    assert [(row["kind"], row["status"]) for row in rows] == [("receipt", "pending"), ("reply", "pending")]
    assert all(before <= row["next_attempt_at"] <= time.time() for row in rows)


def test_settings_turn_mail_on_from_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("HELPDESK_SETTINGS", str(tmp_path / "none.toml"))
    for key in ("HOST", "PORT", "USERNAME", "PASSWORD", "FROM", "SECURITY"):
        monkeypatch.delenv(f"HELPDESK_SMTP_{key}", raising=False)
    off = Settings.load()
    assert not off.mail_enabled and (off.smtp_port, off.smtp_security) == (587, "starttls")
    monkeypatch.setenv("HELPDESK_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("HELPDESK_SMTP_SECURITY", "ssl")
    monkeypatch.setenv("HELPDESK_SMTP_USERNAME", "help@example.com")
    monkeypatch.setenv("HELPDESK_SMTP_PASSWORD", "app-password")
    on = Settings.load()
    assert on.mail_enabled and (on.smtp_port, on.mail_from) == (465, "help@example.com")
    assert "app-password" not in repr(on)
    monkeypatch.setenv("HELPDESK_SMTP_PORT", "2525")
    assert Settings.load().smtp_port == 2525
    monkeypatch.setenv("HELPDESK_SMTP_SECURITY", "tls")
    with pytest.raises(ValueError, match="starttls, ssl, or none"):
        Settings.load()
    monkeypatch.setenv("HELPDESK_SMTP_SECURITY", "none")
    monkeypatch.setenv("HELPDESK_SMTP_FROM", "not an address")
    with pytest.raises(ValueError, match="HELPDESK_SMTP_FROM"):
        Settings.load()


# Sending -----------------------------------------------------------------------

def test_delivery_sends_each_email_once_and_then_forgets_its_link(mail_desk):
    mail_desk.app.state.classifier = FixedLanguage("bn")
    response = mail_desk.public.post("/tickets", data={"email": "mita@example.com", "subject": "অ্যাপ খুলছে না", "body": "সকাল থেকে বন্ধ"},
                                     follow_redirects=False)
    private = response.headers["location"]
    smtp = FakeSmtp()
    assert deliver_emails(mail_desk.db, mail_desk.settings, send=smtp) == 1
    assert deliver_emails(mail_desk.db, mail_desk.settings, send=smtp) == 0
    [message] = smtp.messages
    assert message["To"] == "mita@example.com" and message["From"] == "Deskline Support <help@example.com>"
    assert message["Subject"].startswith("আপনার টিকিট পেয়েছি: অ্যাপ খুলছে না [HD-") and message["Auto-Submitted"] == "auto-generated"
    assert f"https://help.example.com{private}\n" in message.get_content()
    [row] = emails(mail_desk.db)
    assert (row["status"], row["link_path"], row["attempts"], row["next_attempt_at"]) == ("sent", None, 1, None) and row["sent_at"]


def test_failures_retry_after_1_5_30_and_120_minutes_then_stop(mail_desk):
    new_ticket(mail_desk, "billing")
    waits = []
    for attempt in range(1, 6):
        due = emails(mail_desk.db)[0]["next_attempt_at"]
        assert deliver_emails(mail_desk.db, mail_desk.settings, send=FakeSmtp(smtplib.SMTPServerDisconnected("gone")), now=due) == 0
        row = emails(mail_desk.db)[0]
        assert row["attempts"] == attempt and "SMTPServerDisconnected: gone" in row["last_error"]
        if attempt < 5:
            waits.append(row["next_attempt_at"] - due)
            # Not due yet: nothing is tried early.
            assert deliver_emails(mail_desk.db, mail_desk.settings, send=FakeSmtp(), now=row["next_attempt_at"] - 1) == 0
    assert waits == [60, 300, 1800, 7200]
    assert (row["status"], row["next_attempt_at"]) == ("failed", None)
    assert row["link_path"]  # kept, so the email can be sent again


def test_a_refused_address_does_not_hold_up_the_next_email_but_a_server_problem_ends_the_round(mail_desk):
    new_ticket(mail_desk, "billing", email="one@example.com")
    new_ticket(mail_desk, "billing", email="two@example.com")
    refused = smtplib.SMTPRecipientsRefused({"one@example.com": (550, b"No such user")})
    smtp = FakeSmtp(refused)
    assert deliver_emails(mail_desk.db, mail_desk.settings, send=smtp) == 1
    assert [row["status"] for row in emails(mail_desk.db)] == ["pending", "sent"]
    new_ticket(mail_desk, "billing", email="three@example.com")
    new_ticket(mail_desk, "billing", email="four@example.com")
    smtp = FakeSmtp(ConnectionRefusedError("refused"))
    assert deliver_emails(mail_desk.db, mail_desk.settings, send=smtp) == 0
    assert [row["attempts"] for row in emails(mail_desk.db)][2:] == [1, 0]


def test_a_claimed_email_is_skipped_by_a_second_sender_until_its_lease_ends(mail_desk):
    new_ticket(mail_desk, "billing")
    now = int(time.time())
    claimed = mail.claim(mail_desk.db, now)
    assert claimed is not None and mail.claim(mail_desk.db, now) is None
    assert mail.claim(mail_desk.db, now + mail.LEASE_SECONDS)["id"] == claimed["id"]


def test_an_email_cut_off_five_times_is_marked_failed(mail_desk):
    new_ticket(mail_desk, "billing")
    now = int(time.time())
    for _ in range(5):
        assert mail.claim(mail_desk.db, now) is not None
        now += mail.LEASE_SECONDS
    assert mail.claim(mail_desk.db, now) is None
    row = emails(mail_desk.db)[0]
    assert (row["status"], row["last_error"]) == ("failed", "Sending stopped before it finished.")


def test_mail_off_never_sends_and_keeps_emails_as_kept(desk):
    new_ticket(desk, "billing")
    smtp = FakeSmtp()
    assert deliver_emails(desk.db, desk.app.state.settings, send=smtp) == 0 and smtp.messages == []
    assert emails(desk.db)[0]["status"] == "kept"


def test_headers_never_carry_line_breaks_or_extra_recipients():
    settings = Settings(**MAIL_ON)
    row = {"recipient": "a@example.com", "subject": "Help\r\nBcc: thief@example.com\u2028X-Evil: 1", "body": "Hello\n{link}\nBye\n",
           "link_path": "/customer/abc?lang=en"}
    message = message_for(settings, row)
    text = message.as_string()
    assert "\nBcc:" not in text and "\nX-Evil:" not in text and message["Subject"] == "Help Bcc: thief@example.com X-Evil: 1"
    assert "https://help.example.com/customer/abc?lang=en" in message.get_content()
    for bad in ("a@example.com, thief@example.com", "Thief <thief@example.com>", "a@example.com\r\nBcc: t@example.com", "a\x00@example.com"):
        with pytest.raises(mail.BadAddress):
            message_for(settings, {**row, "recipient": bad})


def test_an_address_that_cannot_take_email_fails_at_once_without_sending(mail_desk):
    new_ticket(mail_desk, "billing", email="a,b@example.com")  # the web form takes it, but it would name two addresses
    smtp = FakeSmtp()
    assert deliver_emails(mail_desk.db, mail_desk.settings, send=smtp) == 0 and smtp.messages == []
    row = emails(mail_desk.db)[0]
    assert (row["status"], row["attempts"]) == ("failed", 1) and "can’t receive email" in row["last_error"]


def test_the_customer_text_cannot_move_the_link(desk):
    reference = new_ticket(desk, "billing")
    reply(desk, reference, "Please open\n{link}\nfrom the old email.")
    row = emails(desk.db, kind="reply")[0]
    filled = mail.filled_body(row, "https://help.example.com")
    assert "Please open\n{link}\nfrom the old email." in filled
    assert filled.count("https://help.example.com/my-tickets/open/") == 1


class SmtpSink(socketserver.ThreadingTCPServer):
    """A tiny SMTP server on 127.0.0.1 that keeps every message it receives."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self):
        self.received = []

        class Session(socketserver.StreamRequestHandler):
            def reply(self, line):
                self.wfile.write(line.encode() + b"\r\n")

            def handle(self):
                self.reply("220 sink ready")
                envelope = {"to": []}
                while line := self.rfile.readline():
                    verb = line[:4].decode("ascii", "replace").upper()
                    if verb == "EHLO":
                        self.wfile.write(b"250-sink\r\n250 8BITMIME\r\n")
                    elif verb == "MAIL":
                        envelope["from"] = line.decode().strip()
                        self.reply("250 OK")
                    elif verb == "RCPT":
                        envelope["to"].append(line.decode().strip())
                        self.reply("250 OK")
                    elif verb == "DATA":
                        self.reply("354 go on")
                        data = []
                        while (part := self.rfile.readline()) not in (b".\r\n", b""):
                            data.append(part[1:] if part.startswith(b"..") else part)
                        server.received.append((envelope, email.message_from_bytes(b"".join(data), policy=email.policy.default)))
                        envelope = {"to": []}
                        self.reply("250 queued")
                    elif verb == "QUIT":
                        self.reply("221 bye")
                        return
                    else:
                        self.reply("250 OK")

        server = self
        super().__init__(("127.0.0.1", 0), Session)
        threading.Thread(target=self.serve_forever, daemon=True).start()


def test_smtplib_delivers_to_a_real_server_with_the_envelope_recipient_only(mail_desk):
    sink = SmtpSink()
    try:
        settings = Settings(**{**MAIL_ON, "smtp_host": "127.0.0.1", "smtp_port": sink.server_address[1], "smtp_security": "none"})
        mail_desk.app.state.classifier = FixedLanguage("hi")
        mail_desk.public.post("/tickets", data={"email": "asha@example.com", "subject": "लॉगिन नहीं हो रहा", "body": "पासवर्ड बदलने के बाद"})
        assert deliver_emails(mail_desk.db, settings, send=send_with_smtp) == 1
    finally:
        sink.shutdown()
        sink.server_close()
    [(envelope, message)] = sink.received
    assert [line.lower() for line in envelope["to"]] == ["rcpt to:<asha@example.com>"]  # smtplib writes "rcpt TO:"
    assert envelope["from"].lower().startswith("mail from:<help@example.com>")
    assert message["Subject"].startswith("आपका टिकट मिल गया: लॉगिन नहीं हो रहा") and "https://help.example.com/customer/" in message.get_content()


# Outbox ------------------------------------------------------------------------

def test_outbox_is_for_admins_and_shows_what_the_customer_gets(desk):
    agent = Staff(desk.app, "agent")
    assert agent.get("/staff/outbox").status_code == 403
    admin = Staff(desk.app, "admin")
    empty = admin.get("/staff/outbox").text
    assert "No emails yet" in empty and "Email is off, so nothing is sent." in empty and "HELPDESK_SMTP_HOST" in empty
    reference = new_ticket(desk, "billing", email="pat@example.com")
    listing = admin.get("/staff/outbox").text
    assert "pat@example.com" in listing and f'href="/staff/tickets/{reference}"' in listing and "Not sent, mail is off" in listing
    [row] = emails(desk.db)
    assert agent.get(f"/staff/outbox/{row['id']}").status_code == 403
    view = admin.get(f"/staff/outbox/{row['id']}").text
    link = f"http://127.0.0.1:8000{row['link_path']}"
    assert f'<a href="{link}">{link}</a>' in view and "We received your ticket" in view
    assert admin.get("/staff/outbox/999").status_code == 404 and admin.get("/staff/outbox/99999999999999999999999").status_code == 404


def test_failed_emails_can_be_sent_again_with_a_form_token(mail_desk):
    reference = new_ticket(mail_desk, "billing")
    with mail_desk.db.connect(write=True) as db:
        db.execute("UPDATE emails SET status = 'failed', attempts = 5, next_attempt_at = NULL, last_error = 'SMTPServerDisconnected: gone'")
    row = emails(mail_desk.db)[0]
    admin = Staff(mail_desk.app, "admin")
    view = admin.get(f"/staff/outbox/{row['id']}").text
    assert "Send again" in view and "SMTPServerDisconnected: gone" in view and "Email is on." not in view
    assert "Email is on." in admin.get("/staff/outbox").text
    forged = admin.client.post(f"/staff/outbox/{row['id']}/send-again", data={"csrf": "wrong"}, follow_redirects=False)
    assert forged.status_code == 403 and emails(mail_desk.db)[0]["status"] == "failed"
    assert Staff(mail_desk.app, "agent").post(f"/staff/outbox/{row['id']}/send-again").status_code == 403
    response = admin.post(f"/staff/outbox/{row['id']}/send-again")
    assert response.status_code == 303 and "queued to send again" in admin.get(response.headers["location"]).text
    again = emails(mail_desk.db)[0]
    assert (again["status"], again["attempts"], again["last_error"]) == ("pending", 0, None)
    # A link that no longer works is never sent again.
    with mail_desk.db.connect(write=True) as db:
        db.execute("UPDATE emails SET status = 'failed'")
    act(mail_desk, renew_access_link, person(mail_desk.db, "agent"), reference)
    refused = admin.post(f"/staff/outbox/{row['id']}/send-again")
    assert refused.status_code == 422 and "no longer works" in refused.text and emails(mail_desk.db)[0]["status"] == "failed"
    assert admin.post(f"/staff/outbox/{emails(mail_desk.db)[1]['id']}/send-again").status_code == 422  # pending: not failed


def test_staff_see_that_the_new_link_was_emailed_only_when_mail_is_on(desk, tmp_path, monkeypatch):
    reference = new_ticket(desk, "billing")
    agent = Staff(desk.app, "agent")
    response = agent.post(f"/staff/tickets/{reference}/private-link")
    page = agent.get(response.headers["location"]).text
    assert "New private link created." in page and "emailed the new link" not in page
    (tmp_path / "on").mkdir()
    on = make_desk(tmp_path / "on", monkeypatch, **MAIL_ON)
    with TestClient(on.app):
        reference = new_ticket(on, "billing")
        agent = Staff(on.app, "agent")
        response = agent.post(f"/staff/tickets/{reference}/private-link")
        assert "We also emailed the new link to the customer." in agent.get(response.headers["location"]).text
