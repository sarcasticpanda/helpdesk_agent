"""The reports page and its CSV export.

Every number counts tickets created in the chosen date range (UTC days, both ends
included) that the viewer may open. Admins see every ticket. The numbers are
worked out in Python from one query, which is simple to check and fast enough for
a helpdesk of this size.
"""

import csv
import io
import math
import re
from collections import Counter
from datetime import date, datetime, timezone
from statistics import median

from .display import WRITING_FORMS
from .errors import Invalid
from .labels import CATEGORIES, LANGUAGES, QUEUES, SCRIPTS, STATUSES, URGENCIES
from .sla import TARGETS, sla_state, utc_now
from .teams import visible_condition


UNCERTAIN = "Uncertain"
OTHER_FORM = "Mixed or uncertain"
FORMS = (*WRITING_FORMS.values(), OTHER_FORM)
URGENCY_ORDER = ("urgent", "high", "normal")
# How the first-response target turned out for one ticket. "Decided" results count towards the met share.
RESULTS = {"met": "met", "late": "late", "overdue": "overdue", "at_risk": "on track", "on_track": "on track",
           "closed": "closed without a reply"}
DECIDED = ("met", "late", "overdue")
LATEST_CORRECTIONS = 10
ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
IN_RANGE = "(? IS NULL OR substr(t.created_at, 1, 10) >= ?) AND (? IS NULL OR substr(t.created_at, 1, 10) <= ?)"
STAFF_NAME = "COALESCE(NULLIF({0}.display_name, ''), {0}.username)"
# A cell that starts with one of these runs as a formula in Excel, LibreOffice and Google Sheets.
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
CSV_HEADER = (
    "reference", "subject", "created_at", "team", "first_team", "language", "script", "writing_form", "category",
    "urgency", "status", "first_reply_at", "first_response_minutes", "first_response_result", "assignee",
)


# Date range -------------------------------------------------------------------

class InvalidRange(Invalid):
    """A date filter the report can't use. ``fields`` names the inputs to mark as wrong."""

    def __init__(self, message: str, *fields: str):
        super().__init__(message)
        self.fields = fields


def _day(text: str) -> str | None:
    """``YYYY-MM-DD`` for a real date in exactly that form, otherwise None."""
    try:
        return date.fromisoformat(text).isoformat() if ISO_DAY.fullmatch(text) else None
    except ValueError:
        return None


def parse_range(start: str | None, end: str | None) -> tuple[str | None, str | None]:
    """Both dates as ``YYYY-MM-DD``, or None for an open end. Only that exact form is accepted."""
    days, wrong = {}, []
    for field, raw in (("start", start), ("end", end)):
        text = (raw or "").strip()
        days[field] = _day(text) if text else None
        if text and not days[field]:
            # A browser empties a date box that holds a bad value, so the message repeats what was typed.
            shown = f' "{text}"' if len(text) <= 20 and text.isprintable() else ""
            wrong.append((field, f"the {field} date{shown}"))
    if wrong:
        names = " and ".join(name for _, name in wrong)
        verb = "is not a real date" if len(wrong) == 1 else "are not real dates"
        raise InvalidRange(f"{names[0].upper()}{names[1:]} {verb}. Use the form YYYY-MM-DD, for example 2026-12-01.",
                           *(field for field, _ in wrong))
    if days["start"] and days["end"] and days["start"] > days["end"]:
        raise InvalidRange("The start date must be on or before the end date.", "start", "end")
    return days["start"], days["end"]


def range_text(start: str | None, end: str | None) -> str:
    if start and end:
        return f"Created {start} to {end}" if start != end else f"Created on {start}"
    if start:
        return f"Created on or after {start}"
    if end:
        return f"Created on or before {end}"
    return "All dates"


def scope_text(staff: dict) -> str:
    """One line that says whose tickets the numbers cover."""
    if staff["role"] == "admin":
        return "You are an admin, so these numbers cover all tickets."
    names = [QUEUES[team] for team in staff["teams"]]
    if not names:
        return "These numbers cover only tickets you can open. You are not in a team yet, so there are none."
    joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    teams, them = ("teams", "them") if len(names) > 1 else ("team", "it")
    return (f"These numbers cover only tickets you can open: tickets owned by the {joined} {teams}, "
            f"and tickets shared with your {teams} or sent to {them} for approval.")


# Number formats -----------------------------------------------------------------

def round_half_up(value: float) -> int:
    """Round halves up, so 12.5 and 37.5 both go up. Python's ``round`` sends halves to the even number."""
    return math.floor(value + 0.5)


def percent(part: int, whole: int) -> int | None:
    """A whole percentage, or None when there is nothing to divide.

    Rounding never shows 100% while something was missed, or 0% while something counted.
    """
    if not whole:
        return None
    value = round_half_up(100 * part / whole)
    if value == 100 and part < whole:
        return 99
    if value == 0 and part:
        return 1
    return value


def duration_text(minutes: float | None) -> str:
    """``45 min``, ``1 h``, ``1 h 05 min``, or ``under 1 min``. Empty when there is no value."""
    if minutes is None:
        return ""
    whole = round_half_up(minutes)
    if whole < 1:
        return "under 1 min"
    hours, rest = divmod(whole, 60)
    if not hours:
        return f"{rest} min"
    return f"{hours} h" if not rest else f"{hours} h {rest:02d} min"


def report_form(language: str | None, script: str | None) -> str:
    """The writing form the report groups by. Mixed scripts and unknown languages share one group."""
    return WRITING_FORMS.get((language, script), OTHER_FORM)


# Loading ------------------------------------------------------------------------

def _parse(value: str) -> datetime:
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def load_tickets(db, start: str | None, end: str | None, *, staff: dict | None = None, now: datetime | None = None) -> list[dict]:
    """Tickets in the date range that ``staff`` may open, with their first-response result and latest route review.

    ``staff=None`` counts every ticket, as for an admin. The routes always pass the signed-in person.
    """
    visible, visible_args = visible_condition(staff) if staff else ("1 = 1", ())
    rows = db.execute(
        "SELECT t.id, t.reference, t.subject, t.language, t.script, t.category, t.urgency, t.status, t.queue, t.initial_queue, "
        f"t.created_at, t.due_at, t.first_reply_at, {STAFF_NAME.format('a')} AS assignee, "
        f"r.id AS review_id, r.expected_queue AS reviewed_queue, r.reason AS review_reason, r.created_at AS reviewed_at, "
        f"{STAFF_NAME.format('rs')} AS reviewer "
        "FROM tickets t LEFT JOIN staff a ON a.id = t.assignee_id "
        # The latest review is the team's current judgement of the first route.
        "LEFT JOIN routing_reviews r ON r.id = (SELECT max(rr.id) FROM routing_reviews rr WHERE rr.ticket_id = t.id) "
        "LEFT JOIN staff rs ON rs.id = r.user_id "
        f"WHERE {IN_RANGE} AND {visible} ORDER BY t.created_at, t.id",
        (start, start, end, end, *visible_args),
    ).fetchall()
    current = now or utc_now()
    tickets = []
    for row in rows:
        ticket = dict(row)
        state = sla_state(ticket["created_at"], ticket["due_at"], ticket["first_reply_at"], current, status=ticket["status"])
        ticket["result"] = RESULTS[state]
        ticket["minutes"] = (
            (_parse(ticket["first_reply_at"]) - _parse(ticket["created_at"])).total_seconds() / 60 if ticket["first_reply_at"] else None
        )
        ticket["form"] = report_form(ticket["language"], ticket["script"])
        tickets.append(ticket)
    return tickets


# Summary ------------------------------------------------------------------------

def response_stats(tickets: list[dict]) -> dict:
    """Median first response and the share of decided tickets that met the target.

    A ticket is decided once it got a first reply, or passed its target without one.
    Tickets closed without a reply count as neither met nor missed.
    """
    minutes = [ticket["minutes"] for ticket in tickets if ticket["minutes"] is not None]
    met = sum(ticket["result"] == "met" for ticket in tickets)
    decided = sum(ticket["result"] in DECIDED for ticket in tickets)
    return {
        "replied": len(minutes), "median": median(minutes) if minutes else None,
        "met": met, "decided": decided, "met_pct": percent(met, decided),
    }


def _workload(tickets: list[dict]) -> dict:
    return {
        "received": len(tickets),
        "open": sum(ticket["status"] != "resolved" for ticket in tickets),
        "overdue": sum(ticket["result"] == "overdue" for ticket in tickets),
        "response": response_stats(tickets),
    }


def _bars(counts: Counter, keys: list, labels: dict) -> list[dict]:
    """Bar rows sized against the largest count. A non-zero count always shows at least a sliver."""
    largest = max(counts.values(), default=0)
    bars = []
    for key in keys:
        count = counts.get(key, 0)
        width = 100 * count / largest if largest else 0
        bars.append({"label": labels[key], "count": count, "width": f"{max(width, 1) if count else 0:.1f}"})
    return bars


def _heat(count: int, largest: int) -> int:
    """0 for an empty cell, then 1 to 3 by thirds of the largest cell."""
    return math.ceil(3 * count / largest) if count and largest else 0


def _matrix(tickets: list[dict], categories: list) -> dict:
    cells = Counter((ticket["form"], ticket["category"]) for ticket in tickets)
    largest = max(cells.values(), default=0)
    rows = [{
        "label": form,
        "cells": [{"count": cells[(form, category)], "heat": _heat(cells[(form, category)], largest)} for category in categories],
        "total": sum(cells[(form, category)] for category in categories),
    } for form in FORMS]
    return {"rows": rows, "totals": [sum(cells[(form, category)] for form in FORMS) for category in categories], "total": len(tickets)}


def _accuracy(reviewed: list[dict]) -> dict:
    correct = sum(ticket["reviewed_queue"] == ticket["initial_queue"] for ticket in reviewed)
    return {"reviewed": len(reviewed), "correct": correct, "pct": percent(correct, len(reviewed))}


def summarize(db, start: str | None, end: str | None, *, staff: dict | None = None, now: datetime | None = None) -> dict:
    """Everything the reports page shows. ``staff=None`` counts every ticket, as for an admin."""
    tickets = load_tickets(db, start, end, staff=staff, now=now)

    # Triage holds tickets the model was unsure about, so sorting them is not a routing mistake.
    reviewed = [ticket for ticket in tickets if ticket["reviewed_queue"] and ticket["initial_queue"] != "triage"]
    corrections = sorted(
        (ticket for ticket in reviewed if ticket["reviewed_queue"] != ticket["initial_queue"]),
        key=lambda ticket: (_parse(ticket["reviewed_at"]), ticket["review_id"]), reverse=True,
    )
    in_triage = [ticket for ticket in tickets if ticket["initial_queue"] == "triage"]

    category_labels = {**CATEGORIES, None: UNCERTAIN}
    categories = list(CATEGORIES) + ([None] if any(ticket["category"] is None for ticket in tickets) else [])

    member_of = set(staff["teams"]) if staff and staff["role"] != "admin" else None
    teams = []
    for team in QUEUES:
        owned = [ticket for ticket in tickets if ticket["queue"] == team]
        if member_of is None or team in member_of or owned:
            # Someone outside the team only sees the tickets it shared, which is not the team's whole load.
            teams.append({"key": team, "label": QUEUES[team], "shared_only": member_of is not None and team not in member_of, **_workload(owned)})

    urgencies = list(URGENCY_ORDER) + ([None] if any(ticket["urgency"] is None for ticket in tickets) else [])
    by_urgency = []
    for urgency in urgencies:
        group = [ticket for ticket in tickets if ticket["urgency"] == urgency]
        by_urgency.append({
            "label": URGENCIES.get(urgency, "Not set"), "target": TARGETS.get(urgency, TARGETS["normal"]),
            "count": len(group), "response": response_stats(group),
        })

    accuracy, totals = _accuracy(reviewed), _workload(tickets)
    return {
        **totals,
        "accuracy": accuracy,
        # Kept for older callers: reviewed and correct routes, not counting tickets that started in Triage.
        "reviewed": accuracy["reviewed"], "correct": accuracy["correct"],
        "triage_started": len(in_triage),
        "triage_sorted": sum(ticket["queue"] != "triage" for ticket in in_triage),
        "by_form": _bars(Counter(ticket["form"] for ticket in tickets), list(FORMS), {form: form for form in FORMS}),
        "by_category": _bars(Counter(ticket["category"] for ticket in tickets), categories, category_labels),
        "categories": [category_labels[category] for category in categories],
        "matrix": _matrix(tickets, categories),
        "accuracy_by_form": [{"label": form, **_accuracy([ticket for ticket in reviewed if ticket["form"] == form])} for form in FORMS],
        "corrections": corrections[:LATEST_CORRECTIONS],
        "correction_count": len(corrections),
        "teams": teams,
        "team_total": totals,
        "by_urgency": by_urgency,
    }


# CSV export ---------------------------------------------------------------------

def spreadsheet_safe(value) -> str:
    """Text a spreadsheet shows as written: a leading apostrophe stops formula injection."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(FORMULA_START) else text


def _utc_iso(value: str | None) -> str:
    return _parse(value).astimezone(timezone.utc).isoformat() if value else ""


def csv_filename(start: str | None, end: str | None) -> str:
    return f"deskline-tickets-{start or 'all'}-{end or 'all'}.csv"


def tickets_csv(db, start: str | None, end: str | None, *, staff: dict | None = None, now: datetime | None = None) -> tuple[str, int]:
    """The CSV text, starting with a byte order mark so Excel reads Hindi and Bangla as UTF-8, and its row count."""
    tickets = load_tickets(db, start, end, staff=staff, now=now)
    stream = io.StringIO()
    stream.write("\ufeff")
    writer = csv.writer(stream, quoting=csv.QUOTE_ALL)  # a ';' can't split a cell open
    writer.writerow(CSV_HEADER)
    for ticket in tickets:
        writer.writerow([spreadsheet_safe(value) for value in (
            ticket["reference"], ticket["subject"], _utc_iso(ticket["created_at"]),
            QUEUES.get(ticket["queue"], ticket["queue"]), QUEUES.get(ticket["initial_queue"], ticket["initial_queue"]),
            LANGUAGES.get(ticket["language"], UNCERTAIN), SCRIPTS.get(ticket["script"], UNCERTAIN), ticket["form"],
            CATEGORIES.get(ticket["category"], UNCERTAIN), URGENCIES.get(ticket["urgency"], UNCERTAIN),
            STATUSES.get(ticket["status"], ticket["status"]), _utc_iso(ticket["first_reply_at"]),
            f"{ticket['minutes']:.1f}" if ticket["minutes"] is not None else "", ticket["result"], ticket["assignee"] or "",
        )])
    return stream.getvalue(), len(tickets)
