from datetime import datetime, timezone

from app.sla import first_response_due, sla_text


def test_first_response_uses_urgency_and_inclusive_deadline():
    start = "2026-12-15T10:00:00+00:00"
    due = first_response_due(start, "urgent")
    assert due == "2026-12-15T10:15:00+00:00"
    assert sla_text(due, None, datetime.fromisoformat(start)) == "15m left"
    assert sla_text(due, due) == "Replied on time"
    assert sla_text(due, "2026-12-15T10:15:01+00:00") == "Replied late"
    assert sla_text(due, None, datetime.fromisoformat("2026-12-15T10:15:01+00:00")) == "1m overdue"


def test_sla_state_marks_risk_in_the_last_30_percent():
    from app.sla import sla_state
    created, due = "2026-01-01T10:00:00+00:00", "2026-01-01T11:00:00+00:00"
    at = lambda minute: datetime(2026, 1, 1, 10, minute, tzinfo=timezone.utc)
    assert sla_state(created, due, None, at(30)) == "on_track"
    assert sla_state(created, due, None, at(45)) == "at_risk"
    assert sla_state(created, due, None, datetime(2026, 1, 1, 11, 1, tzinfo=timezone.utc)) == "overdue"
    assert sla_state(created, due, "2026-01-01T10:20:00+00:00") == "met"
    assert sla_state(created, due, "2026-01-01T11:20:00+00:00") == "late"
