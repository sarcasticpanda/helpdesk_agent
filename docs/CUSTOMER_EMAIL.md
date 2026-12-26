# Customer email and My tickets

Deskline can email customers. A customer gets an email when their ticket is received, when the support team replies, and when an agent replaces their private link. Customers can also open **My tickets**: they type their email address, get a sign-in link by email, and then see and answer every ticket they wrote from that address.

Mail is optional. Without mail settings nothing is sent, and every email is kept in the admin **Outbox**, so a demo still shows exactly what the customer would get.

## Turn mail on

Set these environment variables (or put them in the `.env` file next to `pyproject.toml`), then restart the app. With Docker Compose, put them in `.env`; `compose.yaml` passes them to the container.

| Setting | Default | What it does |
| --- | --- | --- |
| `HELPDESK_SMTP_HOST` | empty | The mail server, such as `smtp.gmail.com` or `email-smtp.ap-south-1.amazonaws.com`. Empty means mail is off. |
| `HELPDESK_SMTP_PORT` | 587 | The server port. Left empty, it is 587 for `starttls`, 465 for `ssl` and 25 for `none`. |
| `HELPDESK_SMTP_SECURITY` | `starttls` | `starttls` (port 587), `ssl` (port 465), or `none` (only for a mail server on the same machine or a local test server). |
| `HELPDESK_SMTP_USERNAME` | empty | The sign-in name for the mail server. Empty skips signing in. |
| `HELPDESK_SMTP_PASSWORD` | empty | Its password or app password. It is never shown or logged. |
| `HELPDESK_SMTP_FROM` | the username | The sender, such as `Deskline Support <support@example.com>`. Use an address your mail server may send from. |
| `HELPDESK_PUBLIC_URL` | `http://127.0.0.1:8000` | The address customers use to reach the helpdesk, such as `https://help.example.com`. Every link in an email starts with it. |

The app refuses to start when `HELPDESK_SMTP_SECURITY`, `HELPDESK_SMTP_PORT` or `HELPDESK_SMTP_FROM` has a value it can't use, so a typo shows up at once instead of as failed emails.

Example for Gmail with an app password:

```
HELPDESK_SMTP_HOST=smtp.gmail.com
HELPDESK_SMTP_USERNAME=support@example.com
HELPDESK_SMTP_PASSWORD=the-16-letter-app-password
HELPDESK_SMTP_FROM=Deskline Support <support@example.com>
HELPDESK_PUBLIC_URL=https://help.example.com
```

Turning mail on only affects new emails. Emails kept while mail was off stay in the Outbox and are never sent later, because their links may be old by then.

## What emails go out

Each email is written in the language of the ticket (English, Hindi or Bangla, and English when the language is unclear). A My tickets sign-in email uses the language of the page the customer asked from.

| Email | When | The link in it |
| --- | --- | --- |
| Ticket received | A customer sends a ticket on the web form, or a ticket arrives by JSON import or the API | The private ticket link, `/customer/<token>` |
| Support reply | An agent sends a reply to the customer. Internal notes never send email. | **View and reply**: a My tickets sign-in link that opens this ticket. It works for 14 days and can be used more than once. |
| New private link | An agent presses **Replace customer link** | The new private ticket link. The old one stops working. |
| My tickets sign-in | A customer asks for a link on the My tickets page and that address has tickets | A sign-in link that works once, for 30 minutes |

Sample tickets never send email. Every email is plain text and carries `Auto-Submitted: auto-generated`, so out-of-office replies don't answer it.

The new customer wording, in Hindi and Bangla too, is in `app/customer_copy.py` (the `mail_*`, `my_*` and `device_*` entries). Like the other new entries there, it still needs the human language review in [LANGUAGE_REVIEW.md](LANGUAGE_REVIEW.md).

## Sending and retries

Emails are queued in the same database transaction as the change that caused them, and a background job sends them every few seconds. A slow or broken mail server never slows down or undoes a reply.

- Each email is sent once. A sender claims an email for 5 minutes before sending it, so two app processes never send the same email.
- A failed try is retried after 1 minute, 5 minutes, 30 minutes and 2 hours. After the 5th failed try the email is marked **Failed**.
- When the server refuses one address, the next email is still tried. When the server itself can't be reached, the round stops and the next one tries again a few seconds later.
- An address that can't safely go in an email header (for example one with a comma, which would name two addresses) fails at once without being sent.
- Each try waits at most 20 seconds for the mail server.

## The Outbox

Admins open **Outbox** at `/staff/outbox`. It shows whether mail is on, and every email the helpdesk wrote, newest first: who it went to, the subject, the kind, the ticket, the status and when it was written. Open an email to see its full text with working links, exactly as the customer gets it.

| Status | Meaning |
| --- | --- |
| Not sent, mail is off | Mail is off, so the email is only kept here |
| Waiting to send | Queued, or waiting for its next try |
| Sent | The mail server accepted it |
| Failed | Every try failed. The last error is shown, and **Send again** queues it once more, unless its link no longer works. |

With mail off, the Outbox is how a demo shows the customer side: open a kept sign-in email and follow its link to see My tickets as the customer would. Opening such a link signs that browser in as the customer.

## My tickets

The support page links to **My tickets** ("Already wrote to us? See your tickets").

1. The customer types their email address. The page always answers "If we have tickets for this address, we sent a sign-in link. It works for 30 minutes.", whether or not the address has tickets.
2. The email's link opens a page with one button. Pressing it signs the browser in for 7 days.
3. The customer sees every ticket from that address, newest first, with its status and last update. Opening one shows the conversation (never internal notes or staff names) and a box to answer, which works like a reply on the private ticket page.
4. **Sign out** ends the session on that browser.

The **View and reply** link in a reply email signs in the same way and opens that ticket.

## Tickets on this device

When a customer opens a private ticket page, the browser remembers that ticket (number, subject and link) in its local storage, up to 10 tickets, newest first. The support page then lists them under **Tickets on this device**, with a **Forget these** button that clears the list. Nothing about this list is sent to the server, and it works with mail on or off.

## Security choices

- **No account guessing.** Asking for a sign-in link shows the same page for every address, and the per-address limit counts every request, so nobody can learn which addresses have tickets.
- **Rate limits.** 10 sign-in requests per 10 minutes from one network address, and 5 per hour for one email address. Replies are limited like the private ticket page.
- **Links scanners can't spend.** Many mail systems open every link in an email to check it. Opening a sign-in link only shows a button; the link is used when the button is pressed.
- **One-time and short-lived.** A sign-in link works once, for 30 minutes. A reply email's link works for 14 days, because customers come back to old emails. Anyone the customer forwards that email to can sign in until then, the same way anyone with the private ticket link can read that ticket.
- **Only hashes are stored.** Sign-in tokens and session tokens are stored as SHA-256 digests. An email's link is filled in from `link_path` when it is sent, and `link_path` is cleared once the mail server accepts the email, so the database stops holding that secret. Emails kept while mail is off, and failed emails, keep their link so the Outbox can show it and **Send again** can send it. Only admins can open the Outbox.
- **Cookies.** The session cookie `deskline_customer` is HttpOnly, SameSite=Lax, limited to `/my-tickets`, and Secure when `HELPDESK_SECURE_COOKIES=1`. The confirm button also needs a short-lived cookie set by the confirm page, so another website can't sign a visitor in to someone else's tickets.
- **Forms.** The reply and sign-out forms carry a token derived from the customer's session, like staff forms.
- **Scoped to one address.** A signed-in customer only sees tickets whose address matches (ignoring letter case). Any other ticket number answers *not found*. Sample tickets are never listed.
- **Safe headers.** Subjects lose line breaks and control characters before they go in a header, and each email goes to exactly one recipient.
- **Logs.** Request logs show `/my-tickets/open/...` instead of the sign-in token, as they already did for private ticket links. Email logs name the email id and kind, never the address.
- **Device list.** It lives in the browser only and holds private links, so on a shared computer the customer should press **Forget these**. The script builds the list with text only, never as HTML.
