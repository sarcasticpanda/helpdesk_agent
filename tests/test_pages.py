"""Page-level checks for the routing, people, notifications, import, account, sign-in, error and customer pages."""

import json
import re
from pathlib import Path

import pytest

from app import teams
from app.customer_copy import COPY
from app.errors import Invalid
from app.intake import create_ticket, validated_submission
from app.routing import save_rule
from test_hardening import FixedClassifier, act, desk, new_ticket, signed_in, staff  # noqa: F401  (desk is a fixture)


TEMPLATES = Path(__file__).resolve().parents[1] / "app" / "templates"
OWNED_TEMPLATES = ("routing.html", "people.html", "notifications.html", "import.html", "account.html", "sign_in.html", "error.html",
                   "intake.html", "customer.html", "_language_picker.html", "_error.html")
NEW_CUSTOMER_KEYS = ("next_title", "next_link", "next_reply", "next_private", "link_title", "status")
SCRIPT = {"hi": re.compile("[\u0900-\u097f]"), "bn": re.compile("[\u0980-\u09ff]")}


def rule_count(database):
    with database.connect() as db:
        return db.execute("SELECT count(*) FROM routing_rules").fetchone()[0]


# Routing ------------------------------------------------------------------------

def test_routing_rule_without_a_destination_is_refused_with_a_linked_error(desk):
    app, database, _ = desk
    admin, csrf = signed_in(app, "admin")
    before = rule_count(database)
    response = admin.post("/staff/routing", data={"csrf": csrf, "action": "save", "rule_id": "0", "name": "Bangla billing",
                                                  "priority": "12", "language": "bn", "enabled": "on"})
    assert response.status_code == 422
    assert "Choose a destination queue." in response.text
    # The add-rule panel opens with the error inside it, the queue field points to it, and the typed name is kept.
    assert re.search(r'<details class="surface compact disclosure" id="new-rule"\s+open>', response.text)
    assert 'id="new-rule-error" role="alert" tabindex="-1" autofocus' in response.text
    assert re.search(r'<select name="queue" required aria-invalid="true" aria-describedby="new-rule-error">', response.text)
    assert 'value="Bangla billing"' in response.text
    assert rule_count(database) == before


def test_save_rule_needs_a_destination_queue(desk):
    _, database, _ = desk
    filters = dict.fromkeys(("language", "script", "category", "urgency"))
    with database.connect(write=True) as db, pytest.raises(Invalid) as refused:
        save_rule(db, None, "No team", 10, True, filters, "")
    assert refused.value.field == "queue"
    assert rule_count(database) == 0


def test_add_rule_form_stays_closed_until_asked_for(desk):
    app, _, _ = desk
    admin, _ = signed_in(app, "admin")
    closed = admin.get("/staff/routing").text
    assert re.search(r'id="new-rule"\s+>', closed) and 'href="#preview"' in closed
    assert re.search(r'id="new-rule"\s+open>', admin.get("/staff/routing?add=rule").text)


def test_share_rule_remove_button_names_what_it_removes(desk):
    app, _, _ = desk
    admin, csrf = signed_in(app, "admin")
    admin.post("/staff/routing", data={"csrf": csrf, "action": "share_save", "rule_id": "0", "category": "billing", "team": "account", "enabled": "on"})
    page = admin.get("/staff/routing").text
    assert ">Remove share rule</button>" in page and ">Remove</button>" not in page


# People -------------------------------------------------------------------------

def people_list(html):
    return re.search(r'<ul class="people-list">.*?</ul>\s*</section>', html, re.S).group(0)


def test_team_lead_sees_plain_rows_without_a_disclosure(desk):
    app, database, _ = desk
    lead, _ = signed_in(app, "security_lead")
    rows = people_list(lead.get("/staff/people").text)
    with database.connect() as db:
        everyone = db.execute("SELECT count(*) FROM staff").fetchone()[0]
    assert "<details" not in rows and "<summary" not in rows and "edit-hint" not in rows
    assert rows.count('class="person-row"') == everyone
    assert "Team lead: Security" in rows


def test_admin_rows_are_editable_and_use_the_same_role_words(desk):
    app, _, _ = desk
    admin, _ = signed_in(app, "admin")
    page = admin.get("/staff/people").text
    rows = people_list(page)
    assert rows.count('<details class="editable"') == 4 and 'class="person-row"' not in rows
    assert '<span class="tag">Team lead</span>' in page and '>Team lead</option>' in page and '>Lead<' not in page


def test_add_person_error_keeps_the_input_and_marks_the_username(desk):
    app, _, _ = desk
    admin, csrf = signed_in(app, "admin")
    response = admin.post("/staff/people", data={"csrf": csrf, "username": "agent", "display_name": "Second agent", "role": "agent",
                                                 "team_billing": "member"})
    assert response.status_code == 422 and 'id="add-error"' in response.text
    assert 'aria-invalid="true" aria-describedby="add-error username-hint"' in response.text
    assert 'value="Second agent"' in response.text and '<option value="member" selected>Member</option>' in response.text


def test_edit_person_error_opens_that_person_with_the_error_inside(desk):
    app, database, _ = desk
    admin, csrf = signed_in(app, "admin")
    agent_id = staff(database, "agent")["id"]
    response = admin.post(f"/staff/people/{agent_id}", data={"csrf": csrf, "display_name": "", "role": "agent", "active": "on"})
    assert response.status_code == 422
    person = re.search(rf'<li class="person" id="person-{agent_id}">.*?</li>', response.text, re.S).group(0)
    assert '<details class="editable" open>' in person and f'id="person-{agent_id}-error"' in person
    assert f'aria-invalid="true" aria-describedby="person-{agent_id}-error"' in person


# Notifications --------------------------------------------------------------------

def test_notifications_show_the_ticket_reference_subject_and_time(desk):
    app, database, _ = desk
    ticket = create_ticket(database, FixedClassifier("billing"), validated_submission("c@example.com", "मेरा भुगतान दो बार कटा", "कृपया पैसे वापस करें"))
    with database.connect() as db:
        ticket_id = db.execute("SELECT id FROM tickets WHERE reference = ?", (ticket.reference,)).fetchone()[0]
    act(database, teams.notify, [staff(database, "agent")["id"]], ticket_id, f"Please check {ticket.reference}.")
    agent, _ = signed_in(app, "agent")
    page = agent.get("/staff/notifications").text
    assert f'<a class="notification-ticket" href="/staff/tickets/{ticket.reference}">' in page
    assert '<span class="notification-subject" dir="auto" lang="hi">मेरा भुगतान दो बार कटा</span>' in page
    assert re.search(r'<li class="unread">.*?<span class="tag">New</span>', page, re.S)
    assert re.search(r'<time datetime="\d{4}-\d\d-\d\dT[^"]+">', page)


def test_empty_notifications_say_you_are_caught_up(desk):
    app, _, _ = desk
    admin, _ = signed_in(app, "admin")
    page = admin.get("/staff/notifications").text
    assert "You’re all caught up." in page and "Mark all as read" not in page


# Import ---------------------------------------------------------------------------

def test_import_results_list_row_result_ticket_team_and_link(desk):
    app, _, _ = desk
    admin, csrf = signed_in(app, "admin")
    rows = [{"message_id": "p-1", "from": "a@example.com", "subject": "Refund", "body": "Please refund my invoice"},
            {"message_id": "p-2", "from": "broken", "subject": "Hi", "body": "Help"}]
    page = admin.post("/staff/import", data={"csrf": csrf, "payload": json.dumps({"messages": rows})}).text
    assert "2 rows: 1 created, 1 with an error." in page
    assert '<span class="tag">Created</span>' in page and '<span class="tag urgent">Error</span>' in page
    assert re.search(r'<a href="/staff/tickets/HD-\w+">HD-\w+</a>', page)
    assert re.search(r'href="/customer/[\w-]+\?lang=\w+">Private customer link', page)


# Account and sign-in ----------------------------------------------------------------

def test_sign_in_error_is_linked_to_both_fields_and_keeps_the_username(desk):
    app, _, public = desk
    challenge = re.search(r'name="challenge" value="([\w-]+)"', public.get("/staff/sign-in").text).group(1)
    failed = public.post("/staff/sign-in", data={"challenge": challenge, "username": "agent", "password": "wrong"})
    assert failed.status_code == 422
    assert 'id="sign-in-error"' in failed.text and "autofocus" in failed.text
    assert failed.text.count('aria-invalid="true" aria-describedby="sign-in-error"') == 2
    assert 'value="agent"' in failed.text


def test_wrong_current_password_marks_that_field(desk):
    app, _, _ = desk
    agent, csrf = signed_in(app, "agent")
    page = agent.post("/staff/account", data={"csrf": csrf, "current": "nope", "new": "a-new-password-1", "confirm": "a-new-password-1"}).text
    assert re.search(r'name="current"[^>]*aria-invalid="true" aria-describedby="password-error"', page)


# Customer pages ---------------------------------------------------------------------

@pytest.mark.parametrize("language", ["en", "hi", "bn"])
def test_intake_shows_what_happens_next_in_the_chosen_language(desk, language):
    _, _, public = desk
    page = public.get(f"/?lang={language}").text
    copy = COPY[language]
    steps = re.search(r'<ol class="next-steps">(.*?)</ol>', page, re.S).group(1)
    assert steps.count("<li>") == 3
    for key in ("next_link", "next_reply", "next_private"):
        assert copy[key] in steps
    assert copy["next_title"] in page and f'<html lang="{language}">' in page


def test_intake_error_points_to_the_field(desk):
    _, _, public = desk
    failed = public.post("/tickets?lang=bn", data={"email": "nope", "subject": "x", "body": "y", "ui_language": "bn"})
    assert failed.status_code == 422 and COPY["bn"]["error_email"] in failed.text
    assert re.search(r'name="email"[^>]*aria-invalid="true" aria-describedby="intake-error"', failed.text)


def test_customer_thread_marks_the_subject_and_who_wrote_each_message(desk):
    _, database, public = desk
    receipt = create_ticket(database, FixedClassifier("billing"), validated_submission("c@example.com", "অ্যাপ খুলছে না", "সকাল থেকে বন্ধ"))
    page = public.get(f"/customer/{receipt.token}?lang=bn").text
    assert '<h1 class="customer-subject" dir="auto" lang="bn">অ্যাপ খুলছে না</h1>' in page
    assert COPY["bn"]["link_title"] in page and 'class="message customer"' in page and 'class="narrow customer-thread"' in page


def test_every_customer_text_exists_in_english_hindi_and_bangla():
    keys = set().union(*(copy.keys() for copy in COPY.values()))
    for language in ("en", "hi", "bn"):
        missing = [key for key in keys if not COPY[language].get(key, "").strip()]
        assert not missing, (language, missing)
        dashes = [key for key, text in COPY[language].items() if "\u2013" in text or "\u2014" in text]
        assert not dashes, (language, dashes)
    for language in ("hi", "bn"):
        for key in NEW_CUSTOMER_KEYS:
            assert SCRIPT[language].search(COPY[language][key]), (language, key)


@pytest.mark.parametrize("name", OWNED_TEMPLATES)
def test_page_templates_have_no_dashes_or_inline_styles_and_use_local_times(name):
    source = (TEMPLATES / name).read_text(encoding="utf-8")
    assert "\u2013" not in source and "\u2014" not in source
    assert "style=" not in source and "<script>" not in source
    assert "timestamp(" not in source


def test_stylesheet_blocks_are_closed_and_free_of_merge_leftovers():
    # A lost closing brace nests every later rule inside the block above it, so those rules
    # only apply on phones (this happened once when three style blocks were merged).
    source = (TEMPLATES.parent / "static" / "main.css").read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    code = re.sub(r"'[^'\n]*'|\"[^\"\n]*\"", "''", code)
    depth = 0
    for number, line in enumerate(code.splitlines(), 1):
        if line.strip() and not line.startswith((" ", "\t", "}")):
            # Rules written at the left edge are top-level rules, so no block may still be open there.
            assert depth == 0, f"the block before line {number} is never closed"
        depth += line.count("{") - line.count("}")
        assert depth >= 0, f"extra closing brace near line {number}"
    assert depth == 0, "a block in main.css is never closed"
    assert not re.search(r"^(<<<<<<<|=======|>>>>>>>)", source, re.M)


@pytest.mark.parametrize("name", sorted(path.name for path in TEMPLATES.glob("*.html")))
def test_every_template_has_no_dashes_inline_styles_or_inline_scripts(name):
    source = (TEMPLATES / name).read_text(encoding="utf-8")
    assert "\u2013" not in source and "\u2014" not in source
    assert "style=" not in source and not re.search(r"<script(?![^>]*\bsrc=)", source)
