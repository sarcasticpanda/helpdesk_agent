# Changelog

## 1.2.0: customer portal, email and integrations

New:

- **Customer portal**: the support form, the ticket page and My tickets are now a React app on top of the server pages. A guided chat asks for the problem, a subject and an email address one at a time, then shows the request to check before sending; the simple form is one click away. The ticket page refreshes by itself when the team replies. With scripts off, the server pages still work as before. Sending twice by a double click creates one ticket. See [docs/PORTAL.md](docs/PORTAL.md).
- **My tickets**: customers enter their email address and get a sign-in link for 30 minutes, then see and answer all their tickets. Tickets created in the same browser are listed on the support page.
- **Customer email and Outbox**: the receipt, every support reply, a replaced private link and the My tickets link are written as emails. With the `HELPDESK_SMTP_` settings they are sent; without them nothing is sent. Admins read every email under **Outbox**. Migration 007. See [docs/CUSTOMER_EMAIL.md](docs/CUSTOMER_EMAIL.md).
- **Integrations**: admins create connection keys for a ticket API under `/api/v1` and webhooks that forward staff replies, signed with a shared secret. The API guide opens from the Integrations page. Migration 006. See [docs/API.md](docs/API.md).
- **Generate draft** and **Show in English** show the assistant at work: the button says "Drafting a reply…" or "Translating…", and a line under the message box says what it is doing. Every form shows that it is sending and ignores a second click.
- **Dark mode** switch in the sidebar, kept per browser.

Changed:

- New look: light by default, with a pale green background and sidebar, one green accent, the Geist font and Phosphor icons. The ticket side panel is one panel, tags are neutral unless their colour means something, and the queue counts are one row of chips. The request form fits on one laptop screen.
- Queue filters fold behind **More filters** unless one is set, and the heading says which list is showing. Empty lists link to the next useful place.

## 1.1.0 — workspace and polish release

A redesign of every screen for agents working against reply deadlines, saved replies, English translation for agents, a new reports page with CSV export, and fixes from an audit of 1.0.0.

New:

- **Queues** show four counts at the top: first replies overdue, first replies due soon (in the last 30% of the reply time, the same rule that turns a row amber), unassigned tickets, and customers who wrote again. Each one filters the list, and they cover the person's own teams. The list sorts by reply due time, newest or urgency, filters by writing form, urgency, category and deadline, and the search also reads message text. **Take next ticket** assigns you the unassigned ticket in your teams whose first reply is due soonest.
- **Ticket page**: a fact bar with the labels, the model's confidence, the team, the owner and the reply clock; one message box for replies and internal notes; **Send reply** can also set the ticket to waiting or resolved in the same step (and nothing is sent if that status change is refused); typed text is kept in the browser until it is sent, remembers whether it was a reply or an internal note, and is cleared after a week or on sign-out; Ctrl+Enter sends. Staff see who wrote each reply and note. Customers never see staff names.
- **Saved replies**: 25 ready-made replies, five topics in each of the five writing forms (English, Hindi, Hinglish, Bangla, Banglish). The ticket page offers the ticket's own writing form and category first, and **Insert** adds the text below what the agent typed without sending anything. Admins add, edit and remove replies under **Replies**, can keep a reply for one team, and a reply in the wrong script for its writing form is refused. Migration 005 adds the table.
- **Show in English** translates one Hindi, Hinglish, Bangla or Banglish customer message for the agent, using the same models as drafts. Nothing is stored or shown to the customer.
- **Reports** show tickets received, open and overdue, first-response target met and median, routing accuracy without Triage, tickets by writing form and category, a writing form by category table, a team table, first response by urgency, and the latest routing corrections. **Download CSV** exports the same tickets with a guard against spreadsheet formulas. Team members see only tickets they can open.

Changed:

- New design for every staff and customer page, in light and dark: one stylesheet, one green accent, the same buttons, tags, notices, tables and disclosure markers everywhere, and layouts that work on a 390-pixel phone. The automated accessibility check (axe) finds no problems on any page.
- Routing, people, notifications, import, account, sign-in and error pages show each error inside the form it belongs to, keep what was typed, and move focus to it. The add-rule form is folded away until needed, and a rule needs a destination.
- The customer form explains what happens next, and the ticket page shows the ticket number, a status label for screen readers and the private link.
- Customer text written in Hindi or Bangla is marked with its language, so screen readers and fonts treat it correctly.
- On a phone, the four queue counts sit in one row, the less used filters fold under **More filters**, and the first ticket shows without scrolling. The report tables scroll sideways and can be reached with the keyboard.
- Removing a team member, a saved reply, or a routing or share rule asks first. Save notices show next to what was saved, in the team card or the saved reply, and take focus, also when the page opens at an anchor.
- People who see a ticket only because it was shared no longer get an ownership box they can't use, and a pending approval links straight to the decision.
- Switching the support form's language keeps what the customer typed. The customer page shows the status next to the ticket number and stops saying the request was received once the team has answered.
- The sign-in page links to the support form instead of to itself. Error pages offer sign-in, queues or the support form, depending on who is looking. Someone with a temporary password sees only Account and Sign out.

Fixed:

- A ticket that describes no problem, such as "Please help", now leaves category and urgency undetermined instead of guessing Urgent.
- More hacked-account reports reach Security as urgent: hacked email, social and payment accounts, hacked phones, laptops and websites, "I think I have been hacked" in all three scripts, unauthorised logins, and "my password was changed by someone". A report after a "What is this?" or "ye kya hai?" is no longer read as a question. Tips and learning, such as "a life hack for my phone" or "hack karna seekhna hai", don't escalate, and none of the 1,065 labelled tickets changed.
- Hindi and Bangla drafts were thrown away as "repeats itself", because words were split at every vowel sign. They now use the classifier's word splitter.
- Logs no longer contain customer ticket links, and a failed sign-in no longer logs the typed username. A server error page keeps its request id and security headers.
- `/health` reports when the database is down. The reply clock stops on tickets closed without a reply. Follow-ups on unassigned tickets notify the team. A replaced customer link survives a page refresh and opens in the ticket's language. Passwords of deactivated people can't be reset.
- Wording from two more bilingual AI reviews: Hinglish saved replies apologise with "hum maafi chahte hain", the crash reply asks for the phone model, and two Bangla error lines say what the English says.
- Sign-in limits counted every attempt from an address, so ten sign-ins in ten minutes, even good ones, locked out everyone behind that address. Now only failures count: 10 for one username or 50 for one address in 10 minutes, and a burst of parallel guesses can't get past that.
- A crafted address could add fake fields to the request log line. Logged paths are now percent-encoded.
- Reloading the page after a password reset issued a second temporary password. A failed edit on the People page lost the team changes that were typed.
- A team lead could add an admin to their team or remove one. Only admins can now. Deactivating someone takes them out of every team, the checkbox now says so, and an inactive person can't be put in a team.
- A Hinglish or Banglish message with an English subject, such as "Payment issue", was labelled English. Common Hinglish and Banglish grammar words now count as evidence. The measured accuracy is unchanged.
- A kept draft could come back as a reply after it was written as an internal note. Show in English keeps the message box's text, mode and next status.
- An internal note could hide a customer who was waiting for an answer. Labels set by the routing rules say Set by routing, approval requests are not offered on resolved tickets, and the Mixed or uncertain writing filter finds mixed-script tickets.
- Every CSV cell is quoted, so a semicolon can't start a formula. The "form sent more than expected" error is translated on customer pages, and the copy-link button says what to do when the browser can't copy.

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
