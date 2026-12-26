from datetime import datetime, timedelta, timezone


TARGETS = {"normal": 240, "high": 60, "urgent": 15}
# A first reply is "due soon" in the last 30% of its target. The queue cards count tickets with the same rule.
AT_RISK_SHARE = 0.3


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def first_response_due(created_at: str, urgency: str | None) -> str:
    opened = datetime.fromisoformat(created_at)
    return (opened + timedelta(minutes=TARGETS.get(urgency, TARGETS["normal"]))).isoformat()


def sla_text(due_at: str, first_reply_at: str | None, now: datetime | None = None, *, status: str | None = None) -> str:
    due = datetime.fromisoformat(due_at)
    if first_reply_at:
        return "Replied on time" if datetime.fromisoformat(first_reply_at) <= due else "Replied late"
    if status == "resolved":  # Closed without a public reply, for example spam or a duplicate: the clock stops.
        return "Closed without a reply"
    remaining = (due - (now or utc_now())).total_seconds()
    if remaining == 0:
        return "Due now"
    minutes = int((abs(remaining) + 59) // 60)
    hours, remainder = divmod(minutes, 60)
    text = f"{hours}h {remainder:02d}m" if hours else f"{remainder}m"
    return f"{text} overdue" if remaining < 0 else f"{text} left"


def sla_state(created_at: str, due_at: str, first_reply_at: str | None, now: datetime | None = None, *, status: str | None = None) -> str:
    """One of met, late, closed, overdue, at_risk, or on_track, for colour-coding the first-response target."""
    due = datetime.fromisoformat(due_at)
    if first_reply_at:
        return "met" if datetime.fromisoformat(first_reply_at) <= due else "late"
    if status == "resolved":
        return "closed"
    current = now or utc_now()
    if current >= due:
        return "overdue"
    window = (due - datetime.fromisoformat(created_at)).total_seconds()
    return "at_risk" if window and (due - current).total_seconds() <= AT_RISK_SHARE * window else "on_track"
