# Deskline API and webhooks

This guide is for developers who connect another system to Deskline: a chat box on a website, a WhatsApp or Telegram bot, an email forwarder, or a mobile app.

Your system can do three things:

1. Create a ticket for a customer. Deskline classifies and routes it like a ticket from the web form.
2. Read the ticket's conversation, and add the customer's next message to it.
3. Get each agent reply and status change pushed to it as a webhook, so it can pass the reply to the customer.

A connection only ever sees the tickets it created.

## Get a key

An admin opens **Integrations** in the staff workspace (`/staff/integrations`) and adds a connection with a name, such as "WhatsApp bot". Deskline shows the connection's API key once. It starts with `dsk_`.

- Copy the key straight away. Deskline stores only a hash of it, so nobody can show it again.
- Keep the key on your server. Never put it in a web page or a mobile app, where anyone can read it. A website chat box should send messages to your own server, and your server calls Deskline.
- If a key leaks or is lost, revoke the connection and add a new one. A revoked key stops working at once.

## Basics

- **Base address:** your Deskline address followed by `/api/v1`, for example `https://help.example.com/api/v1`. The admin page shows the exact address. It comes from the `HELPDESK_PUBLIC_URL` setting.
- **Authentication:** send the key in every request as `Authorization: Bearer dsk_...`. There are no cookies and no sessions.
- **Format:** send JSON in UTF-8 and get JSON back.
- **Limits:** 120 requests a minute for each key, and a request body of at most 64 KB.
- **Times** are UTC in ISO 8601, such as `2026-12-26T10:15:00+00:00`.

Ticket fields you get back:

| Field | Values |
| --- | --- |
| `reference` | The ticket's reference, such as `HD-3F9A1C02BE`. Use it in the other calls. |
| `status` | `open`, `in_progress`, `waiting` (waiting for the customer), `resolved` |
| `queue` | The team that has the ticket: `triage`, `security`, `billing`, `technical`, `account`, `general` |
| `category` | `billing`, `technical`, `security`, `account`, `other`, or `null` when unsure |
| `urgency` | `normal`, `high`, `urgent`, or `null` when unsure |
| `language` | `en`, `hi`, `bn`, or `null` when unsure |
| `external_id` | Your own id for the ticket, if you sent one, otherwise `null` |

## Create a ticket

`POST /api/v1/tickets`

| Field | Required | Rules |
| --- | --- | --- |
| `email` | Yes | The customer's email address |
| `subject` | Yes | 1 to 160 characters |
| `body` | Yes | The customer's message, 1 to 6,000 characters |
| `external_id` | No | Your id for this conversation, 1 to 160 characters, such as a chat or thread id. Strongly recommended. |

```bash
curl https://help.example.com/api/v1/tickets \
  -H "Authorization: Bearer $DESKLINE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"email": "asha@example.com", "subject": "Charged twice", "body": "My card was charged twice for order 4411.", "external_id": "wa-919800000000-1"}'
```

A new ticket answers `201 Created`:

```json
{
  "reference": "HD-3F9A1C02BE",
  "status": "open",
  "queue": "billing",
  "category": "billing",
  "urgency": "normal",
  "language": "en",
  "external_id": "wa-919800000000-1",
  "customer_url": "https://help.example.com/customer/Xk2...?lang=en",
  "created": true
}
```

`customer_url` is the customer's private page for this ticket. Anyone with the link can read the conversation, so send it only to that customer. It appears only in this first answer, because Deskline keeps only a hash of it.

**Retries are safe when you send an `external_id`.** If your request timed out and you send the same `external_id` with the same email, subject, and body again, you get `200 OK` with the same ticket, `"created": false`, and `"customer_url": null`. No second ticket is made. If the `external_id` was already used with different content, you get `409 Conflict`. Each connection has its own ids, so two connections can both use `chat-1`.

## Read a ticket

`GET /api/v1/tickets/{reference}`

```bash
curl https://help.example.com/api/v1/tickets/HD-3F9A1C02BE \
  -H "Authorization: Bearer $DESKLINE_KEY"
```

```json
{
  "reference": "HD-3F9A1C02BE",
  "status": "waiting",
  "queue": "billing",
  "category": "billing",
  "urgency": "normal",
  "language": "en",
  "external_id": "wa-919800000000-1",
  "messages": [
    {"author": "customer", "body": "My card was charged twice for order 4411.", "created_at": "2026-12-26T10:15:00+00:00"},
    {"author": "agent", "body": "Sorry about that. We are checking both payments now.", "created_at": "2026-12-26T10:22:41+00:00"}
  ]
}
```

`messages` holds only what the customer can see, oldest first. Internal notes and staff names are never included. A ticket that another connection or the web form created answers `404`, the same as a ticket that does not exist.

## Add a customer message

`POST /api/v1/tickets/{reference}/messages`

| Field | Required | Rules |
| --- | --- | --- |
| `body` | Yes | 1 to 6,000 characters |
| `external_id` | Yes | Your id for this message, 1 to 80 characters, such as the chat message id. It makes retries safe. |

```bash
curl https://help.example.com/api/v1/tickets/HD-3F9A1C02BE/messages \
  -H "Authorization: Bearer $DESKLINE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"body": "It happened again today.", "external_id": "wamid.HBgLOTE5ODAw"}'
```

A new message answers `201 Created`:

```json
{
  "reference": "HD-3F9A1C02BE",
  "status": "in_progress",
  "message": {"author": "customer", "body": "It happened again today.", "created_at": "2026-12-26T11:02:09+00:00"},
  "created": true
}
```

A message reopens a ticket that was waiting for the customer or resolved, and the team is notified. Sending the same `external_id` and body again answers `200 OK` with `"created": false` and adds nothing. The same `external_id` with a different body answers `409 Conflict`.

## Errors

Every error is JSON with one plain sentence:

```json
{"error": "This connection key is not valid, or it was revoked."}
```

| Status | When |
| --- | --- |
| `400` | The body is not valid JSON, or not a JSON object. |
| `401` | The `Authorization` header is missing, or the key is wrong or revoked. |
| `404` | The address does not exist, or this connection has no ticket with that reference. |
| `405` | The address does not accept that method. |
| `409` | The `external_id` was already used for different content. |
| `413` | The body is larger than 64 KB. |
| `422` | A field is missing or breaks its rules. The sentence says which. |
| `429` | More than 120 requests in a minute with this key. Wait for the number of seconds in the `Retry-After` header. |
| `500` | Something failed on Deskline's side. Retry later; with an `external_id`, retrying is safe. |

## Webhooks

An admin adds a webhook address to the connection on the Integrations page. Deskline then shows a signing secret once. It starts with `whsec_`. Store it next to your API key. The admin can make a new secret at any time ("New signing secret"); the old one stops working from the next delivery.

Deskline sends a webhook when, on a ticket your connection created:

- an agent sends a public reply: event `ticket.replied`
- the status changes, for example to waiting or resolved, or back to in progress when the customer writes again: event `ticket.status_changed`

Internal notes never cause a webhook, and no webhook carries a note, a staff name, or the customer's email address.

Each delivery is a `POST` with a JSON body and these headers:

| Header | Meaning |
| --- | --- |
| `Content-Type` | `application/json` |
| `User-Agent` | `Deskline-Webhooks/1.2` |
| `X-Deskline-Event` | `ticket.replied` or `ticket.status_changed` |
| `X-Deskline-Delivery` | The event id, the same as `id` in the body. It stays the same on every retry. |
| `X-Deskline-Timestamp` | When this attempt was sent, in Unix seconds |
| `X-Deskline-Signature` | `sha256=` and a hex HMAC-SHA256 of the timestamp, a dot, and the raw body, keyed with the signing secret |

`ticket.replied`:

```json
{
  "id": "evt_6c1f0b4e9a2d4f7c8e3b5a1d2c4e6f80",
  "event": "ticket.replied",
  "occurred_at": "2026-12-26T10:22:41+00:00",
  "ticket": {"reference": "HD-3F9A1C02BE", "status": "in_progress", "queue": "billing", "category": "billing",
             "urgency": "normal", "language": "en", "external_id": "wa-919800000000-1"},
  "message": {"body": "Sorry about that. We are checking both payments now.", "created_at": "2026-12-26T10:22:41+00:00"}
}
```

`ticket.status_changed`:

```json
{
  "id": "evt_0e8b2d7c41f94a5b9c6d3e2f1a0b9c8d",
  "event": "ticket.status_changed",
  "occurred_at": "2026-12-26T10:23:05+00:00",
  "ticket": {"reference": "HD-3F9A1C02BE", "status": "waiting", "queue": "billing", "category": "billing",
             "urgency": "normal", "language": "en", "external_id": "wa-919800000000-1"},
  "previous_status": "in_progress"
}
```

Use `ticket.external_id` (your own id) or `ticket.reference` to find the customer's conversation, then send them `message.body`.

### Check the signature

Check every delivery before you trust it. Use the raw body bytes exactly as received, before any JSON parsing. Refuse old timestamps, so a recorded delivery can't be replayed later.

```python
import hashlib
import hmac
import time

def is_from_deskline(secret: str, headers, raw_body: bytes, tolerance: int = 300) -> bool:
    timestamp = headers.get("X-Deskline-Timestamp", "")
    signature = headers.get("X-Deskline-Signature", "")
    if not timestamp.isdigit() or abs(time.time() - int(timestamp)) > tolerance:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
```

### Answer quickly, and expect retries

- Answer with any `2xx` status within 10 seconds. Do the slow work, such as sending the WhatsApp message, after you answer.
- Any other answer, a timeout, or a network error counts as a failed attempt. Deskline tries again after 1 minute, 5 minutes, 30 minutes, 2 hours, and 6 hours. After 6 failed attempts the delivery is marked failed. An admin can send a failed delivery again with "Retry now" on the Integrations page.
- Redirects are not followed. Give the final address.
- A delivery can arrive more than once, for example when your answer was lost. Keep the `id` of each event you handled and skip repeats.
- Deliveries can arrive out of order after a retry. Use `occurred_at` to order them.
- The Integrations page lists the last 50 deliveries with their status, attempts, and last error.

## Security notes

- Keys and signing secrets are shown once. Deskline stores only a hash of each key. The signing secret is stored, because Deskline needs it to sign.
- Revoking a connection stops its key at once. Its waiting deliveries are not sent, and its tickets stay in Deskline for the agents.
- A connection can only read and write the tickets it created. It can't list tickets, read internal notes, or see staff names.
- Webhook addresses must start with `https://` or `http://` and can't hold a user name or password. Use `https://` for anything outside your own network. Only admins can set a webhook address, and Deskline posts only to the address they set.
- Each key has its own rate limit, so one busy system can't use up another's.
- Every add, revoke, address change, and new secret is recorded in the history with the admin who did it.

## A bot in five steps

1. When a customer starts a conversation, `POST /api/v1/tickets` with your conversation id as `external_id`. Save the `reference` with the conversation, and send the customer the `customer_url` if they may want to follow the ticket on the web.
2. When the customer writes again, `POST /api/v1/tickets/{reference}/messages` with the message id as `external_id`.
3. Receive webhooks at your address. Check the signature, answer `200` at once, and skip event ids you have seen.
4. On `ticket.replied`, send `message.body` to the customer. On `ticket.status_changed` to `resolved`, you may tell them the ticket is closed and that writing again reopens it.
5. If your webhook address was down for a long time, call `GET /api/v1/tickets/{reference}` to catch up on replies.
