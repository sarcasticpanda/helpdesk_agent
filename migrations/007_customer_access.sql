-- Customer email and My tickets.
--
-- emails: every email the helpdesk writes to a customer, newest last. The admin Outbox lists them.
-- The body holds a {link} line that is filled in from link_path (a relative path that carries a token)
-- when the email is sent or shown. After a successful send link_path is cleared, so the database stops
-- holding that secret. Status: kept (mail is off, so it is only kept here), pending (waiting to send,
-- or being sent), sent, or failed (gave up after the last retry).
-- next_attempt_at is in Unix seconds: when a pending email is due. A sender claims an email by moving it
-- a few minutes ahead, so two processes never send the same email.
CREATE TABLE emails (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER REFERENCES tickets(id),
    kind TEXT NOT NULL CHECK (kind IN ('receipt', 'reply', 'link', 'sign_in')),
    recipient TEXT NOT NULL,
    language TEXT NOT NULL CHECK (language IN ('en', 'hi', 'bn')),
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    link_path TEXT,
    status TEXT NOT NULL CHECK (status IN ('kept', 'pending', 'sent', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at INTEGER,
    last_error TEXT,
    created_at TEXT NOT NULL,
    sent_at TEXT,
    CHECK ((ticket_id IS NULL) = (kind = 'sign_in'))
);
CREATE INDEX emails_due ON emails(status, next_attempt_at);
CREATE INDEX emails_ticket ON emails(ticket_id);

-- One-time links that sign a customer in to My tickets. Only the SHA-256 of the token is stored.
-- sign_in: asked for on the My tickets page; works once, for 30 minutes.
-- ticket: the "View and reply" link in a reply email; works until it expires (14 days) and opens that ticket.
-- expires_at is in Unix seconds; used_at is when it was first used.
CREATE TABLE customer_logins (
    id INTEGER PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL,
    ticket_id INTEGER REFERENCES tickets(id),
    purpose TEXT NOT NULL CHECK (purpose IN ('sign_in', 'ticket')),
    created_at TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    used_at TEXT,
    CHECK ((ticket_id IS NULL) = (purpose = 'sign_in'))
);

-- A signed-in customer browser: it sees the tickets written from this email address. 7 days.
CREATE TABLE customer_sessions (
    id INTEGER PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);
