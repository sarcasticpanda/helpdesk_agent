# Changelog

## 1.0.0 — assessment release

First release for review. It contains everything in the development builds below:

- Ticket intake from a public web form in English, Hindi and Bangla, and from JSON import.
- Language, script, category and urgency detection with calibrated confidence. Hacked-account and ransomware reports always go to Security as urgent.
- Editable routing and share rules.
- Six teams with leads, team-scoped queues, transfers, sharing, optional cross-team approvals and notifications.
- Locally drafted replies that an agent edits before sending.
- Routing accuracy, volume and response-time reports.
- 600 labelled sample tickets, training-only rows, a blind fresh holdout, and a published accuracy report.
- Docker Compose and native Python installs from the README.

This release also changes the following:

- The version is 1.0.0 in `pyproject.toml`, the README and the release zip name.
- Reply drafts can use hosted OpenAI-compatible models such as Groq or Hugging Face, with up to three fallback models tried in order, for example Groq, then Hugging Face, then the local model. A model that is down, busy, rejects its key, or writes an unusable reply hands over to the next. The ticket page names the model that wrote the draft. Keys live in a local `.env` file, which native installs now load and which git and the release zip leave out.
- A ticket with no detail about the problem, such as "Please help" or "ekta somossa ache, phone koren", now goes to Triage. Before, calibrated scores could send it confidently to a team. None of the 1,065 labelled tickets is affected.
- The language picker on a form-error page now works, and Hindi and Bangla wording was made consistent (हिंदी, ग़लत, লিংকটি, বার্তা). Hindi and Bangla pages show 24-hour times.
- The release's own test suite passes outside a git checkout, and the README matches the screen labels.
- The README has a **Known limits** section, and the language review states that no human Hindi or Bangla speaker reviewed the drafts for this release.

## 0.3.0 — development build

- Hacked-account and ransomware reports now escalate in the spellings people really use: acc, a/c, id, आईडी, আইডি, एकाउंट, এ্যাকাউন্ট, hak, हेक, कब्जा with or without the nukta, ransomware misspellings in all three scripts, both word orders, takeovers described without the word "hack", and encrypted files with a ransom demand. Questions, training requests and denials such as "ransomware se kaise bache?" or "account hack hoy nai" no longer escalate.
- Routing coverage and accuracy improved on a blind set of 150 fresh tickets: category 62% to 76%, urgency 71% to 87%, and tickets sent to Triage from 71% to 26%. Training adds 8 more urgency phrasings per level, 15 new issue families (`data/training_extra.jsonl`), and 90 realistic tickets from bilingual AI tester agents (`data/tester_tickets.jsonl`). The 600 samples and the test split are unchanged.
- Confidence scores are calibrated on the validation split, and the default Triage gate is now 0.55. Migration 004 moves an untouched 0.45 to 0.55.
- Added the blind fresh holdout (`data/fresh_holdout.jsonl`) to the evaluation report, and `--extra` and `--holdout` options to `scripts.evaluate`.
- Reworded the Hindi and Bangla customer pages after a review by bilingual AI agents. For example, the "Open" status now reads as received (दर्ज हो गया, জমা হয়েছে) instead of "open like a shop", and form errors say what to do. Rate-limit, not-found and server errors, the page title, navigation label and description are now translated too.
- The customer page confirms that the ticket was received. A ticket written without picking a page language opens its receipt in the language it was written in.
- Message times show in the reader's own time zone and language, with UTC as the fallback.
- `/health` reports whether the classifier trained all three models. API documentation pages are no longer served, and HTTPS deployments send Strict-Transport-Security.
- Reply drafts follow rules from two rounds of review by bilingual AI agents of 20 Hindi and Bangla drafts (round 2 rated better on 15 of 20 by the second reviewer): write as the support team using aap or apni, use everyday words, believe the customer, acknowledge their deadline, never claim work was done or promise a time, feature or service, and use [AGENT: …] placeholders for unknown facts. Each writing form has two worked examples, and each category says what to ask for next. A draft that loops, uses the wrong script, answers a Hinglish or Banglish customer in English, or mixes Hindi and Bangla words is retried once and otherwise reported, so the agent does not get a broken draft.
- Fixed 20 issues found by a second multi-agent QA sweep of about 1,000 checks. For example, a transfer no longer records a routing correction by default, deeply nested import JSON is a form error, stuck approvals warn the requester, leads can't demote themselves, generating a draft keeps the agent's typed text, and invisible and bidi characters are stripped while Indic joiners stay.
- Added `scripts/package_release.py`, which builds the versioned source zip from tracked files with a SHA-256 checksum and refuses private or runtime files.
- Added the work log, the demo script, the language review record and the finishing plan to `docs/`.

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
