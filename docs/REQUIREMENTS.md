# Assignment requirements

The live assessment and the pasted project brief describe a complete, installable helpdesk for Hindi, Bangla, and English. The live page supplies the scope headings, scoring rubric, dates, and portal submission instructions. The private assessment link stays out of the project files. [Cehpoint careers portal](https://www.cehpoint.co.in/app/careers.html#my-applications)

## Required product behavior

| Area | Required behavior | Reviewer can verify it by |
| --- | --- | --- |
| Intake | A public web form and email-style JSON import both create numbered tickets | Submit a new web ticket and import a new JSON message, then open both as staff |
| Understanding | Detect language and script, including romanised Hindi and Bangla. Predict category and urgency with confidence | Submit Hindi and Bangla in native and Latin scripts and inspect each prediction |
| Routing | Route by editable admin rules and send low-confidence tickets to Triage | Change a rule, submit a new matching ticket, then submit an ambiguous ticket |
| Security escalation | A report of a hacked account or ransomware is urgent and goes to Security | Submit fresh examples and check urgency, queue, and recorded routing reason |
| Agent workspace | Staff can browse queues, read threads, write internal notes, change status, and see SLA timers | Sign in as an agent, work an open ticket, and resolve it |
| Reply drafting | An LLM API or local model drafts a reply in the customer’s language. The agent edits it before sending | Generate a draft, change its text, send it, and verify the delivered text in the customer thread |
| Corrections and audit | Agent reroutes appear in ticket history and the routing accuracy report | Reroute with a reason, then check both views |
| Reports | Show ticket volumes by language and category, routing accuracy from agent corrections, and response times | Use known sample tickets and compare the displayed figures with their history |
| Access and configuration | Provide agent logins, roles, a reroute audit, and a settings file for model endpoints | Try admin and agent accounts, test route permissions, inspect the sample configuration |
| Reliability | Validate inputs, rate-limit the public form, and expose clear errors, logs, and health | Try an invalid import, trigger the form limit, and run automated tests |
| Installation | An independent reviewer installs from the README alone in under 15 minutes and can use sample and fresh data | Time a fresh install and run the main workflows using the release artifact |

Categories in the brief are Billing, Technical, Security incident, Account, and Other. The portal labels real email server integration, voice tickets, and additional languages out of scope. The urgency labels, SLA durations, and customer reply delivery mechanism are application design decisions.

## Submission calendar

| Day | Date in IST | What the portal expects |
| --- | --- | --- |
| 1 | Tue, 15 Dec 2026 | Day 1 report. The live portal says it is due today |
| 2 | Wed, 16 Dec 2026 | Day 2 report |
| 3 | Thu, 17 Dec 2026 | Day 3 report |
| 4 | Fri, 18 Dec 2026 | Day 4 report |
| 5 | Mon, 21 Dec 2026 | Final summary and submission link in the portal |

Daily reports ask what was done, what was learned or blocked, the next day’s plan, time spent, and a work link when available. Missed reports can be filed through the end of Day 5 and are marked late. Record actual work and hours.

The final Google Drive folder should be viewable by anyone with the link and contain the versioned source zip, README, and demo video. The zip should include the source, model and install configuration templates, all 600 labelled sample tickets, per-language accuracy results, README, and CHANGELOG. The project brief requests a **5–8 minute** video and the general portal instructions say **2–5 minutes**. Target **5:00** to meet both as written. The portal is the official submission record.

An English, Hindi, or Bangla speaker can check the corresponding sample labels where available. Day 5 specifically calls for a Hindi or Bangla speaker to review 20 drafted replies and for wording issues to be corrected. Record who reviewed which languages and scripts, the issues found, and the fixes made.

## Scoring rubric

| Criterion | Weight |
| --- | --- |
| Installation and end-to-end workflow | 25% |
| Usefulness and completeness for agents | 20% |
| Code quality and structure | 20% |
| User experience and quality of writing | 15% |
| Reliability, tests, and observability | 10% |
| Documentation and demo | 10% |

The brief sets a **95% language detection target on the sample set**, including romanised tickets. Publish the measured language, category, and urgency accuracy per language and show romanised results separately. The brief asks for category accuracy to be reported per language without supplying a numerical minimum.
