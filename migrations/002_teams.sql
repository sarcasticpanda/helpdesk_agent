-- Teams, assignment, ticket sharing, cross-team approvals, and notifications.
-- Team keys match the fixed queue keys in app/routing.py.

ALTER TABLE staff ADD COLUMN display_name TEXT NOT NULL DEFAULT '';
ALTER TABLE staff ADD COLUMN active INTEGER NOT NULL DEFAULT 1;
ALTER TABLE staff ADD COLUMN is_owner INTEGER NOT NULL DEFAULT 0;
ALTER TABLE staff ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0;
UPDATE staff SET is_owner = 1 WHERE id = (SELECT min(id) FROM staff WHERE role = 'admin');
CREATE UNIQUE INDEX staff_single_owner ON staff(is_owner) WHERE is_owner = 1;

CREATE TABLE team_members (
    user_id INTEGER NOT NULL REFERENCES staff(id),
    team TEXT NOT NULL CHECK (team IN ('triage', 'security', 'billing', 'technical', 'account', 'general')),
    role TEXT NOT NULL CHECK (role IN ('lead', 'member')),
    PRIMARY KEY (user_id, team)
);
CREATE INDEX team_members_team ON team_members(team, user_id);

-- Existing agents could open every queue before teams existed, so keep that access.
INSERT INTO team_members(user_id, team, role)
SELECT staff.id, teams.column1, 'member'
FROM staff, (VALUES ('triage'), ('security'), ('billing'), ('technical'), ('account'), ('general')) AS teams
WHERE staff.role = 'agent';

ALTER TABLE tickets ADD COLUMN assignee_id INTEGER REFERENCES staff(id);
CREATE INDEX tickets_assignee ON tickets(assignee_id, status);
CREATE INDEX tickets_email ON tickets(email COLLATE NOCASE);

CREATE TABLE ticket_shares (
    ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    team TEXT NOT NULL CHECK (team IN ('triage', 'security', 'billing', 'technical', 'account', 'general')),
    added_by INTEGER REFERENCES staff(id),
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (ticket_id, team)
);
CREATE INDEX ticket_shares_team ON ticket_shares(team, ticket_id);

CREATE TABLE share_rules (
    id INTEGER PRIMARY KEY,
    language TEXT,
    category TEXT,
    urgency TEXT,
    team TEXT NOT NULL CHECK (team IN ('triage', 'security', 'billing', 'technical', 'account', 'general')),
    enabled INTEGER NOT NULL DEFAULT 1
);
-- Compromised accounts usually need the Account team to reset access.
INSERT INTO share_rules(category, team) VALUES ('security', 'account');

CREATE TABLE approvals (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    team TEXT NOT NULL CHECK (team IN ('triage', 'security', 'billing', 'technical', 'account', 'general')),
    requested_by INTEGER NOT NULL REFERENCES staff(id),
    request TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'declined', 'withdrawn')),
    decided_by INTEGER REFERENCES staff(id),
    decision_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    decided_at TEXT
);
CREATE INDEX approvals_ticket ON approvals(ticket_id, team, id);
CREATE INDEX approvals_team ON approvals(team, status);

CREATE TABLE notifications (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES staff(id),
    ticket_id INTEGER REFERENCES tickets(id),
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    read_at TEXT
);
CREATE INDEX notifications_user ON notifications(user_id, read_at, id);
