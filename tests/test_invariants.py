"""Rules the database enforces by itself (migration 003), plus the migration runner.

Each test bypasses the application and writes SQL directly, so it proves the
database refuses the state even if a code path forgot to check.
"""

import itertools
import re
import sqlite3
import threading

import pytest

from app.auth import bootstrap_staff
from app.classification import Classification
from app.db import MIGRATIONS, Database, statements
from app.display import WRITING_FORMS
from app.intake import create_ticket, validated_submission
from app.labels import CATEGORIES, LANGUAGES, QUEUES, SCRIPTS


class FixedClassifier:
    def __init__(self, category):
        self.category = category

    def predict(self, subject, body):
        return Classification("en", "latin", self.category, "normal", 0.99, 0.99, 0.99)


@pytest.fixture
def db(tmp_path, monkeypatch):
    for name in ("admin", "agent", "security_lead", "account_agent"):
        monkeypatch.setenv(f"HELPDESK_{name.upper()}_PASSWORD", f"test-{name}-password")
    database = Database(tmp_path / "helpdesk.db")
    database.initialize()
    bootstrap_staff(database, demo_accounts=True)
    return database


def ticket_in(database, category):
    """A billing ticket lands in the billing queue; a security one in security."""
    reference = create_ticket(database, FixedClassifier(category), validated_submission("c@example.com", "Card charged twice", "My card was charged twice for one order.")).reference
    with database.connect() as conn:
        return conn.execute("SELECT id FROM tickets WHERE reference = ?", (reference,)).fetchone()[0]


def user(database, username):
    with database.connect() as conn:
        return conn.execute("SELECT id FROM staff WHERE username = ?", (username,)).fetchone()[0]


def write(database, sql, *args):
    with database.connect(write=True) as conn:
        conn.execute(sql, args)


def refused(database, sql, *args, rule):
    with pytest.raises(sqlite3.IntegrityError, match=rule):
        write(database, sql, *args)


def approval(database, ticket_id, team, requester="agent"):
    write(database, "INSERT INTO approvals(ticket_id, team, requested_by, request, created_at) VALUES (?, ?, ?, 'Check', '2026-01-01')",
          ticket_id, team, user(database, requester))
    with database.connect() as conn:
        return conn.execute("SELECT max(id) FROM approvals").fetchone()[0]


def test_team_keys_in_migrations_match_the_queue_vocabulary():
    sql = (MIGRATIONS / "002_teams.sql").read_text(encoding="utf-8")
    checks = re.findall(r"team IN \(([^)]*)\)", sql)
    assert checks, "002_teams.sql should constrain team keys"
    for check in checks:
        assert set(re.findall(r"'(\w+)'", check)) == set(QUEUES)


def test_saved_reply_checks_match_the_label_vocabulary():
    sql = (MIGRATIONS / "005_saved_replies.sql").read_text(encoding="utf-8")
    table = sql.split("CREATE TABLE saved_replies", 1)[1].split(");", 1)[0]

    def keys(column):
        check = re.search(rf"CHECK \({column} IN \(([^)]*)\)\)", table)
        assert check, f"005_saved_replies.sql should constrain {column}"
        return set(re.findall(r"'(\w+)'", check.group(1)))

    assert keys("language") == set(LANGUAGES)
    assert keys("script") == {script for _, script in WRITING_FORMS} and keys("script") <= set(SCRIPTS)
    assert keys("category") == set(CATEGORIES)
    assert keys("team") == set(QUEUES)


def test_saved_replies_accept_only_the_five_writing_forms(db):
    for language, script in itertools.product(LANGUAGES, SCRIPTS):
        insert = ("INSERT INTO saved_replies(title, body, language, script, created_at, updated_at) "
                  "VALUES (?, 'Text', ?, ?, '2026-01-01', '2026-01-01')")
        if (language, script) in WRITING_FORMS:
            write(db, insert, f"{language} {script}", language, script)
        else:
            refused(db, insert, f"{language} {script}", language, script, rule="CHECK")
    refused(db, "INSERT INTO saved_replies(title, body, language, script, team, created_at, updated_at) "
                "VALUES ('Sales', 'Text', 'en', 'latin', 'sales', '2026-01-01', '2026-01-01')", rule="CHECK")
    refused(db, "INSERT INTO saved_replies(title, body, language, script, created_at, updated_at) "
                "VALUES ('', 'Text', 'en', 'latin', '2026-01-01', '2026-01-01')", rule="CHECK")


def test_ticket_cannot_be_resolved_while_an_approval_is_pending(db):
    ticket = ticket_in(db, "billing")
    approval(db, ticket, "security")
    refused(db, "UPDATE tickets SET status = 'resolved' WHERE id = ?", ticket, rule="pending approval")
    write(db, "UPDATE tickets SET status = 'waiting' WHERE id = ?", ticket)


def test_assignee_must_be_an_active_member_of_the_owning_team(db):
    ticket = ticket_in(db, "billing")
    refused(db, "UPDATE tickets SET assignee_id = ? WHERE id = ?", user(db, "account_agent"), ticket, rule="assignee")
    write(db, "UPDATE tickets SET assignee_id = ? WHERE id = ?", user(db, "agent"), ticket)
    # Moving the queue without clearing an assignee who isn't in the new team is refused too.
    write(db, "DELETE FROM team_members WHERE user_id = ? AND team = 'account'", user(db, "agent"))
    refused(db, "UPDATE tickets SET queue = 'account' WHERE id = ?", ticket, rule="assignee")


def test_approvals_go_to_another_team_on_an_open_ticket(db):
    ticket = ticket_in(db, "billing")
    for team in ("billing", "triage"):
        with pytest.raises(sqlite3.IntegrityError, match="another team"):
            approval(db, ticket, team)
    approval(db, ticket, "security")
    with pytest.raises(sqlite3.IntegrityError):
        approval(db, ticket, "security")  # second pending request to the same team
    resolved = ticket_in(db, "billing")
    write(db, "UPDATE tickets SET status = 'resolved' WHERE id = ?", resolved)
    with pytest.raises(sqlite3.IntegrityError, match="unresolved"):
        approval(db, resolved, "security")


def test_approval_is_decided_once_and_not_by_the_requester(db):
    ticket = ticket_in(db, "billing")
    pending = approval(db, ticket, "security", requester="agent")
    refused(db, "UPDATE approvals SET status = 'approved', decided_by = ? WHERE id = ?", user(db, "agent"), pending, rule="requester")
    write(db, "UPDATE approvals SET status = 'approved', decided_by = ? WHERE id = ?", user(db, "security_lead"), pending)
    refused(db, "UPDATE approvals SET status = 'declined' WHERE id = ?", pending, rule="decided only once")


def test_owner_stays_an_active_admin(db):
    owner = user(db, "admin")
    refused(db, "UPDATE staff SET role = 'agent' WHERE id = ?", owner, rule="owner")
    refused(db, "UPDATE staff SET active = 0 WHERE id = ?", owner, rule="owner")
    refused(db, "UPDATE staff SET is_owner = 0 WHERE id = ?", owner, rule="owner")
    with pytest.raises(sqlite3.IntegrityError):
        write(db, "UPDATE staff SET is_owner = 1 WHERE id = ?", user(db, "agent"))  # one owner only


def test_only_active_staff_join_teams(db):
    member = user(db, "account_agent")
    write(db, "DELETE FROM team_members WHERE user_id = ?", member)
    write(db, "UPDATE staff SET active = 0 WHERE id = ?", member)
    refused(db, "INSERT INTO team_members(user_id, team, role) VALUES (?, 'billing', 'member')", member, rule="active staff")


def test_concurrent_starts_apply_each_migration_once(tmp_path):
    path = tmp_path / "race.db"
    errors = []

    def start():
        try:
            Database(path).initialize()
        except Exception as exc:  # noqa: BLE001 - the test reports any failure
            errors.append(exc)

    threads = [threading.Thread(target=start) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    latest = max(int(script.name[:3]) for script in MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
    assert Database(path).schema_version() == latest
    assert Database(path).initialize() == []


def test_statement_splitter_keeps_trigger_bodies_whole():
    script = "-- note\nCREATE TABLE a (x);\nCREATE TRIGGER t AFTER INSERT ON a BEGIN\n  SELECT 1;\n  SELECT 2;\nEND;\n-- trailing\n"
    parts = list(statements(script))
    assert len(parts) == 2 and "SELECT 2;" in parts[1]
