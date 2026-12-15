# Helpdesk architecture

Use one Python FastAPI application with server-rendered Jinja templates and a SQLite database on a persistent volume. Docker Compose starts the app, applies database migrations, and loads the sample data and staff accounts. A configurable model adapter connects to a compact local model or a compatible LLM API. Validate the default local model and its download time on Day 1. This stack and the defaults below are proposed implementation choices.

## Screens and permissions

| Screen | Who can use it | Main work |
| --- | --- | --- |
| Submit ticket | Public | Enter a contact email, subject, and message. Receive a ticket number and a private thread link |
| Customer thread | Holder of the ticket’s private link | Read customer-visible messages and add a follow-up |
| Staff sign-in | Agent or admin account | Start an authenticated session |
| Queues | Agent or admin | Filter by queue and status. See ticket number, subject, language, urgency, status, and SLA state |
| Ticket detail | Agent or admin | Read thread and history, add internal notes, correct classifications or queue, generate and edit a draft, send, and change status |
| JSON import | Agent or admin | Upload a JSON batch and get a ticket number and private link for each accepted row, with row errors for rejected rows |
| Reports | Agent or admin | Filter by intake dates and view volumes, routing review coverage and accuracy, and first response times |
| Routing settings | Admin | Preview and save ordered rules, thresholds, and default queues. New tickets use the saved rules |

## Context DFD

This shows the data entering and leaving the helpdesk. Each labelled arrow represents data that crosses the application boundary.

```mermaid
flowchart LR
    C[Customer] -->|Ticket submission or follow-up| H((0. Helpdesk))
    H -->|Ticket number, private link and public replies| C
    A[Agent] -->|Sign-in, JSON import, edits, notes, corrections and replies| H
    H -->|Queues, ticket details, saved changes and reports| A
    M[Admin] -->|Sign-in and routing settings| H
    H -->|Saved rules and reports| M
    H -->|Language, script and customer-visible conversation| L[Draft model]
    L -->|Suggested reply| H
```

## Level 1 DFD

The application uses one database. The stores below group tables by responsibility.

```mermaid
flowchart LR
    C[Customer]
    A[Agent]
    M[Admin]
    L[Draft model]
    P1((1. Receive ticket))
    P2((2. Classify and route))
    P3((3. Work ticket))
    P4((4. Manage rules and reports))
    P5((5. Authenticate staff))
    D1[(D1 Tickets and messages)]
    D2[(D2 Queues and routing rules)]
    D3[(D3 Corrections and audit)]
    D4[(D4 Users and sessions)]
    C -->|Web submission| P1
    A -->|JSON import and session| P1
    P5 -->|Verified agent access| P1
    P1 -->|Accepted text and source| P2
    D2 -->|Active rules and thresholds| P2
    P2 -->|Initial category, urgency, confidence and queue| P1
    P1 -->|Ticket, receipt and first message| D1
    P1 -->|Initial routing decision| D3
    P1 -->|Ticket number and private link| C
    P1 -->|Import receipts and row errors| A
    C -->|Thread access and follow-up| P3
    P3 -->|Public messages| C
    A -->|Session, edits and reply actions| P3
    A -->|Credentials| P5
    M -->|Credentials| P5
    P5 -->|Sessions| A
    P5 -->|Sessions| M
    D4 -->|Users and session records| P5
    P5 -->|New or expired sessions| D4
    P5 -->|Verified role| P3
    P5 -->|Verified role| P4
    D1 -->|Queue and conversation data| P3
    D2 -->|Available queues for rerouting| P3
    D3 -->|Ticket history| P3
    P3 -->|Ticket details and action results| A
    P3 -->|Public conversation and target language| L
    L -->|Draft reply| P3
    P3 -->|Status, messages and notes| D1
    P3 -->|Corrections and audit events| D3
    M -->|Session and rule changes| P4
    A -->|Session and report filters| P4
    D2 -->|Queues and current rules| P4
    P4 -->|Saved rule revision| D2
    P4 -->|Routing-settings audit event| D3
    D1 -->|Ticket volumes and response timestamps| P4
    D3 -->|Reviewed initial routes| P4
    P4 -->|Reports| A
    P4 -->|Rules and reports| M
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
    SEC --> W[Save ticket, message and routing decision in one transaction]
    TRI --> W
    R --> W
    W --> N[Return ticket number and thread link]
    W --> A[Show ticket in agent queue]
```

- Language values are `en`, `hi`, and `bn`. Script values are `latin`, `devanagari`, `bengali`, and `mixed`. Weak evidence can produce an uncertain result for Triage. Identify romanised text by language evidence in the words, since all three languages can use Latin characters.
- Urgency levels are Normal, High, and Urgent. The initial confidence gate is `0.45`, selected from the synthetic validation sweep. These scores are estimates, and admins can adjust the threshold. See the [measured routing coverage](ACCURACY.md).
- Use a tested high-priority escalation for explicit compromise and ransomware reports. Cover native and romanised wording, reported or suspected compromise, and adjacent benign messages such as routine password resets or training questions. Keep the original predictions for evaluation and record the effective category and urgency applied by routing.
- Admin rules match any specified combination of language, script, category, and urgency. Evaluate them in priority order after the escalation and confidence checks. The category defaults are Billing → Billing, Technical → Technical, Security incident → Security, Account → Account, and Other → General. Store the rule revision and route reason at intake.
- Agents can confirm or correct the original routing decision, with the original queue retained. An operational handoff after correct routing is a separate event. A correction saves the ticket update, feedback, and audit event together.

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

Proposed first-response targets are four clock hours for Normal, one clock hour for High, and 15 minutes for Urgent. Store timestamps in UTC. Compute the deadline from `created_at` and the effective urgency. An urgency correction before the first reply recalculates the deadline from the original intake time. The first public agent reply freezes the measured response time and SLA outcome. Follow-ups and reopening preserve that first-response record. Drafts and internal notes leave it untouched. Show remaining time, overdue time, or the recorded SLA result.

## Entity relationship diagram

```mermaid
erDiagram
    USER ||--o{ SESSION : owns
    USER |o--o{ MESSAGE : writes
    USER ||--o{ ROUTING_REVIEW : records
    USER |o--o{ AUDIT_EVENT : performs
    QUEUE ||--o{ TICKET : currently_holds
    QUEUE ||--o{ TICKET : initially_received
    QUEUE ||--o{ ROUTING_RULE : targets
    ROUTING_RULE |o--o{ TICKET : matched_at_intake
    TICKET ||--|{ MESSAGE : contains
    TICKET ||--o{ ROUTING_REVIEW : has
    TICKET |o--o{ AUDIT_EVENT : concerns
```

| Record | Key data |
| --- | --- |
| `tickets` | Unique reference, source, optional unique import message ID, subject, contact email, digest of customer access token, original predictions, effective labels, initial and current queue, routing rule/revision and reason, status, SLA deadline, intake and first reply timestamps |
| `messages` | Ticket, author and role, visibility, body, timestamp. Support customer posts, public staff replies, and internal notes |
| `queues` and `routing_rules` | Stable queue keys, named match criteria, priority, active flag, target queue, and rule revision |
| `routing_reviews` | Ticket, reviewer, judged correct queue for initial intake, reason, timestamp. Use the latest qualifying review per ticket for accuracy |
| `audit_events` | Actor or system, ticket if applicable, event type, previous and new values, reason, timestamp |
| `users` and `sessions` | Unique login, password hash, staff role, session digest and expiry |
| `routing_settings` | Validated thresholds and category defaults under the current revision |

## Intake contract and customer delivery

- Both intake channels call the same ticket creation routine. Validate UTF-8 text, require a nonempty subject and body, and enforce size limits. A JSON batch has the shape `{"messages": [{"message_id": "mail-001", "from": "customer@example.com", "subject": "Cannot sign in", "body": "My account is locked."}]}`. An import retry with the same message ID returns the existing ticket number for identical data and a conflict for changed data. Each accepted row commits independently.
- A private thread link uses a random token independent of the reference. Store its digest, avoid logging the token, and render only public messages on customer routes. For repeat imports return the existing receipt number and indicate that the private link was issued on creation. Allow staff to issue a fresh link when needed and audit the action.
- Drafts use the corrected language and script when available. Give the model customer-visible messages only, without staff notes or customer email metadata. A timeout or invalid result appears as a clear error and leaves the reply composer editable. Draft generation never sends a message. A successful send writes the agent-edited text as a public message and updates SLA data in the same transaction.
- Use server-side role checks, hashed passwords, expiring cookie sessions, CSRF protection on session-backed writes, escaped plain-text message rendering, and rate limits for public writes. The installation defaults to a local listener and the app exposes health and model-readiness status. Model endpoints live in a settings file, with credentials read from the environment.
