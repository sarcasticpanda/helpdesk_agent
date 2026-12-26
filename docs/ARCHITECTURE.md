# Helpdesk architecture

Use one Python FastAPI application with server-rendered Jinja templates and a SQLite database on a persistent volume. Docker Compose starts the app, applies database migrations, and loads the sample data and staff accounts. A configurable model adapter connects to a compact local model or a compatible LLM API. Validate the default local model and its download time on Day 1. This stack and the defaults below are proposed implementation choices.

## Screens and permissions

| Screen | Who can use it | Main work |
| --- | --- | --- |
| Submit ticket | Public | Enter a contact email, subject, and message. Receive a ticket number and a private thread link |
| Customer thread | Holder of the ticket’s private link | Read customer-visible messages and add a follow-up |
| Staff sign-in | Active agent or admin account | Start an authenticated session. A temporary password opens only the Account page until it is changed |
| Queues | Agent or admin | Counts of overdue and due-soon first replies, unassigned tickets, and customers who wrote again, each a filter. Filter the person's team queues by status, writing form, urgency, category and deadline, search subjects and message text, sort by reply due time, newest or urgency, or use the Assigned to me, Unassigned, Customer replied, Shared with my teams, and Needs my approval views. **Take next ticket** assigns the unassigned ticket due soonest in the person's teams. Admins see every queue |
| Ticket detail | Work access: admins and the owning team | Read thread and history, show a customer message in English, add internal notes, correct classifications, transfer, assign, share, request approvals, start a reply from a saved reply or a draft, send it and set the status in one step, and change status |
| Ticket detail, shared | Collaborate access: teams the ticket is shared with or asked to approve | Read the whole ticket, add internal notes, and approve or decline their team's requests |
| Notifications | Agent or admin | Read transfers, assignments, shares, approval requests and decisions, urgent arrivals, and customer follow-ups |
| People and teams | Agent or admin | Read the directory and team rosters. Admins add and edit people and reset passwords. Leads add and remove members of their team |
| Account | Agent or admin | See their teams and change their password |
| JSON import | Agent or admin | Upload a JSON batch and get a ticket number and private link for each accepted row routed to one of the person's teams, with row errors for rejected rows |
| Reports | Agent or admin | Filter by intake dates and view volumes, open and overdue tickets, first response times against the targets, routing accuracy, and a team table, and download the same tickets as CSV. Admins see all tickets; team members see the tickets they can open |
| Saved replies | Agent or admin | Read the replies the person may use. Admins add, edit, and remove replies and can keep one for a single team |
| Routing settings | Admin | Preview and save ordered routing rules and the Triage threshold, and edit share rules. New tickets use the saved rules |

A person with no access to a ticket gets *not found*. [Teams, people, and cross-team work](TEAMS_AND_ACCESS.md) has the full permission matrix.

## Context DFD

This shows the data entering and leaving the helpdesk. Each labelled arrow represents data that crosses the application boundary.

```mermaid
flowchart LR
    C[Customer] -->|Ticket submission or follow-up| H((0. Helpdesk))
    H -->|Ticket number, private link and public replies| C
    A[Agent or team lead] -->|Sign-in, JSON import, ticket work, shares, approval decisions and team member changes| H
    H -->|Queues, ticket details, notifications and reports| A
    M[Admin] -->|Sign-in, ticket work, people and team changes, routing and share rules| H
    H -->|Temporary passwords, saved rules, notifications and reports| M
    H -->|Language, script and customer-visible conversation| L[Draft model]
    L -->|Suggested reply| H
```

## Level 1 DFD

The application uses one database. The stores below group tables by responsibility. Shares, approvals, and notifications are written in the same transaction as the action that causes them.

```mermaid
flowchart LR
    C[Customer]
    A[Agent or team lead]
    M[Admin]
    L[Draft model]
    P1((1. Receive ticket))
    P2((2. Classify and route))
    P3((3. Work ticket))
    P4((4. Manage rules and reports))
    P5((5. Authenticate staff))
    P6((6. Manage people and teams))
    P7((7. Notify staff))
    D1[(D1 Tickets and messages)]
    D2[(D2 Routing and share rules)]
    D3[(D3 Corrections and audit)]
    D4[(D4 Staff, teams and sessions)]
    D5[(D5 Shares and approvals)]
    D6[(D6 Notifications)]
    C -->|Web submission| P1
    A -->|JSON import and session| P1
    P5 -->|Verified staff and teams| P1
    P1 -->|Accepted text and source| P2
    D2 -->|Active rules and thresholds| P2
    P2 -->|Initial category, urgency, confidence and queue| P1
    D2 -->|Enabled share rules| P1
    P1 -->|Ticket, receipt and first message| D1
    P1 -->|Initial routing decision| D3
    P1 -->|Rule shares| D5
    P1 -->|Urgent and shared ticket events| P7
    P1 -->|Ticket number and private link| C
    P1 -->|Import receipts and row errors| A
    C -->|Thread access and follow-up| P3
    P3 -->|Public messages| C
    A -->|Session, edits, replies, assignments, transfers, shares and decisions| P3
    M -->|Session and ticket actions| P3
    A -->|Credentials and password change| P5
    M -->|Credentials and password change| P5
    P5 -->|Sessions| A
    P5 -->|Sessions| M
    D4 -->|Staff, team roles and session records| P5
    P5 -->|Sessions and new passwords| D4
    P5 -->|Verified role and teams| P3
    P5 -->|Verified role| P4
    P5 -->|Verified role and teams| P6
    D1 -->|Queue, assignee and conversation data| P3
    D5 -->|Shares and pending approvals| P3
    D4 -->|Owning team roster| P3
    D3 -->|Ticket history| P3
    P3 -->|Ticket details and action results| A
    P3 -->|Ticket details and action results| M
    P3 -->|Public conversation and target language| L
    L -->|Draft reply| P3
    P3 -->|Status, queue, assignee, messages and notes| D1
    P3 -->|Shares and approval decisions| D5
    P3 -->|Corrections and audit events| D3
    P3 -->|Transfer, assignment, share, approval and follow-up events| P7
    M -->|Session, routing and share rule changes| P4
    A -->|Session and report filters| P4
    D2 -->|Current rules| P4
    P4 -->|Saved rules and revision| D2
    P4 -->|Routing-settings audit event| D3
    D1 -->|Ticket volumes and response timestamps| P4
    D3 -->|Reviewed initial routes| P4
    P4 -->|Reports| A
    P4 -->|Rules and reports| M
    M -->|New people, roles, teams, resets and deactivation| P6
    A -->|Lead changes to team members| P6
    D4 -->|Directory and team rosters| P6
    P6 -->|Staff, memberships and ended sessions| D4
    P6 -->|Cleared assignments| D1
    P6 -->|People audit events| D3
    P6 -->|Directory and rosters| A
    P6 -->|Directory and one-time passwords| M
    D4 -->|Active team members| P7
    P7 -->|New notifications and read marks| D6
    D6 -->|Notifications and unread count| P7
    P7 -->|Notification list and unread count| A
    P7 -->|Notification list and unread count| M
```

## Routing flow

```mermaid
flowchart TD
    I[Validate ticket and read saved rules] --> P[Detect language and script, classify category and urgency]
    P --> S{Explicit report of account compromise or ransomware?}
    S -->|Yes| SEC[Set Security incident, Urgent and Security queue]
    S -->|No| F{Any required prediction unavailable or below threshold?}
    F -->|Yes| TRI[Send to Triage with a reason]
    F -->|No| R[Apply the first matching active rule or category default]
    SEC --> W[Save ticket, message, routing decision and share rule matches in one transaction]
    TRI --> W
    R --> W
    W --> N[Return ticket number and thread link]
    W --> A[Show ticket in the team queue and to shared teams]
    W --> U[Notify the team if Urgent and the shared teams]
```

- Language values are `en`, `hi`, and `bn`. Script values are `latin`, `devanagari`, `bengali`, and `mixed`. Weak evidence can produce an uncertain result for Triage. Identify romanised text by language evidence in the words, since all three languages can use Latin characters.
- Urgency levels are Normal, High, and Urgent. Confidence scores are calibrated on the validation split, and the default gate is `0.55`: the lowest value where at least 85% of auto-routed validation tickets get the right category. These scores are estimates, and admins can adjust the threshold. See the [measured routing coverage](ACCURACY.md).
- Use a tested high-priority escalation for explicit compromise and ransomware reports. Cover native and romanised wording, reported or suspected compromise, and adjacent benign messages such as routine password resets or training questions. Keep the original predictions for evaluation and record the effective category and urgency applied by routing.
- Admin rules match any specified combination of language, script, category, and urgency. Evaluate them in priority order after the escalation and confidence checks. The category defaults are Billing → Billing, Technical → Technical, Security incident → Security, Account → Account, and Other → General. Store the rule revision and route reason at intake.
- Agents can confirm or correct the original routing decision, with the original queue retained. An operational transfer after correct routing is a separate event. A correction saves the ticket update, feedback, and audit event together.
- Share rules run once at intake on the effective labels. Sample loading applies them without creating notifications.

## Ticket lifecycle and SLA

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> InProgress: Agent starts work
    InProgress --> Waiting: Agent replies and requests customer input
    Waiting --> InProgress: Customer follows up or agent resumes
    InProgress --> Resolved: Agent resolves
    Waiting --> Resolved: Agent resolves
    Resolved --> InProgress: Agent reopens or customer follows up
```

Proposed first-response targets are four clock hours for Normal, one clock hour for High, and 15 minutes for Urgent. Store timestamps in UTC. Compute the deadline from `created_at` and the effective urgency. An urgency correction before the first reply recalculates the deadline from the original intake time. The first public agent reply freezes the measured response time and SLA outcome. Follow-ups and reopening preserve that first-response record. Drafts and internal notes leave it untouched. Show remaining time, overdue time, or the recorded SLA result. A ticket with a pending cross-team approval can't move to Resolved.

## Entity relationship diagram

```mermaid
erDiagram
    STAFF ||--o{ SESSION : owns
    STAFF ||--o{ TEAM_MEMBER : belongs_to
    STAFF |o--o{ MESSAGE : writes
    STAFF ||--o{ ROUTING_REVIEW : records
    STAFF |o--o{ AUDIT_EVENT : performs
    STAFF |o--o{ TICKET : assigned
    STAFF ||--o{ APPROVAL : requests
    STAFF ||--o{ NOTIFICATION : receives
    QUEUE ||--o{ TEAM_MEMBER : staffed_by
    QUEUE ||--o{ TICKET : currently_holds
    QUEUE ||--o{ TICKET : initially_received
    QUEUE ||--o{ ROUTING_RULE : targets
    QUEUE ||--o{ SHARE_RULE : shares_with
    QUEUE ||--o{ TICKET_SHARE : reads
    QUEUE ||--o{ APPROVAL : is_asked
    ROUTING_RULE |o--o{ TICKET : matched_at_intake
    TICKET ||--|{ MESSAGE : contains
    TICKET ||--o{ ROUTING_REVIEW : has
    TICKET |o--o{ AUDIT_EVENT : concerns
    TICKET ||--o{ TICKET_SHARE : shared_through
    TICKET ||--o{ APPROVAL : needs
    TICKET |o--o{ NOTIFICATION : about
    STAFF |o--o{ SAVED_REPLY : writes
    QUEUE |o--o{ SAVED_REPLY : kept_for
```

Each queue and its team share one of six fixed keys defined in `app/labels.py`. `QUEUE` is a logical entity with no table of its own, and other tables store the key.

| Record | Key data |
| --- | --- |
| `tickets` | Unique reference, source, optional unique import message ID, subject, contact email, digest of customer access token, original predictions, effective labels, initial and current queue, routing revision and reason, status, optional assignee, SLA deadline, intake and first reply timestamps |
| `messages` | Ticket, author and role, visibility, body, timestamp. Support customer posts, public staff replies, and internal notes |
| `routing_rules` | Name, match criteria, priority, enabled flag, and target queue |
| `routing_settings` | Triage confidence threshold and current rule revision |
| `routing_reviews` | Ticket, reviewer, judged correct queue for initial intake, reason, timestamp. Use the latest qualifying review per ticket for accuracy |
| `audit_events` | Actor or system, ticket if applicable, event, detail with previous and new values or the reason, timestamp. Also records people, team, and settings changes |
| `staff` and `sessions` | Unique login, display name, password hash, role, owner, active, and must-change-password flags, session digest and expiry |
| `team_members` | Person, team key, and `lead` or `member` role |
| `ticket_shares` | Ticket, team with read access, who shared it or empty for a share rule, reason, timestamp |
| `share_rules` | Optional language, category, and urgency conditions, team to share with, enabled flag |
| `approvals` | Ticket, asked team, requester, request text, status, decider, decision note, timestamps |
| `notifications` | Recipient, optional ticket, body, created and read timestamps |
| `saved_replies` | Title, body, writing form (language and script), optional category, optional team, author, created and updated timestamps. Migration 005 adds 25 starter replies |

## Intake contract and customer delivery

- Both intake channels call the same ticket creation routine. Validate UTF-8 text, require a nonempty subject and body, and enforce size limits. A JSON batch has the shape `{"messages": [{"message_id": "mail-001", "from": "customer@example.com", "subject": "Cannot sign in", "body": "My account is locked."}]}`. An import retry with the same message ID returns the existing ticket number for identical data and a conflict for changed data. Each accepted row commits independently.
- A private thread link uses a random token independent of the reference. Store its digest, avoid logging the token, and render only public messages on customer routes. For repeat imports return the existing receipt number and indicate that the private link was issued on creation. Allow staff to issue a fresh link when needed and audit the action.
- Drafts use the corrected language and script when available. Give the model customer-visible messages only, without staff notes or customer email metadata. A timeout or invalid result appears as a clear error and leaves the reply composer editable. Draft generation never sends a message. A successful send writes the agent-edited text as a public message and updates SLA data in the same transaction.
- Use server-side role and team checks, hashed passwords, expiring cookie sessions, CSRF protection on session-backed writes, escaped plain-text message rendering, rate limits for public writes, and a limit on failed sign-ins (10 per username and 50 per address in 10 minutes, counted before the password check). The installation defaults to a local listener and the app exposes a health check with the schema version and classifier status. Model endpoints live in a settings file, with credentials read from the environment.

## Rules the database enforces

The application checks every rule first and shows a readable message. Migration `003_invariants.sql` repeats the critical rules as SQLite triggers and indexes, so a missed check, a script, or a race can't store a state that breaks them. A violation aborts the transaction, and the request ends with a logged server error instead of bad data.

| Rule | Enforced by |
| --- | --- |
| A ticket can't be resolved while an approval is pending | `tickets_resolve_needs_no_pending_approval` |
| An assignee is an active member of the team that owns the ticket | `tickets_assignee_in_owning_team` |
| Approvals go to another team, never Triage, on an unresolved ticket | `approvals_target_another_team` |
| At most one pending approval per ticket and team | `approvals_one_pending` unique index |
| An approval is decided once, and never by its requester | `approvals_decided_once`, `approvals_second_person` |
| There is one owner, who stays an active admin | `staff_single_owner` unique index, `staff_owner_stays_active_admin` |
| Only active staff join teams | `team_members_active_only` |

Migrations run in order at startup. Each one runs in its own write transaction and reads `user_version` again after taking the lock, so several processes starting at once apply each migration exactly once.

## Errors, logging, and health

- Domain code raises `Invalid` for something the person can fix, `Forbidden` when they may see a record but not act on it, and `NotFound` when they may not know it exists. Routes catch only `Invalid` and show it on the form. Anything else is a bug, which is logged with its traceback and shown as a plain 500 page.
- Malformed path ids return the 404 page. Malformed query values and oversized requests return HTML error pages, never raw JSON. Customer pages show errors in the customer's chosen language.
- Every request logs one line with a request id, which is also returned in the `X-Request-ID` header, plus the method, path, status, duration, and staff username. Query strings and customer link tokens are never logged.
- `/health` reports the database schema version, whether the classifier trained all three models, the configured draft model, and whether the sample dataset is present. It answers `degraded` without a classifier and HTTP 503 `down` when the database can't be read. It does not call the draft model, so a slow or missing model never makes the app look down.
- A crash inside a request still returns the request id and the security headers with the 500 page.

## Code layout

Route modules parse requests, check access, and render pages. Domain modules hold the rules and take an open write connection, so an action and its audit and notification rows commit together.

| Path | Responsibility |
| --- | --- |
| `app/main.py` | App factory, startup migrations and seeding, request logging, security headers, the temporary-password gate, and error pages |
| `app/web.py` | Shared request helpers: page rendering with the unread count, staff and CSRF checks, reloading the acting person inside a transaction, safe form readers, and rate limits |
| `app/routes/public.py` | Public form, customer thread, and health |
| `app/routes/account.py` | Sign-in, sign-out, and the Account page |
| `app/routes/tickets.py` | Queues, Take next ticket, and the ticket page: replies with a status, saved reply insertion, drafts, Show in English, settings and transfers, assignment, sharing, and approvals |
| `app/routes/replies.py`, `app/replies.py` | The saved replies page, and reply rules: writing-form script checks, team-only replies, and ordering for a ticket |
| `app/routes/admin.py` | JSON import, reports and the CSV export, routing rules, and share rules |
| `app/routes/people.py` | People and teams, and notifications |
| `app/teams.py` | Ticket access, assignment, transfer, sharing and share rules, approvals, notifications, and customer history |
| `app/people.py` | Accounts, team membership, owner and admin safeguards, and password changes |
| `app/auth.py` | Password hashing, sessions, seeded accounts, and rate limit counters |
| `app/intake.py`, `app/classification.py`, `app/routing.py` | Ticket creation, predictions, routing decisions, and saved routing rules |
| `app/tickets.py`, `app/sla.py`, `app/drafts.py`, `app/reports.py` | Conversations and ticket settings, SLA deadlines, model drafts and translations, and report figures and CSV rows |
| `app/display.py`, `app/customer_copy.py` | Template helpers (local times, writing form names, language tags for customer text) and the English, Hindi, and Bangla customer page text |
| `app/labels.py`, `app/audit.py`, `app/text.py` | The fixed queue, team, and label vocabulary, history entries, and input text cleaning |
| `app/db.py`, `migrations/` | Connections, transactions, and numbered migrations tracked with SQLite `user_version` |
| `app/errors.py` | `Invalid`, `NotFound`, and `Forbidden`, shown as a form error, a 404 page, and a 403 page |
