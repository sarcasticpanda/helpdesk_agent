CREATE TABLE IF NOT EXISTS staff (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('agent', 'admin'))
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES staff(id),
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY,
    reference TEXT NOT NULL UNIQUE,
    access_hash TEXT NOT NULL UNIQUE,
    source TEXT NOT NULL CHECK (source IN ('web', 'json', 'sample')),
    external_id TEXT,
    email TEXT NOT NULL,
    subject TEXT NOT NULL,
    language TEXT,
    script TEXT NOT NULL,
    category TEXT,
    urgency TEXT,
    prediction TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    initial_queue TEXT NOT NULL,
    queue TEXT NOT NULL,
    routing_reason TEXT NOT NULL,
    routing_revision INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    due_at TEXT NOT NULL,
    first_reply_at TEXT,
    UNIQUE (source, external_id)
);
CREATE INDEX IF NOT EXISTS tickets_queue_status ON tickets(queue, status, created_at);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    user_id INTEGER REFERENCES staff(id),
    author TEXT NOT NULL CHECK (author IN ('customer', 'agent')),
    visibility TEXT NOT NULL CHECK (visibility IN ('public', 'internal')),
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    action_id TEXT,
    UNIQUE(ticket_id, action_id)
);
CREATE INDEX IF NOT EXISTS messages_ticket ON messages(ticket_id, id);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER REFERENCES tickets(id),
    user_id INTEGER REFERENCES staff(id),
    event TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_ticket ON audit_events(ticket_id, id);
CREATE TABLE IF NOT EXISTS routing_reviews (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    user_id INTEGER NOT NULL REFERENCES staff(id),
    expected_queue TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS reviews_ticket ON routing_reviews(ticket_id, id);
CREATE TABLE IF NOT EXISTS routing_rules (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    priority INTEGER NOT NULL,
    enabled INTEGER NOT NULL,
    language TEXT,
    script TEXT,
    category TEXT,
    urgency TEXT,
    queue TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS routing_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    threshold REAL NOT NULL,
    revision INTEGER NOT NULL
);
INSERT OR IGNORE INTO routing_settings(id, threshold, revision) VALUES (1, 0.45, 1);
CREATE TABLE IF NOT EXISTS rate_limits (
    bucket TEXT NOT NULL,
    window INTEGER NOT NULL,
    hits INTEGER NOT NULL,
    PRIMARY KEY (bucket, window)
);
