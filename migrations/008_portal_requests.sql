-- The customer portal's create-ticket requests, so a retried request returns the first ticket instead of a copy.
--
-- The portal sends a random request id with each new ticket. The server keeps a digest of that id for an hour.
-- A retry with the same id and the same email, subject and message gets the same ticket number and private
-- link back; the same id with different content is refused.
-- request_hash: SHA-256 of the request id. fingerprint: SHA-256 of the email, subject and message.
-- sealed_token: the private link token XOR a keystream derived from the request id, so the table alone never
-- holds a working link: only the client that knows the request id can open it again. Empty while the ticket is
-- still being created. created_at is in Unix seconds; rows older than an hour are removed.
CREATE TABLE portal_requests (
    request_hash TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    reference TEXT,
    sealed_token TEXT,
    language TEXT,
    created_at INTEGER NOT NULL
);
CREATE INDEX portal_requests_created ON portal_requests(created_at);
