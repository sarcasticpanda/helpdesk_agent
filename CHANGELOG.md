# Changelog

## 0.2.0 — development build

- Added six teams that match the queues, with leads and members, and a People and teams page where admins add people and leads manage their team's members.
- Added an owner account, one-time temporary passwords for new and reset accounts that must be changed before other work, an Account page, and deactivation that ends sessions and unassigns tickets.
- Limited queues and tickets to the teams a person works in, with Assigned to me, Unassigned, Shared with my teams, and Needs my approval views. Customer history and import results list only tickets the person can open.
- Added ticket assignment, and transfers with a required reason that keep the previous team's read access.
- Added ticket sharing with other teams and admin share rules. The default rule shares security incidents with the Account team.
- Added cross-team approvals. A pending approval pauses resolving until the asked team decides.
- Added in-app notifications for urgent tickets, transfers, assignments, shares, approvals, and customer follow-ups.
- Added numbered database migrations that upgrade an existing database on start, and the `security_lead` and `account_agent` sample accounts.
- Added database triggers that refuse resolving with a pending approval, assignees outside the owning team, approvals decided twice or by their requester, and changes that would demote the owner.
- Added request logging with request ids, a logged error page for unexpected failures, HTML error pages for malformed and oversized requests, and the schema version in `/health`.
- Changed the default draft model to `qwen3:4b-instruct` and send Ollama requests through its native chat API with a 4,096-token context, so drafts no longer fail with an 8 GB out-of-memory error. Hindi and Bangla drafts in native script are no longer cut off.
- Drafts no longer state refund periods, timelines, or fees that the thread does not mention, and a reply that opens by repeating the customer's message is trimmed, including when the model respells a word.
- Sending a reply or adding a note now shows a confirmation, and a draft that fails because the model is out of memory says so in plain words.
- Fixed 27 defects found by a multi-agent QA sweep and confirmed by independent verification, including withdrawn approvals that kept access, notifications about tickets a person could no longer open, a race between parallel migrations, and crashes on oversized ids.

## 0.1.0 — development build

- Added a responsive public support form, private customer threads, and staff ticket queues.
- Added Hindi, Bangla, and English classification with script detection, editable routing, and urgent Security escalation.
- Added staff sign-in, JSON intake, internal notes, status and SLA tracking, route review, and reports.
- Added configurable model-backed reply drafts and a manual composer.
- Added 600 reproducible synthetic tickets, a held-out evaluation, automated tests, and Docker Compose packaging.
