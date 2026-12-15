from datetime import datetime

from app.sla import first_response_due, sla_text


def test_first_response_uses_urgency_and_inclusive_deadline():
    start = "2026-12-15T10:00:00+00:00"
    due = first_response_due(start, "urgent")
    assert due == "2026-12-15T10:15:00+00:00"
    assert sla_text(due, None, datetime.fromisoformat(start)) == "15m left"
    assert sla_text(due, due) == "Replied on time"
    assert sla_text(due, "2026-12-15T10:15:01+00:00") == "Replied late"
    assert sla_text(due, None, datetime.fromisoformat("2026-12-15T10:15:01+00:00")) == "1m overdue"
