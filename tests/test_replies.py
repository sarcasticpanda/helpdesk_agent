"""Saved replies: the starter set, admin-only changes, validation, and the choices a ticket gets."""

import re

import pytest

from app.display import WRITING_FORMS
from app.drafts import unusable_reason
from app.errors import Forbidden, Invalid, NotFound
from app.replies import FORM_LABELS, clean_reply, delete_reply, list_replies, replies_for_ticket, reply_text, save_reply
from test_hardening import desk, new_ticket, signed_in, staff  # noqa: F401  (desk is a fixture)


STARTER_TOPICS = [None, "billing", "account", "security", "technical"]
HINGLISH = "Aapki request mil gayi hai. Hamari team ise check karke yahin reply karegi."
BANGLISH = "Apnar request amra peyechi. Amader team bishoyta dekhe ekhanei uttor debe."


def all_replies(database):
    with database.connect() as db:
        return list_replies(db)


def ticket_row(database, reference, **labels):
    """The ticket, after setting its language, script, or category for the test."""
    with database.connect(write=True) as db:
        for column, value in labels.items():
            db.execute(f"UPDATE tickets SET {column} = ? WHERE reference = ?", (value, reference))
        return db.execute("SELECT * FROM tickets WHERE reference = ?", (reference,)).fetchone()


def add(database, actor="admin", **fields):
    values = {"title": "Team reply", "body": BANGLISH, "language": "bn", "script": "latin", "category": None, "team": None, **fields}
    with database.connect(write=True) as db:
        return save_reply(db, staff(database, actor), None, values)


def history(database):
    with database.connect() as db:
        return [tuple(row) for row in db.execute("SELECT event, detail FROM audit_events WHERE ticket_id IS NULL ORDER BY id")]


def test_every_install_gets_25_starter_replies_across_the_five_writing_forms(desk):
    _, database, _ = desk
    replies = all_replies(database)
    assert len(replies) == 25 and set(FORM_LABELS) == set(WRITING_FORMS)
    for form in WRITING_FORMS:
        group = [reply for reply in replies if (reply["language"], reply["script"]) == form]
        assert sorted(reply["category"] or "" for reply in group) == sorted(topic or "" for topic in STARTER_TOPICS)
        assert {reply["title"] for reply in group} == {reply["title"] for reply in replies if reply["language"] == "en"}
    for reply in replies:
        body = reply["body"]
        assert reply["team"] is None and reply["created_by"] is None
        assert len(body) <= 600 and "\u2013" not in body and "\u2014" not in body and "{" not in body
        # The same checks an admin's reply gets, so a starter reply is never filed under the wrong script.
        assert clean_reply(reply)["body"] == body
        # The checks a model draft gets: no loops, the right script, Hinglish without Bangla words and
        # Banglish without Hindi ones, and neither of them plain English.
        assert unusable_reason(body, reply["language"], reply["script"]) == ""


def test_admin_adds_edits_and_removes_a_reply(desk):
    app, database, _ = desk
    admin, csrf = signed_in(app, "admin")
    form = {"csrf": csrf, "title": "Refund status", "body": HINGLISH, "writing_form": "hi-latin", "category": "billing", "team": "billing"}
    added = admin.post("/staff/replies", data=form, follow_redirects=False)
    assert added.status_code == 303 and added.headers["location"].startswith("/staff/replies?saved=added&at=")
    reply_id = int(added.headers["location"].rsplit("-", 1)[1])
    assert added.headers["location"] == f"/staff/replies?saved=added&at={reply_id}#reply-{reply_id}"
    page = admin.get(added.headers["location"]).text
    # The notice sits in the reply the page scrolls to, and takes focus there.
    assert re.search(rf'<li id="reply-{reply_id}">\s*<p class="notice" role="status" tabindex="-1" autofocus>Saved reply added.</p>', page)
    assert page.count("Saved reply added.") == 1 and "Refund status" in page

    form.update(title="Refund status check", team="")
    updated = admin.post(f"/staff/replies/{reply_id}", data=form, follow_redirects=False)
    assert updated.status_code == 303 and updated.headers["location"] == f"/staff/replies?saved=updated&at={reply_id}#reply-{reply_id}"
    saved = next(reply for reply in all_replies(database) if reply["id"] == reply_id)
    assert (saved["title"], saved["team"], saved["category"], saved["created_by"]) == ("Refund status check", None, "billing", staff(database, "admin")["id"])

    removed = admin.post(f"/staff/replies/{reply_id}/delete", data={"csrf": csrf}, follow_redirects=False)
    assert removed.status_code == 303 and "Saved reply removed." in admin.get(removed.headers["location"]).text
    assert all(reply["id"] != reply_id for reply in all_replies(database))
    assert history(database)[-3:] == [
        ("Saved reply added", "Refund status (Hinglish)"),
        ("Saved reply updated", "Refund status check (Hinglish)"),
        ("Saved reply removed", "Refund status check (Hinglish)"),
    ]


def test_agents_read_the_list_but_cannot_change_it(desk):
    app, database, _ = desk
    agent, csrf = signed_in(app, "agent")
    page = agent.get("/staff/replies")
    assert page.status_code == 200 and "Secure a hacked account" in page.text and "Bangla (Bengali script)" in page.text
    assert '<a href="/staff/replies" aria-current="page">' in page.text and '<span>Replies</span></a>' in page.text
    # Hindi and Bangla bodies carry their language, so browsers pick the right font and screen readers the right voice.
    assert 'class="reply-preview" aria-hidden="true" dir="auto" lang="bn"' in page.text and 'dir="auto" lang="hi"' in page.text
    assert 'id="new-reply"' not in page.text and 'action="/staff/replies' not in page.text and 'name="body"' not in page.text
    before = all_replies(database)
    form = {"csrf": csrf, "title": "Agent reply", "body": HINGLISH, "writing_form": "hi-latin"}
    for path in ("/staff/replies", f"/staff/replies/{before[0]['id']}", f"/staff/replies/{before[0]['id']}/delete"):
        response = agent.post(path, data=form)
        assert response.status_code == 403 and "Only admins can add, edit, or remove saved replies." in response.text
    assert all_replies(database) == before
    with database.connect(write=True) as db, pytest.raises(Forbidden):
        delete_reply(db, staff(database, "agent"), before[0]["id"])


def test_writes_need_the_form_token(desk):
    app, database, _ = desk
    admin, _ = signed_in(app, "admin")
    response = admin.post("/staff/replies", data={"csrf": "forged", "title": "X", "body": HINGLISH, "writing_form": "hi-latin"})
    assert response.status_code == 403 and len(all_replies(database)) == 25


@pytest.mark.parametrize(("fields", "message"), [
    ({"title": "   ", "body": "Kept body text for the customer."}, "Enter a title of 1 to 80 characters."),
    ({"title": "Long reply", "body": "Kept body text. " * 130}, "Keep the reply text to 2,000 characters or fewer. It has 2,079 now."),
    ({"title": "Kept title", "body": "Kept body text.", "writing_form": "hi-bengali"}, "Choose one of the five writing forms."),
    ({"title": "Kept title", "body": "Kept body text.", "writing_form": "hi-devanagari"}, "Hindi replies must be in Devanagari letters."),
    ({"title": "Kept title", "body": "আমরা দেখছি। हम देख रहे हैं।", "writing_form": "bn-bengali"}, "mixes Devanagari and Bengali letters"),
    ({"title": "Kept title", "body": "हम देख रहे हैं, कृपया रुकिए।", "writing_form": "hi-latin"}, "Hinglish replies must be in Latin letters (a to z)."),
    ({"title": "password reset steps", "body": "Kept body text."}, 'There is already a reply called "password reset steps" in English.'),
    ({"title": "Kept title", "body": "Kept body text.", "category": "refunds"}, "Choose a category from the list."),
    ({"title": "Kept title", "body": "Kept body text.", "team": "sales"}, "Choose a team from the list."),
])
def test_refused_new_reply_shows_the_error_and_keeps_what_was_typed(desk, fields, message):
    app, database, _ = desk
    admin, csrf = signed_in(app, "admin")
    response = admin.post("/staff/replies", data={"csrf": csrf, "writing_form": "en-latin", "category": "", "team": "", **fields})
    assert response.status_code == 422
    page = response.text.replace("&#34;", '"').replace("&#39;", "'")
    assert message in page and 'id="new-reply" open' in page
    assert fields["body"].strip()[:40] in page and (fields["title"].strip() or 'name="title" maxlength="80" value=""') in page
    assert len(all_replies(database)) == 25


def test_refused_edit_reopens_that_reply_with_the_typed_text(desk):
    app, database, _ = desk
    reply = all_replies(database)[0]
    admin, csrf = signed_in(app, "admin")
    response = admin.post(f"/staff/replies/{reply['id']}", data={"csrf": csrf, "title": "", "body": "My edited text", "writing_form": "en-latin"})
    assert response.status_code == 422 and "Enter a title" in response.text
    entry = response.text.split(f'id="reply-{reply["id"]}"', 1)[1]
    assert entry.lstrip(">").lstrip().startswith("<details open") and "My edited text" in entry.split("</li>", 1)[0]
    assert all_replies(database)[0] == reply


@pytest.mark.parametrize("path", ["/staff/replies/99999999999999999999999", "/staff/replies/424242/delete", "/staff/replies/abc"])
def test_unknown_reply_ids_get_a_not_found_page(desk, path):
    app, _, _ = desk
    admin, csrf = signed_in(app, "admin")
    response = admin.post(path, data={"csrf": csrf, "title": "X", "body": "Text", "writing_form": "en-latin"})
    assert response.status_code == 404 and response.headers["content-type"].startswith("text/html")


def test_ticket_gets_its_own_writing_form_first_then_its_category(desk):
    _, database, _ = desk
    agent = staff(database, "agent")
    banglish_billing = ticket_row(database, new_ticket(database, "billing"), language="bn", script="latin")
    with database.connect() as db:
        offered = replies_for_ticket(db, agent, banglish_billing)
    assert len(offered) == 25
    assert set(offered[0]) == {"id", "title", "body", "language", "script", "category", "team", "writing_form", "matches"}
    assert [(reply["writing_form"], reply["matches"]) for reply in offered[:5]] == [("Banglish", True)] * 5
    assert [reply["category"] for reply in offered[:2]] == ["billing", None]
    # Then Bangla in its own script, then the other forms in their usual order.
    assert [reply["writing_form"] for reply in offered[5::5]] == ["Bangla", "English", "Hindi", "Hinglish"]
    assert not any(reply["matches"] for reply in offered[5:])

    mixed_hindi = ticket_row(database, new_ticket(database, "security"), language="hi", script="mixed")
    uncertain = ticket_row(database, new_ticket(database, "other"), language=None, script="unknown")
    with database.connect() as db:
        mixed, unknown = replies_for_ticket(db, agent, mixed_hindi), replies_for_ticket(db, agent, uncertain)
    assert mixed[0]["writing_form"] == "Hindi" and mixed[0]["category"] == "security" and mixed[0]["matches"]
    assert unknown[0]["writing_form"] == "English" and not any(reply["matches"] for reply in unknown)


def test_team_replies_are_only_offered_to_that_team_and_admins(desk):
    app, database, _ = desk
    secret = add(database, title="Escalated to the security team", team="security", category="security")
    ticket = ticket_row(database, new_ticket(database, "security"), language="bn", script="latin")
    for username, sees in (("account_agent", False), ("security_lead", True), ("admin", True)):
        with database.connect() as db:
            offered = replies_for_ticket(db, staff(database, username), ticket)
        assert (secret in [reply["id"] for reply in offered]) is sees
        if sees:
            assert offered[0]["id"] == secret  # same writing form and category, and its title sorts before the starter
        client, _ = signed_in(app, username)
        assert ("Escalated to the security team" in client.get("/staff/replies").text) is sees


def test_reply_text_refuses_another_teams_reply(desk):
    _, database, _ = desk
    secret = add(database, title="Security team only", team="security")
    starter = all_replies(database)[0]
    with database.connect() as db:
        assert reply_text(db, staff(database, "security_lead"), secret) == BANGLISH
        assert reply_text(db, staff(database, "admin"), secret) == BANGLISH
        assert reply_text(db, staff(database, "account_agent"), starter["id"]) == starter["body"]
        for reply_id in (secret, 424242, 2 ** 70):
            with pytest.raises(NotFound):
                reply_text(db, staff(database, "account_agent"), reply_id)


def test_saved_text_is_cleaned_and_titles_stay_unique_per_writing_form(desk):
    _, database, _ = desk
    reply_id = add(database, title="  Order   update  ", body="\u202eApnar order er khobor amra dekhchi.\r\nAmader team janabe.\x00  ")
    saved = next(reply for reply in all_replies(database) if reply["id"] == reply_id)
    assert saved["title"] == "Order update" and saved["body"] == "Apnar order er khobor amra dekhchi.\nAmader team janabe."
    # The same title is fine in another writing form, but not twice in one.
    add(database, title="Order update", language="hi", script="latin", body=HINGLISH)
    with pytest.raises(Invalid, match="in Banglish"):
        add(database, title="ORDER UPDATE")
    with database.connect(write=True) as db:
        save_reply(db, staff(database, "admin"), reply_id, {**saved, "body": BANGLISH})  # keeping its own title is fine
