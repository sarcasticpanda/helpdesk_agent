# Cehpoint multilingual helpdesk

This workspace contains the build plan for the Cehpoint five-day assessment. Start here to understand the product, then use the implementation checklist to track the work. The installable application is still to be built.

## What we are building

A customer reports a problem through a web form or a support message arrives through a JSON import. The helpdesk gives the ticket a number, identifies its language and script, estimates its category and urgency, and puts it in a queue. An agent opens the ticket, checks the automated choices, edits a reply in the customer’s language, sends it to the customer’s private ticket thread, and resolves the ticket.

For example, a customer types `mera account hack ho gaya, please help`. The intended result is Hindi written in Latin script, category Security incident, urgency Urgent, and the Security queue. The agent can edit a Hinglish draft such as `Aapki report mil gayi hai. Hamari security team is par kaam kar rahi hai.` An uncertain message goes to Triage, where an agent decides where it belongs.

| Word in the brief | Meaning in the app |
| --- | --- |
| Ticket | One support case with a number, conversation, status, and history |
| Category | The kind of issue, such as billing or account access |
| Urgency | How soon the case needs attention |
| Queue | The team inbox that owns the case |
| Triage | The inbox where a human reviews uncertain cases |
| SLA timer | Time remaining until the first agent reply is due |
| Routing correction | An agent records the queue where the ticket should have gone |

## Read the plan

1. [Requirements and reviewer checks](docs/REQUIREMENTS.md) records what Cehpoint asked for, the grading rubric, and the portal schedule.
2. [Architecture and diagrams](docs/ARCHITECTURE.md) covers the customer and staff screens, data flows, database model, and routing rules.
3. [Dataset and evaluation](docs/DATA_AND_EVALUATION.md) covers the 600 labelled tickets, accuracy calculations, and reply review.
4. [Five-day implementation checklist](docs/superpowers/plans/2026-12-15-helpdesk.md) gives the build order, proposed file structure, and daily checks.

The first build milestone is one web form submission that creates a ticket and appears in a staff queue. That proves the path through the form, application, database, and agent screen before we add classification and drafting.
