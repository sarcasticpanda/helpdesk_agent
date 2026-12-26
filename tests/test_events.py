import asyncio

import pytest

from app import events
from app import background
from app.background import job, run_jobs
from app.tickets import SettingsChange, append_message, renew_access_link, update_settings
from tests.test_teams import act, desk, new_ticket, person, run, staff_id  # noqa: F401  (desk is a fixture)


@pytest.fixture
def heard(monkeypatch):
    """Record every event emitted during the test, with the data it carried."""
    received = []
    monkeypatch.setattr(events, "LISTENERS", [])
    events.listen(lambda db, event, ticket_id, **data: received.append((event, ticket_id, data)))
    return received


def ticket_id(desk, reference):
    with desk.db.connect() as db:
        return db.execute("SELECT id FROM tickets WHERE reference = ?", (reference,)).fetchone()[0]


def test_new_tickets_emit_created_with_the_private_link_token_but_samples_do_not(desk, heard):
    reference = new_ticket(desk, "billing")
    assert [(event, data["source"]) for event, _, data in heard] == [("ticket.created", "web")]
    assert heard[0][1] == ticket_id(desk, reference) and len(heard[0][2]["token"]) > 30
    heard.clear()
    new_ticket(desk, "billing", source="sample", external_id="sample-1")
    assert heard == []


def test_public_messages_and_status_changes_emit_events_but_internal_notes_do_not(desk, heard):
    reference = new_ticket(desk, "billing")
    number = ticket_id(desk, reference)
    agent = person(desk.db, "agent")
    heard.clear()
    run(desk, lambda db: append_message(db, number, user_id=agent["id"], body="Internal only", internal=True, action_id="n1"))
    assert heard == []
    run(desk, lambda db: append_message(db, number, user_id=agent["id"], body="We are on it", internal=False, action_id="r1"))
    assert [(event, data["author"], data["body"]) for event, _, data in heard] == [("message.public", "agent", "We are on it")]
    heard.clear()
    with desk.db.connect() as db:
        row = db.execute("SELECT * FROM tickets WHERE id = ?", (number,)).fetchone()
    change = SettingsChange(row["queue"], "waiting", {key: row[key] for key in ("language", "script", "category", "urgency")}, "", "")
    act(desk, update_settings, agent, reference, change)
    assert [(event, data["previous"], data["status"]) for event, _, data in heard] == [("ticket.status_changed", "in_progress", "waiting")]
    heard.clear()
    run(desk, lambda db: append_message(db, number, user_id=None, body="Still broken", internal=False, action_id="c1"))
    assert [event for event, _, _ in heard] == ["ticket.status_changed", "message.public"]
    assert heard[0][2] == {"previous": "waiting", "status": "in_progress", "user_id": None}
    assert heard[1][2]["author"] == "customer"


def test_a_retried_action_emits_nothing_the_second_time(desk, heard):
    number = ticket_id(desk, new_ticket(desk, "billing"))
    heard.clear()
    for _ in range(2):
        run(desk, lambda db: append_message(db, number, user_id=None, body="Hello again", internal=False, action_id="same"))
    assert [event for event, _, _ in heard] == ["message.public"]


def test_renewing_the_customer_link_emits_the_new_token(desk, heard):
    reference = new_ticket(desk, "billing")
    heard.clear()
    token = act(desk, renew_access_link, person(desk.db, "agent"), reference)
    assert heard == [("ticket.link_renewed", ticket_id(desk, reference), {"token": token, "user_id": staff_id(desk, "agent")})]


def test_a_failing_listener_rolls_back_the_change_it_was_part_of(desk, monkeypatch):
    def broken(db, event, ticket_id, **data):
        raise RuntimeError("listener failed")
    monkeypatch.setattr(events, "LISTENERS", [broken])
    with pytest.raises(RuntimeError):
        new_ticket(desk, "billing")
    with desk.db.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 0


def test_the_job_loop_keeps_running_after_a_job_fails(monkeypatch):
    calls = []
    monkeypatch.setattr("app.background.JOBS", [])

    @job("broken")
    def broken(database, settings):
        calls.append("broken")
        raise RuntimeError("job failed")

    @job("working")
    def working(database, settings):
        calls.append("working")

    job("working")(working)  # registering again has no effect
    assert [name for name, _ in background.JOBS] == ["broken", "working"]

    async def two_rounds():
        task = asyncio.create_task(run_jobs(None, None, interval=0.01))
        while calls.count("working") < 2:
            await asyncio.sleep(0.01)
        task.cancel()

    asyncio.run(two_rounds())
    assert calls[:4] == ["broken", "working", "broken", "working"]
