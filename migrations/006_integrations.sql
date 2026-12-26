-- Integrations: outside systems, such as a website chat box, a WhatsApp or Telegram bot, an
-- email forwarder, or a mobile app, that create tickets through the JSON API (/api/v1) and
-- get agent replies and status changes back as signed webhooks.
--
-- A connection's API key is shown once. Only its SHA-256 digest is stored, plus a short
-- prefix so admins can tell keys apart. The webhook secret signs every delivery, so it has
-- to be stored as it is; the admin page shows it only once.

CREATE TABLE connections (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (length(name) BETWEEN 1 AND 60),
    key_prefix TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    webhook_url TEXT CHECK (webhook_url IS NULL OR (length(webhook_url) <= 500
        AND (webhook_url LIKE 'http://%' OR webhook_url LIKE 'https://%'))),
    webhook_secret TEXT,
    created_by INTEGER REFERENCES staff(id),
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    revoked_at TEXT,
    -- A webhook address always has a secret to sign with, and a secret is never left without an address.
    CHECK ((webhook_url IS NULL) = (webhook_secret IS NULL))
);

-- The connection a ticket came in through, and the id that system gave the ticket.
-- These ids are unique per connection, so two systems may both send "chat-1". They are kept
-- apart from tickets.external_id, which imports use: its UNIQUE (source, external_id) would
-- make the same id clash across connections.
ALTER TABLE tickets ADD COLUMN connection_id INTEGER REFERENCES connections(id);
ALTER TABLE tickets ADD COLUMN connection_external_id TEXT;
CREATE INDEX tickets_connection ON tickets(connection_id);
CREATE UNIQUE INDEX tickets_connection_external ON tickets(connection_id, connection_external_id)
    WHERE connection_external_id IS NOT NULL;

-- Webhook events waiting to be sent, and the ones already sent or given up on.
-- The payload is the exact JSON body, built when the event happened, so a retry sends the same
-- body. event_id is the payload's "id": receivers use it to ignore a delivery they already have.
CREATE TABLE webhook_deliveries (
    id INTEGER PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    connection_id INTEGER NOT NULL REFERENCES connections(id),
    ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    event TEXT NOT NULL CHECK (event IN ('ticket.replied', 'ticket.status_changed')),
    payload TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'sent', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    next_attempt_at TEXT NOT NULL,
    last_status_code INTEGER,
    last_error TEXT,
    created_at TEXT NOT NULL,
    sent_at TEXT
);
CREATE INDEX webhook_deliveries_due ON webhook_deliveries(status, next_attempt_at);
CREATE INDEX webhook_deliveries_connection ON webhook_deliveries(connection_id, status);
