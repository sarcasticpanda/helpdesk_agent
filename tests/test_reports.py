"""The reports page and its CSV export: who sees what, date checks, the export file, and the numbers."""

import csv
import io
import re
from datetime import datetime, timedelta, timezone

import pytest
from markupsafe import escape

from app.intake import create_ticket, validated_submission
from app.reports import CSV_HEADER, duration_text, percent, spreadsheet_safe, summarize, tickets_csv
from test_hardening import FixedClassifier, desk, new_ticket, signed_in  # noqa: F401  (desk is a fixture)


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def at(minutes: int) -> str:
    return (NOW + timedelta(minutes=minutes)).isoformat()


def metric(html: str, title: str) -> str | None:
    """The big number on a headline card."""
    match = re.search(rf"<h2>{re.escape(title)}</h2>\s*<p class=\"metric\">([^<]+)</p>", html)
    return match.group(1) if match else None


def shape(database, reference, **fields):
    with database.connect(write=True) as db:
        db.execute(f"UPDATE tickets SET {', '.join(f'{key} = ?' for key in fields)} WHERE reference = ?", (*fields.values(), reference))


def review(database, reference, expected, reason="Checked the route", username="agent", minutes=0):
    with database.connect(write=True) as db:
        db.execute(
            "INSERT INTO routing_reviews(ticket_id, user_id, expected_queue, reason, created_at) "
            "SELECT t.id, s.id, ?, ?, ? FROM tickets t, staff s WHERE t.reference = ? AND s.username = ?",
            (expected, reason, at(minutes), reference, username),
        )


def share(database, reference, team):
    with database.connect(write=True) as db:
        db.execute("INSERT INTO ticket_shares(ticket_id, team, reason, created_at) SELECT id, ?, 'Please check', ? FROM tickets WHERE reference = ?",
                   (team, at(0), reference))


def csv_rows(response) -> list[dict]:
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert tuple(rows[0]) == CSV_HEADER
    return [dict(zip(CSV_HEADER, row)) for row in rows[1:]]


@pytest.fixture
def known(desk):
    """Seven tickets with known timings and reviews. NOW is 2026-12-20 12:00 UTC."""
    app, database, _ = desk
    tickets = {}

    def add(name, routed_as, **fields):
        tickets[name] = new_ticket(database, routed_as)
        shape(database, tickets[name], **fields)

    # Replied after 30 minutes, inside the 4 hour Normal target.
    add("met", "billing", language="hi", script="latin", created_at=at(-240), due_at=at(0), first_reply_at=at(-210), status="in_progress")
    # High: replied after 90 minutes against a 60 minute target.
    add("late", "billing", language="bn", script="bengali", urgency="high", created_at=at(-180), due_at=at(-120), first_reply_at=at(-90),
        status="in_progress")
    # Urgent with no reply, 45 minutes past its 15 minute target.
    add("overdue", "technical", language="hi", script="devanagari", urgency="urgent", created_at=at(-60), due_at=at(-45))
    add("on_track", "technical", created_at=at(-30), due_at=at(210))
    # Closed the day before without a reply: neither met nor missed.
    add("closed", "account", created_at=at(-1440), due_at=at(-1200), status="resolved")
    # Started in Triage and was sorted to Billing, replied after 60 minutes.
    add("sorted", "billing", initial_queue="triage", created_at=at(-120), due_at=at(120), first_reply_at=at(-60), status="in_progress")
    add("waiting", "billing", initial_queue="triage", queue="triage", language=None, script="unknown", category=None, urgency=None,
        created_at=at(-10), due_at=at(230))

    review(database, tickets["met"], "billing")
    review(database, tickets["late"], "account", reason="Refund needs the account owner", username="security_lead")
    review(database, tickets["overdue"], "technical")
    review(database, tickets["on_track"], "general", minutes=-5)
    review(database, tickets["on_track"], "technical")  # a later review overrules the first
    review(database, tickets["sorted"], "billing")
    return app, database, tickets


# Numbers --------------------------------------------------------------------

def test_headline_numbers_on_a_known_set(known):
    _, database, tickets = known
    with database.connect() as db:
        result = summarize(db, None, None, now=NOW)

    assert (result["received"], result["open"], result["overdue"]) == (7, 6, 1)
    response = result["response"]
    # Met: "met" and "sorted". Missed: "late" (replied late) and "overdue". "closed" and the on-track ones are undecided.
    assert (response["met"], response["decided"], response["met_pct"]) == (2, 4, 50)
    assert response["replied"] == 3 and response["median"] == 60 and duration_text(response["median"]) == "1 h"

    # Triage is left out: 4 reviewed, 3 correct (the latest review on "on_track" counts).
    assert result["accuracy"] == {"reviewed": 4, "correct": 3, "pct": 75}
    assert (result["triage_started"], result["triage_sorted"]) == (2, 1)
    assert [row["reference"] for row in result["corrections"]] == [tickets["late"]]
    correction = result["corrections"][0]
    assert (correction["initial_queue"], correction["reviewed_queue"], correction["reviewer"]) == ("billing", "account", "Security lead")


def test_breakdowns_on_a_known_set(known):
    _, database, _ = known
    with database.connect() as db:
        result = summarize(db, None, None, now=NOW)

    forms = {bar["label"]: (bar["count"], bar["width"]) for bar in result["by_form"]}
    assert forms == {"English": (3, "100.0"), "Hindi": (1, "33.3"), "Hinglish": (1, "33.3"), "Bangla": (1, "33.3"),
                     "Banglish": (0, "0.0"), "Mixed or uncertain": (1, "33.3")}
    assert result["categories"] == ["Billing", "Technical", "Security incident", "Account", "Other", "Uncertain"]
    assert result["matrix"]["totals"] == [3, 2, 0, 1, 0, 1] and result["matrix"]["total"] == 7
    english = next(row for row in result["matrix"]["rows"] if row["label"] == "English")
    assert [cell["count"] for cell in english["cells"]] == [1, 1, 0, 1, 0, 0] and english["total"] == 3

    accuracy = {row["label"]: (row["reviewed"], row["correct"], row["pct"]) for row in result["accuracy_by_form"]}
    assert accuracy["Bangla"] == (1, 0, 0) and accuracy["Hinglish"] == (1, 1, 100) and accuracy["Banglish"] == (0, 0, None)

    teams = {team["key"]: team for team in result["teams"]}
    assert list(teams) == ["triage", "security", "billing", "technical", "account", "general"]
    billing = teams["billing"]
    assert (billing["received"], billing["open"], billing["overdue"], billing["response"]["met_pct"]) == (3, 3, 0, 67)
    assert (teams["technical"]["overdue"], teams["technical"]["response"]["met_pct"]) == (1, 0)
    assert teams["account"]["response"]["met_pct"] is None and not any(team["shared_only"] for team in teams.values())

    urgency = {row["label"]: row for row in result["by_urgency"]}
    assert list(urgency) == ["Urgent", "High", "Normal", "Not set"]
    assert [urgency[name]["target"] for name in urgency] == [15, 60, 240, 240]
    assert urgency["Normal"]["response"]["median"] == 45 and urgency["Normal"]["response"]["met_pct"] == 100
    assert urgency["Urgent"]["response"]["met_pct"] == 0 and urgency["Not set"]["response"]["decided"] == 0


def test_the_date_range_is_inclusive_by_created_day(known):
    _, database, _ = known
    with database.connect() as db:
        assert summarize(db, "2026-12-20", "2026-12-20", now=NOW)["received"] == 6
        assert summarize(db, None, "2026-12-19", now=NOW)["received"] == 1
        assert summarize(db, "2026-12-21", None, now=NOW)["received"] == 0


def test_the_page_shows_the_known_numbers(known, monkeypatch):
    app, _, tickets = known
    monkeypatch.setattr("app.reports.utc_now", lambda: NOW)
    admin, _ = signed_in(app, "admin")
    page = admin.get("/staff/reports").text
    expected = {"Tickets received": "7", "Open now": "6", "Overdue now": "1", "First-response target met": "50%",
                "Median first response": "1 h", "Routing accuracy": "75%", "Sorted out of Triage": "1"}
    assert {title: metric(page, title) for title in expected} == expected
    assert "You are an admin, so these numbers cover all tickets." in page
    assert f'href="/staff/tickets/{tickets["late"]}"' in page and "Refund needs the account owner" in page
    assert f'href="/staff/tickets/{tickets["sorted"]}"' not in page  # sorting out of Triage is not a correction
    assert '<rect width="100.0%"' in page and 'href="/staff/reports.csv"' in page
    # The page must work under the Content-Security-Policy and follow the writing rules.
    assert "style=" not in page and "<script>" not in page
    assert "\u2014" not in page and "\u2013" not in page


def test_empty_results_say_so_instead_of_showing_zero_percent(desk):
    app, _, _ = desk
    admin, _ = signed_in(app, "admin")
    page = admin.get("/staff/reports").text
    assert metric(page, "Tickets received") == "0"
    assert metric(page, "First-response target met") is None and metric(page, "Routing accuracy") is None
    assert page.count('<p class="metric-empty">No replies yet</p>') == 2
    assert '<p class="metric-empty">No reviews yet</p>' in page and "None started in Triage" in page
    assert not re.search(r"(?<![\d.])0%", page) and "nan" not in page.lower()


def test_number_formats():
    assert [percent(*pair) for pair in ((2, 3), (199, 200), (1, 300), (0, 5), (0, 0))] == [67, 99, 1, 0, None]
    assert [percent(part, 8) for part in (1, 3, 5)] == [13, 38, 63]  # halves always round up
    assert [duration_text(value) for value in (None, 0.4, 2.5, 3.5, 45, 60, 65, 1500)] == [
        "", "under 1 min", "3 min", "4 min", "45 min", "1 h", "1 h 05 min", "25 h"]


def test_latest_corrections_come_first_and_stop_at_ten(desk):
    _, database, _ = desk
    references = [new_ticket(database, "billing") for _ in range(12)]
    for number, reference in enumerate(references):
        review(database, reference, "technical", minutes=-number)  # the first one saved is the newest
    with database.connect() as db:
        result = summarize(db, None, None, now=NOW)
    assert [row["reference"] for row in result["corrections"]] == references[:10]
    assert result["correction_count"] == 12 and result["accuracy"] == {"reviewed": 12, "correct": 0, "pct": 0}


# Scope ------------------------------------------------------------------------

def test_a_team_member_only_counts_tickets_they_can_open(desk):
    app, database, _ = desk
    security = [new_ticket(database, "security") for _ in range(2)]
    billing = [new_ticket(database, "billing") for _ in range(3)]
    review(database, security[0], "account", reason="Security sees this one")
    review(database, billing[1], "technical", reason="Billing only")

    lead, _ = signed_in(app, "security_lead")
    page = lead.get("/staff/reports").text
    assert metric(page, "Tickets received") == "2" and metric(page, "Open now") == "2"
    assert "These numbers cover only tickets you can open: tickets owned by the Security team" in page
    assert security[0] in page and billing[1] not in page and "Billing only" not in page
    assert "only tickets you can open</span>" not in page
    admin, _ = signed_in(app, "admin")
    assert metric(admin.get("/staff/reports").text, "Tickets received") == "5"

    # A ticket shared with Security counts for its members, and its team row says it is only part of that team's work.
    share(database, billing[0], "security")
    page = lead.get("/staff/reports").text
    assert metric(page, "Tickets received") == "3" and "only tickets you can open</span>" in page
    assert {row["reference"] for row in csv_rows(lead.get("/staff/reports.csv"))} == {*security, billing[0]}
    assert len(csv_rows(admin.get("/staff/reports.csv"))) == 5


def test_reports_need_a_signed_in_person(desk):
    _, _, public = desk
    for path in ("/staff/reports", "/staff/reports.csv"):
        response = public.get(path, follow_redirects=False)
        assert response.status_code == 303 and response.headers["location"] == "/staff/sign-in"


# Dates ------------------------------------------------------------------------

@pytest.mark.parametrize("query, message, fields", [
    ("start=2026-13-01", 'The start date "2026-13-01" is not a real date. Use the form YYYY-MM-DD, for example 2026-12-01.', ["start"]),
    ("end=2026-02-30", 'The end date "2026-02-30" is not a real date.', ["end"]),
    ("start=20261201", 'The start date "20261201" is not a real date.', ["start"]),  # other ISO forms Python accepts are refused
    ("start=bad&end=2026-13-45", 'The start date "bad" and the end date "2026-13-45" are not real dates.', ["start", "end"]),
    ("start=" + "9" * 30, "The start date is not a real date.", ["start"]),  # too long to repeat back
    ("start=2026-12-20&end=2026-12-01", "The start date must be on or before the end date.", ["start", "end"]),
])
def test_invalid_dates_show_the_error_next_to_the_filter(desk, query, message, fields):
    app, _, _ = desk
    agent, _ = signed_in(app, "agent")
    for path in ("/staff/reports", "/staff/reports.csv"):
        response = agent.get(f"{path}?{query}")
        assert response.status_code == 422 and response.headers["content-type"].startswith("text/html")
        assert '<p class="notice error" role="alert" id="date-error" tabindex="-1" autofocus>' + str(escape(message)) in response.text
        assert 'action="/staff/reports"' in response.text and "Dates are in UTC." in response.text  # the reports page, not the error page
        for field in ("start", "end"):
            marked = re.search(rf'name="{field}" value="[^"]*" aria-invalid="true" aria-describedby="date-error"', response.text)
            assert bool(marked) == (field in fields)
        assert "Download CSV" not in response.text and "Fix the dates above to see the report." in response.text


def test_a_single_day_is_a_valid_range(desk):
    app, _, _ = desk
    agent, _ = signed_in(app, "agent")
    page = agent.get("/staff/reports?start=2026-12-20&end=2026-12-20")
    assert page.status_code == 200 and "Created on 2026-12-20" in page.text
    assert 'href="/staff/reports.csv?start=2026-12-20&amp;end=2026-12-20"' in page.text


# CSV ----------------------------------------------------------------------------

def test_csv_export_is_excel_friendly_and_safe(desk):
    app, database, _ = desk
    formula = create_ticket(database, FixedClassifier("billing"), validated_submission("c@example.com", '=HYPERLINK("http://x.test","Open")', "Help")).reference
    bangla = create_ticket(database, FixedClassifier("billing"), validated_submission("c@example.com", "আমার টাকা কেটে নেওয়া হয়েছে", "সাহায্য করুন")).reference
    plain = new_ticket(database, "technical")
    # Excel set to a semicolon separator (common in Europe) would split an unquoted cell here and run "=1+1".
    semicolon = create_ticket(database, FixedClassifier("billing"), validated_submission("c@example.com", "refund;=1+1 payment failed", "Help")).reference
    admin, _ = signed_in(app, "admin")

    response = admin.get("/staff/reports.csv")
    assert response.status_code == 200 and response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == 'attachment; filename="deskline-tickets-all-all.csv"'
    assert response.content.startswith(b"\xef\xbb\xbf" + b'"reference","subject","created_at",')
    assert '"refund;=1+1 payment failed"' in response.content.decode("utf-8")  # every cell is quoted
    rows = {row["reference"]: row for row in csv_rows(response)}
    assert set(rows) == {formula, bangla, plain, semicolon}
    assert rows[formula]["subject"] == "'=HYPERLINK(\"http://x.test\",\"Open\")"
    assert rows[bangla]["subject"] == "আমার টাকা কেটে নেওয়া হয়েছে"
    assert rows[plain] | {"reference": "", "created_at": ""} == {
        "reference": "", "subject": "A technical issue", "created_at": "", "team": "Technical", "first_team": "Technical",
        "language": "English", "script": "Latin", "writing_form": "English", "category": "Technical", "urgency": "Normal",
        "status": "Open", "first_reply_at": "", "first_response_minutes": "", "first_response_result": "on track", "assignee": "",
    }
    assert rows[plain]["created_at"].endswith("+00:00")

    dated = admin.get("/staff/reports.csv?start=2020-01-01&end=2020-01-31")
    assert dated.headers["content-disposition"] == 'attachment; filename="deskline-tickets-2020-01-01-2020-01-31.csv"'
    assert csv_rows(dated) == []


def test_csv_results_and_minutes_on_a_known_set(known):
    _, database, tickets = known
    with database.connect() as db:
        text, count = tickets_csv(db, None, None, now=NOW)
    rows = {row[0]: row for row in csv.reader(io.StringIO(text.lstrip("\ufeff")))}
    result = {name: (rows[reference][12], rows[reference][13]) for name, reference in tickets.items()}
    assert count == 7 and result == {
        "met": ("30.0", "met"), "late": ("90.0", "late"), "overdue": ("", "overdue"), "on_track": ("", "on track"),
        "closed": ("", "closed without a reply"), "sorted": ("60.0", "met"), "waiting": ("", "on track"),
    }
    assert rows[tickets["sorted"]][3:5] == ["Billing", "Triage"]
    assert rows[tickets["waiting"]][5:9] == ["Uncertain", "Uncertain", "Mixed or uncertain", "Uncertain"]


@pytest.mark.parametrize("value", ["=1+1", "+1", "-1", "@SUM(A1)", "\tcmd", "\rcmd"])
def test_cells_that_could_run_as_formulas_get_an_apostrophe(value):
    assert spreadsheet_safe(value) == "'" + value


def test_ordinary_cells_are_unchanged():
    assert [spreadsheet_safe(value) for value in ("Hello", "HD-1", 12.5, None, "a=b")] == ["Hello", "HD-1", "12.5", "", "a=b"]
