"""Regression tests for the fixes from the 1.1.0 agent QA: people page, navigation, error pages, due soon, ticket page."""

import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import teams
from app.errors import Forbidden, Invalid
from app.intake import create_ticket, validated_submission
from app.people import create_person, set_membership, update_person
from app.sla import sla_state, utc_now
from test_teams import FixedClassifier, Staff, act, desk, new_ticket, person, run, staff_id, web_incident  # noqa: F401  (desk is a fixture)


def section(page, element_id):
    """The markup from the element with this id to the next element with an id of the same kind."""
    start = page.index(f'id="{element_id}"')
    kind, own = element_id.split("-", 1)
    # The next element of the same kind, skipping ids inside this one such as "team-billing-name".
    following = re.search(rf'id="{kind}-(?!{re.escape(own)}[-"])', page[start + 1:])
    return page[start:start + 1 + following.start()] if following else page[start:]


# People and teams ----------------------------------------------------------------

def test_a_failed_person_edit_keeps_the_teams_role_and_active_box_that_were_typed(desk):
    account_id = staff_id(desk, "account_agent")
    owner = Staff(desk.app, "admin")
    response = owner.post(f"/staff/people/{account_id}", {"display_name": "", "role": "agent", "team_billing": "lead", "team_account": ""})
    assert response.status_code == 422 and "Enter a display name of 1 to 60 characters." in response.text
    form = section(response.text, f"person-{account_id}")
    assert re.search(r'<details class="editable" open>', form)
    assert re.search(r'name="team_billing">.*?<option value="lead" selected>', form)
    assert re.search(r'name="team_account"><option value="">Not in team</option><option value="lead" >', form)
    assert 'name="active" checked' not in form  # the box was unchecked when the form was sent
    assert person(desk.db, "account_agent")["teams"] == {"account": "member"}  # nothing was saved


def test_leads_cannot_add_or_remove_admins(desk):
    owner = person(desk.db, "admin")
    run(desk, create_person, owner, "second_admin", "Second admin", "admin", {})
    second_id = staff_id(desk, "second_admin")
    lead = Staff(desk.app, "security_lead")

    card = section(lead.get("/staff/people").text, "team-security")
    assert "Account agent</option>" in card and "Second admin</option>" not in card and "Administrator</option>" not in card
    assert lead.post("/staff/teams/security", {"user_id": str(second_id), "role": "member"}).status_code == 403
    with pytest.raises(Forbidden, match="Only admins can add an admin"):
        run(desk, set_membership, person(desk.db, "security_lead"), "security", second_id, "member")

    run(desk, set_membership, owner, "security", second_id, "member")
    roster = lead.get("/staff/people").text
    assert 'aria-label="Remove Second admin from Security"' not in roster
    assert lead.post("/staff/teams/security", {"user_id": str(second_id), "role": ""}).status_code == 403
    assert person(desk.db, "second_admin")["teams"] == {"security": "member"}
    assert 'aria-label="Remove Second admin from Security"' in Staff(desk.app, "admin").get("/staff/people").text


def test_deactivating_takes_people_out_of_teams_and_they_stay_out_until_reactivated(desk):
    owner = person(desk.db, "admin")
    account_id = staff_id(desk, "account_agent")
    run(desk, update_person, owner, account_id, "Account agent", "agent", False, {"account": "member"})
    assert person(desk.db, "account_agent")["teams"] == {}
    with pytest.raises(Invalid, match="Reactivate this person"):
        run(desk, update_person, owner, account_id, "Account agent", "agent", False, {"billing": "member"})
    with pytest.raises(Invalid, match="Reactivate this person"):
        run(desk, set_membership, owner, "billing", account_id, "member")
    page = Staff(desk.app, "admin").get("/staff/people").text
    assert "No team while inactive" in section(page, f"person-{account_id}")
    # Reactivating with teams works in one save.
    run(desk, update_person, owner, account_id, "Account agent", "agent", True, {"billing": "member"})
    assert person(desk.db, "account_agent")["teams"] == {"billing": "member"}


def test_a_team_change_shows_its_notice_in_that_teams_card(desk):
    owner = Staff(desk.app, "admin")
    added = owner.post("/staff/teams/billing", {"user_id": str(staff_id(desk, "account_agent")), "role": "member"})
    assert added.status_code == 303 and added.headers["location"] == "/staff/people?saved=team&team=billing#team-billing"
    page = owner.get(added.headers["location"]).text
    assert page.count('role="status" tabindex="-1" autofocus') == 1
    assert '<p class="notice" role="status" tabindex="-1" autofocus>Team membership updated.' in section(page, "team-billing")
    # A team name that isn't real falls back to the notice at the top.
    crafted = owner.get("/staff/people?saved=team&team=nope").text
    assert crafted.count("Team membership updated.") == 1 and "Team membership updated." not in section(crafted, "team-billing")


def test_a_temporary_password_shows_no_links_it_cannot_open(desk, monkeypatch):
    monkeypatch.setattr("app.people._temporary_password", lambda: "temporary-pass-0001")
    Staff(desk.app, "admin").post("/staff/people", {"username": "new.person", "display_name": "New person", "role": "agent"})
    newcomer = Staff(desk.app, "new.person", "temporary-pass-0001")
    account = newcomer.get("/staff/account").text
    assert 'class="nav-links"' not in account and "Sign out" in account
    newcomer.post("/staff/account", {"current": "temporary-pass-0001", "new": "a-brand-new-password", "confirm": "a-brand-new-password"})
    assert 'class="nav-links"' in newcomer.get("/staff/account").text


# Navigation and error pages ------------------------------------------------------

def test_sign_in_page_offers_the_support_form_instead_of_itself(desk):
    page = desk.public.get("/staff/sign-in").text
    assert '<a class="nav-button" href="/">Request support</a>' in page and ">Staff sign-in</a>" not in page
    # Customer pages keep a quiet staff link.
    assert 'class="nav-button quiet-link" href="/staff/sign-in"' in desk.public.get("/").text


def test_error_pages_point_each_visitor_somewhere_they_can_go(desk):
    signed_out = desk.public.get("/staff/no-such-page")
    assert signed_out.status_code == 404 and 'href="/staff/sign-in"' in signed_out.text and "Back to sign-in" in signed_out.text
    signed_in = Staff(desk.app, "agent").get("/staff/no-such-page")
    assert signed_in.status_code == 404 and "Back to queues" in signed_in.text
    public = desk.public.get("/no-such-page")
    assert public.status_code == 404 and "Go to support" in public.text


def test_too_many_fields_on_a_customer_form_is_explained_in_the_customers_language(desk):
    fields = {f"extra_{number}": "x" for number in range(8)}
    response = desk.public.post("/tickets?lang=hi", data={"email": "c@example.com", "subject": "Hi", "body": "Hi", **fields})
    assert response.status_code == 400
    assert "इस फ़ॉर्म से उम्मीद से ज़्यादा जानकारी आई।" in response.text and "Too many fields" not in response.text


# Queues --------------------------------------------------------------------------

def test_due_soon_uses_the_same_last_30_percent_rule_as_the_amber_rows(desk):
    now = utc_now()
    windows = {  # (minutes since created, minutes left): a 240-minute target with 40 left is due soon; 50 left of 60 isn't.
        "due_soon_normal": (200, 40), "early_high": (10, 50), "early_urgent": (5, 10), "due_soon_urgent": (14, 1), "overdue": (300, -60),
    }
    references = {}
    for name, (age, left) in windows.items():
        reference = new_ticket(desk, "billing", email=f"{name}@example.com")
        with desk.db.connect(write=True) as db:
            db.execute("UPDATE tickets SET created_at = ?, due_at = ? WHERE reference = ?",
                       ((now - timedelta(minutes=age)).isoformat(), (now + timedelta(minutes=left)).isoformat(), reference))
        references[name] = reference
        created, due = now - timedelta(minutes=age), now + timedelta(minutes=left)
        expected = "overdue" if left < 0 else "at_risk" if name.startswith("due_soon") else "on_track"
        assert sla_state(created.isoformat(), due.isoformat(), None, now) == expected

    admin = Staff(desk.app, "admin")
    listed = admin.get("/staff/queues?sla=due_soon").text
    for name, reference in references.items():
        assert (f'href="/staff/tickets/{reference}"' in listed) == name.startswith("due_soon"), name
    overdue = admin.get("/staff/queues?sla=overdue").text
    assert f'href="/staff/tickets/{references["overdue"]}"' in overdue


# Ticket and customer pages -------------------------------------------------------

def test_shared_viewers_see_who_has_the_ticket_but_no_ownership_controls_and_a_link_to_decide(desk):
    reference = web_incident(desk)
    lead = person(desk.db, "security_lead")
    act(desk, teams.request_approval, lead, reference, "account", "Please confirm the login email change.")
    page = Staff(desk.app, "account_agent").get(f"/staff/tickets/{reference}").text
    assert 'id="owner-heading"' not in page and "Take this ticket" not in page and "Transfer to another team" not in page
    assert "<dt>Assignee</dt><dd>Unassigned</dd>" in page  # who has it stays in the fact bar
    assert '<a href="#teams-heading">Decide the approval</a>' in page
    assert 'id="link-heading"' not in page  # only the owning team can replace the customer link

    owner_page = Staff(desk.app, "security_lead").get(f"/staff/tickets/{reference}").text
    assert 'id="owner-heading"' in owner_page and 'id="link-heading"' in owner_page


def test_the_customer_page_drops_the_we_got_it_note_once_an_agent_answers(desk):
    created = create_ticket(desk.db, FixedClassifier("billing"), validated_submission("c@example.com", "Charged twice", "Card charged twice."))
    customer = TestClient(desk.app)
    first = customer.get(f"/customer/{created.token}").text
    assert 'class="lead-note"' in first
    assert re.search(r'<p class="muted small ticket-number">.*?<span class="tag status-tag">', first)

    agent = Staff(desk.app, "agent")
    reply = {"body": "We have refunded the second charge.", "visibility": "public", "action_id": "reply-1"}
    assert agent.post(f"/staff/tickets/{created.reference}/reply", reply).status_code == 303
    answered = customer.get(f"/customer/{created.token}").text
    assert 'class="lead-note"' not in answered and "We have refunded the second charge." in answered


# Found by the final code review and tester agents ----------------------------------

def test_parallel_wrong_passwords_cannot_get_past_the_limit(desk):
    """Every attempt counts before the slow password check, so a burst can't all read a count under the limit."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    clients = []
    for _ in range(16):
        client = TestClient(desk.app)
        clients.append((client, re.search(r'name="challenge" value="([\w-]+)"', client.get("/staff/sign-in").text).group(1)))
    start = Barrier(len(clients))

    def guess(pair):
        client, challenge = pair
        start.wait()
        return client.post("/staff/sign-in", data={"challenge": challenge, "username": "account_agent", "password": "a wrong guess"},
                           follow_redirects=False).status_code

    with ThreadPoolExecutor(len(clients)) as pool:
        codes = list(pool.map(guess, clients))
    assert codes.count(422) == 10 and codes.count(429) == 6


def test_a_failed_edit_does_not_fill_the_add_person_form(desk):
    account_id = staff_id(desk, "account_agent")
    page = Staff(desk.app, "admin").post(f"/staff/people/{account_id}", {"display_name": "", "role": "agent", "team_billing": "lead"}).text
    add_form = page[page.index('id="add-person"'):]
    assert 'name="display_name" maxlength="60" value=""' in add_form and '<option value="lead" selected>' not in add_form


def test_a_garbled_reply_id_in_the_address_is_ignored(desk):
    page = Staff(desk.app, "admin").get("/staff/replies?saved=added&at=abc")
    assert page.status_code == 200 and page.text.count("Saved reply added.") == 1


def test_an_oversized_field_is_explained_in_the_customers_language(desk):
    response = desk.public.post("/tickets?lang=bn", data={"email": "c@example.com", "subject": "Hi", "body": "x" * 1_100_000})
    assert response.status_code == 400 and "Field exceeded" not in response.text
    assert "এই ফর্ম থেকে প্রত্যাশার চেয়ে বেশি তথ্য এসেছে।" in response.text
