# Deskline multilingual helpdesk

<p align="center"><img src="docs/images/deskline-banner.png" alt="Deskline 1.2.0: a Hindi, Bangla and English helpdesk with automatic routing" width="860"></p>

<p align="center"><b>Built by Saubhagya Kashyap for the Cehpoint assessment: AI Engineering Intern (LLM Agents and Tool Use).</b><br>
A helpdesk that reads Hindi, Bangla and English, including Hinglish and Banglish, and sends every ticket to the right team on its own.</p>

## Demo video

A 6 minute walkthrough: install, a customer reporting a hacked account in Hinglish, the Security team replying, a JSON import in three languages, a reroute, reports and the admin pages.

[![Play the demo video](docs/images/ticket-security-urgent.jpg)](https://drive.google.com/file/d/1YjC0D1HFywI5_HzivsnNDXet9tYNlNXZ/view)

Click the picture to play the video. The source zip is [here](https://drive.google.com/file/d/1_RfJ5c0gr9dUsf0L85PB-u0OrQJ_G5-g/view).

## Why it stands out

1. **It understands how people really type.** Language detection is 600 out of 600 on the sample tickets, across English, Hindi, Bangla, Hinglish and Banglish. A general language library scores 0 out of 120 on Hinglish and on Banglish, because the words are written in English letters.
2. **Emergencies jump the queue.** A hacked account or ransomware report is marked Urgent and sent to the Security team with a 15 minute first-reply timer, in any of the five writing forms.
3. **It knows when it is unsure.** Tickets the model is not confident about go to Triage for a person to decide, instead of landing with the wrong team. The thresholds were tuned on validation data.
4. **People stay in charge.** The AI drafts a reply in the customer's own language and writing form, using Ollama or a hosted model with fallbacks. An agent edits it, and nothing is ever sent automatically.
5. **Every correction teaches the reports.** When an agent moves a ticket to another team, the reason is saved in the ticket history and counted in the routing accuracy report.
6. **A full product, not a script.** Customer portal in three languages with a guided chat and a private ticket link, staff queues with SLA counts, internal notes, saved replies, cross-team sharing and approvals, an email outbox, API keys and signed webhooks.
7. **Built to be checked.** One command installs it in about a minute. It ships with the 600 labelled tickets, a per-language accuracy report and an automated test suite. The pages were checked with axe: 0 accessibility violations in light and dark mode.

## Screenshots

| | |
| --- | --- |
| <img src="docs/images/customer-portal.jpg" alt="Customer support page with the guided chat" width="420"><br>**Customer page.** A guided chat asks for the problem, a subject and an email. No account needed. | <img src="docs/images/customer-portal-hindi.jpg" alt="The customer page in Hindi" width="420"><br>**In Hindi and Bangla too.** The whole page switches language with one click. |
| <img src="docs/images/ticket-security-urgent.jpg" alt="An urgent Hinglish security ticket with a reply and an internal note" width="420"><br>**Urgent security ticket.** Detected as Hinglish, classified as a security incident, routed to Security, with the model's confidence. | <img src="docs/images/queues.jpg" alt="Staff queues with SLA counts" width="420"><br>**Queues.** Overdue first replies, replies due soon, unassigned tickets and customers who wrote again. |
| <img src="docs/images/ticket-history-reroute.jpg" alt="Ticket history showing a reroute with its reason" width="420"><br>**History of every change.** A reroute from Triage to Account, who made it and why. | <img src="docs/images/reports.jpg" alt="Reports page" width="420"><br>**Reports.** Volume by writing form and category, response times and routing accuracy. |
| <img src="docs/images/import.jpg" alt="Import page for JSON tickets" width="420"><br>**Import.** Bring in emails as JSON. Each one is classified and routed. | <img src="docs/images/routing.jpg" alt="Routing rules page" width="420"><br>**Routing rules.** Admins edit the rules and the confidence below which tickets go to Triage. |
| <img src="docs/images/outbox.jpg" alt="Email outbox" width="420"><br>**Outbox.** Every email the helpdesk writes to customers. | <img src="docs/images/queues-dark.jpg" alt="Queues in dark mode" width="420"><br>**Dark mode.** One click, for long shifts. |

## Accuracy at a glance

| Writing form | Tickets | Language | Category | Urgency |
| --- | ---: | ---: | ---: | ---: |
| English | 120 | 100% | 90.8% | 85.0% |
| Hindi (Devanagari) | 120 | 100% | 89.2% | 83.3% |
| Hinglish | 120 | 100% | 94.2% | 88.3% |
| Bangla (Bengali script) | 120 | 100% | 93.3% | 85.0% |
| Banglish | 120 | 100% | 92.5% | 86.7% |
| **All** | **600** | **100%** | **92.0%** | **85.7%** |

These are on the full sample. On held-out tickets the model never saw, language stays at 100%, category is 80.0% and urgency is 56.7%. Uncertain cases go to Triage instead of a wrong team. The full tables, including validation, held-out and a fresh set written without seeing the training data, are in [docs/ACCURACY.md](docs/ACCURACY.md).

## About this project

Deskline (package `cehpoint-helpdesk`) is a self-hosted helpdesk for English, Hindi, and Bangla, including Hinglish and Banglish. It accepts web and JSON tickets, routes them to team queues, and supports editable replies, internal notes, status changes, SLA tracking, routing reports, and cross-team sharing and approvals. This is the `1.2.0` release for the Cehpoint assessment. See the [changelog](CHANGELOG.md) for what changed in each release.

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

## Install locally

### Docker Compose

Install [Docker Compose](https://docs.docker.com/compose/install/) and start its engine. In the extracted project directory, run:

```sh
docker compose up -d --build --wait
```

Open `http://127.0.0.1:8000` in a browser. The first start applies the database migrations, loads 600 labelled sample tickets, and creates four staff accounts. The database uses a persistent Docker volume. Retrieve the generated staff credentials locally:

```sh
docker compose exec helpdesk cat /runtime/staff-setup.txt
```

In Git Bash on Windows, put `MSYS_NO_PATHCONV=1 ` in front of that command, otherwise Git Bash rewrites `/runtime/...` into a Windows path and the file is not found.

### Native Python

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run:

```sh
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

The first start creates `.venv`, may download Python 3.12, trains the classifier, and loads the 600 sample tickets. This takes a minute or two, and later starts are faster. Wait for `Application startup complete`, then open `http://127.0.0.1:8000`.

For this installation, staff credentials are generated in `runtime/staff-setup.txt` and the database is `runtime/helpdesk.db`. Both files stay local. The server can be stopped with `Ctrl+C`.

### Staff accounts

Each line of the setup file holds a username and its password.

| Username | Use it to |
| --- | --- |
| `admin` | Manage people, teams, and rules, and work every ticket. This is the owner account |
| `agent` | Work tickets in all six team queues |
| `security_lead` | Lead the Security team |
| `account_agent` | Work as a member of the Account team |

## Enable model drafts

The default text model is `qwen3:4b-instruct`, the 4B Qwen3 model without a reasoning phase (about 2.5 GB). If [Ollama](https://ollama.com/) already runs on your computer, pull the model before trying Generate draft:

```sh
ollama pull qwen3:4b-instruct
```

Docker’s default model URL points to the host. Alternatively, run Ollama with Compose and point the app to the model container:

```sh
docker compose --profile local-model up -d ollama
docker compose exec ollama ollama pull qwen3:4b-instruct
```

Set `HELPDESK_MODEL_ENDPOINT=http://ollama:11434/v1/chat/completions` in a local `.env` file and then run `docker compose --profile local-model up -d --build --wait`. For native Python, copy `settings.example.toml` to `settings.toml`, edit the URL, model, and timeout, and restart. An OpenAI-compatible hosted endpoint can use the same settings. Pass provider credentials through `HELPDESK_MODEL_API_KEY` in the environment.

When the endpoint is Ollama (port 11434 or a host named `ollama`), the app calls Ollama's native chat API so it can cap the context window at 4,096 tokens. Without that cap, Ollama reserves the model's full context and a 4B model can need more than 8 GB of memory. Change the cap with `context_tokens` in `settings.toml` or `HELPDESK_MODEL_CONTEXT`. Set `provider` (or `HELPDESK_MODEL_PROVIDER`) to `ollama` or `openai` to choose the API yourself instead of the default `auto`.

### Hosted models and fallbacks (optional)

Drafts can use any OpenAI-compatible hosted model, such as Groq or Hugging Face Inference Providers, with the local model as a fallback. Put the keys in a `.env` file in the project folder. Git and the release zip leave this file out, Docker Compose reads it, and native installs load it on start. For example:

```sh
HELPDESK_MODEL_ENDPOINT=https://api.groq.com/openai/v1/chat/completions
HELPDESK_MODEL=<a Groq model id>
HELPDESK_MODEL_API_KEY=<your Groq key>
HELPDESK_FALLBACK_1_ENDPOINT=https://router.huggingface.co/v1/chat/completions
HELPDESK_FALLBACK_1_MODEL=<a Hugging Face model id>
HELPDESK_FALLBACK_1_API_KEY=<your Hugging Face token>
HELPDESK_FALLBACK_2_ENDPOINT=http://127.0.0.1:11434/v1/chat/completions
HELPDESK_FALLBACK_2_MODEL=qwen3:4b-instruct
```

A model that is down, busy, rejects its key, or writes an unusable reply hands over to the next one, and the ticket page says which model wrote the draft. With Compose, the local fallback endpoint is `http://host.docker.internal:11434/v1/chat/completions`. Hosted models receive the ticket thread, so use them only where sending ticket text to that provider is acceptable. Without a `.env` file, drafts use the local model only.

## Use the helpdesk

1. Open **Request support**, enter any valid email address, a subject and a message, and submit the ticket. Keep its private thread link for the customer view.
2. Use **Staff sign-in** as `agent`, who works in every team, and open **Queues**. The cards at the top count tickets whose first reply is overdue or due soon (in the last 30% of the reply time, the rows shown in amber), unassigned tickets, and customers who wrote again; select one to filter the list. Enter the ticket number under **Search**, which also searches message text. A reported hacked account or ransomware case should appear as Urgent in Security. **Take next ticket** assigns you the unassigned ticket in your teams whose first reply is due soonest.
3. Open the ticket. Under **Ownership**, open **Transfer to another team**, pick the team in **Send to**, and fill in **Reason for the transfer**. Answer **Was the first route right?**: say yes when the first team was right and the case simply needs another team (a handoff), or no when the first route was a mistake (a routing correction, counted in Reports).
4. Select **Show in English** under a Hindi or Bangla message to read it in English (only staff see this). Start the reply from a **Saved reply** in the customer's writing form (select **Insert**) or **Generate draft**, edit it, and select **Send reply**; the list next to it can also set the ticket to waiting or resolved in the same step. Open the private thread link to see the exact customer-visible reply. Choose **Internal note** above the message box for staff-only messages. What you type stays in the browser until it is sent.
5. Use **Reports** to see tickets by team, writing form and category, first reply times against the targets, and routing reviews, and select **Download CSV** for a spreadsheet of the same tickets. Team members see only the tickets they can open. Sign in as `admin` to add or edit saved replies under **Replies**, and open **Routing** to edit routing rules, share rules, or the Triage confidence threshold.

6. Customers can come back without the private link: **My tickets** asks for their email address and sends a sign-in link that works for 30 minutes. With email off (the default), every customer email is kept in **Outbox** for admins, so open the link from there. Set the `HELPDESK_SMTP_` settings described in [docs/CUSTOMER_EMAIL.md](docs/CUSTOMER_EMAIL.md) to really send them.
7. Admins connect other systems under **Integrations**: a connection key for the ticket API ([docs/API.md](docs/API.md)) and signed webhooks that forward staff replies.
8. The app is light by default. **Dark mode** at the bottom of the sidebar switches the staff and customer pages to dark in that browser.

Use **Import** to upload or paste a batch of up to 100 UTF-8 messages. An identical retry of a previously imported `message_id` returns the same ticket number.

```json
{
  "messages": [
    {
      "message_id": "mail-001",
      "from": "customer@example.com",
      "subject": "Cannot sign in",
      "body": "My account is locked."
    }
  ]
}
```

## Teams walkthrough

Each queue belongs to a team, and staff open only their teams' tickets. Use a second browser or a private window so two accounts can stay signed in.

1. Submit a fresh ticket on the **Request support** form with any subject and the message `mera account hack ho gaya, please help`.
2. Sign in as `security_lead`. The ticket is Urgent in the Security queue and in **Notifications**. Open it, choose **Security lead** under **Assign to**, and select **Assign**.
3. Sign in as `account_agent` in the other window. The ticket appears under **Shared with my teams**, because the default share rule shares security incidents with the Account team. The Account team can read it and add internal notes.
4. As `security_lead`, open the approval box under **Other teams** (it reads **Another team must sign off first? Request approval**), choose Account, describe what to confirm, and select **Request approval**. The Resolved status is now disabled.
5. As `account_agent`, open the ticket from **Needs my approval** and select **Approve**. Declining requires a note.
6. As `security_lead`, select **Resolved** in the status buttons under the reply box.
7. Sign in as `admin`, open **People**, and use **Add person** to create an account in a team. Its temporary password is shown once, and the person chooses a new one when they first sign in.

[Teams, people, and cross-team work](docs/TEAMS_AND_ACCESS.md) has the full access rules.

## Configure, verify, and troubleshoot

- Set `HELPDESK_SEED_SAMPLES=0` before the first start for an empty installation with only the `admin` and `agent` accounts. Keep the sample data for assessment review. In PowerShell, set a variable with `$env:HELPDESK_SEED_SAMPLES = '0'` before the `uv run` command. In Git Bash, put it in front of the command.
- Set `HELPDESK_<USERNAME>_PASSWORD` before the first start to supply your own password for an account, for example `HELPDESK_ADMIN_PASSWORD` or `HELPDESK_SECURITY_LEAD_PASSWORD`. Generated credentials are written only to the setup file. An existing database keeps its current accounts.
- The local install binds to loopback. A shared pilot needs an HTTPS endpoint and `HELPDESK_SECURE_COOKIES=1`. Set it in the native Python environment or Compose `.env` file.
- Sign-in and form limits count requests per client address. Behind an HTTPS reverse proxy, add `--forwarded-allow-ips` with the proxy's address to the uvicorn command, so each client keeps its own address. Without it, every client shares the proxy's address and its limits. Never list an address that clients can reach directly, because a client could then choose its own address with the `X-Forwarded-For` header.
- `/health` on the port you started, for example `http://127.0.0.1:8000/health`, checks app and database startup and whether the classifier trained. If drafting fails, check the model endpoint, model name, and model pull. The ticket editor still accepts manual replies.
- Run `docker compose logs helpdesk` when Compose fails to start. If port 8000 is occupied, set `HELPDESK_PORT=8876` in a local `.env` file and open `http://127.0.0.1:8876`. For native Python, change the `--port` argument.
- Run `uv run --locked python -m pytest` for the automated tests and `uv run --locked python -m scripts.evaluate` for the dataset evaluation.

Use `docker compose down` to stop and uninstall the Compose containers while retaining their volumes. Back up the database before using `docker compose --profile local-model down --volumes`, which also removes the stored data and model volumes. For native Python, stop the process and remove the extracted directory after backing up `runtime/` if you need to retain tickets.

## Known limits

1. Category accuracy is lower on realistic text than on the synthetic samples: 76% on 150 fresh tickets written without seeing the training data, against 92% on the 600 samples. Banglish is the weakest form at 63%. Uncertain tickets go to Triage, and agent transfers show up in the routing accuracy report.
2. With the default 4B local model, every draft needs reading and editing, and Banglish drafts are often blocked as unusable. A hosted model gives faster and better drafts (see **Hosted models and fallbacks**).
3. No human Hindi or Bangla speaker reviewed the drafted replies, the 20 saved replies in Hindi, Hinglish, Bangla and Banglish, or the customer pages for this release. Bilingual AI reviewer agents did, and their findings are in the language review below.
4. **Show in English** uses the same models as drafts, so it needs a local or hosted model. It translates the first 2,000 characters of a message and says so when a message is longer. Check names and numbers against the original.
5. If a customer sends the support form, goes back in the browser and sends it again, they get two tickets. Agents can resolve the copy, and the customer history on the ticket page shows both.

## Design and evaluation

1. [Requirements and reviewer checks](docs/REQUIREMENTS.md) records what Cehpoint asked for, the grading rubric, and the portal schedule.
2. [Architecture and diagrams](docs/ARCHITECTURE.md) covers the customer and staff screens, data flows, database model, routing rules, and code layout.
3. [Teams, people, and cross-team work](docs/TEAMS_AND_ACCESS.md) covers roles, ticket access, transfers, sharing, approvals, and notifications.
4. [Dataset and evaluation](docs/DATA_AND_EVALUATION.md) covers the 600 labelled tickets, the training-only rows, the blind fresh holdout, the Security rule, and reply review.
5. [Platform and model decisions](docs/PLATFORM_AND_MODELS.md) covers deployment, misspellings, code-switching, and the future speech pilot.
6. [Measured accuracy](docs/ACCURACY.md) reports full-sample, validation, held-out and fresh-holdout results per language, with romanised writing shown separately. Rebuild it with `uv run --locked python -m scripts.evaluate --holdout data/fresh_holdout.jsonl --output docs/ACCURACY.md`.
7. [Language review](docs/LANGUAGE_REVIEW.md) records the review of the customer pages and of 20 Hindi and Bangla drafts by bilingual AI reviewer agents. No human Hindi or Bangla speaker reviewed them for this release.
8. [Browser test record](docs/BROWSER_TEST.md) covers click-throughs of the customer and staff pages in all five writing forms, and the problems they found.
9. [Work log](docs/WORK_LOG.md) records what was done each day and how it was checked.
10. [Demo script](docs/DEMO_SCRIPT.md) is the five-minute walkthrough used for the video.
11. [Implementation plans](docs/superpowers/plans/) hold the original five-day plan and the finishing plan.

The data folder holds `tickets.jsonl` (the 600 labelled samples), `training_extra.jsonl` and `tester_tickets.jsonl` (training only), and `fresh_holdout.jsonl` (measurement only). Build the submission zip from a clean commit with `uv run --locked python -m scripts.package_release`.
