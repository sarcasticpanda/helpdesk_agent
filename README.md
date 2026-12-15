# Deskline multilingual helpdesk

Deskline is a self-hosted helpdesk for English, Hindi, and Bangla, including Hinglish and Banglish. It accepts web and JSON tickets, routes them to staff queues, and supports editable replies, internal notes, status changes, SLA tracking, and routing reports. This is the `0.1.0` development build for the Cehpoint assessment.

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

Open `http://127.0.0.1:8000` in a browser. The first start applies the database schema, creates the `admin` and `agent` users, and loads 600 labelled sample tickets. The database uses a persistent Docker volume. Retrieve the generated staff credentials locally:

```sh
docker compose exec helpdesk cat /runtime/staff-setup.txt
```

### Native Python

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run:

```sh
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

For this installation, staff credentials are generated in `runtime/staff-setup.txt` and the database is `runtime/helpdesk.db`. Both files stay local. The server can be stopped with `Ctrl+C`.

## Enable model drafts

The default text model is `qwen3:4b`. If [Ollama](https://ollama.com/) already runs on your computer, pull the model before trying Generate draft:

```sh
ollama pull qwen3:4b
```

Docker’s default model URL points to the host. Alternatively, run Ollama with Compose and point the app to the model container:

```sh
docker compose --profile local-model up -d ollama
docker compose exec ollama ollama pull qwen3:4b
```

Set `HELPDESK_MODEL_ENDPOINT=http://ollama:11434/v1/chat/completions` in a local `.env` file and then run `docker compose --profile local-model up -d --build --wait`. For native Python, copy `settings.example.toml` to `settings.toml`, edit the URL, model, and timeout, and restart. An OpenAI-compatible hosted endpoint can use the same settings. Pass provider credentials through `HELPDESK_MODEL_API_KEY` in the environment.

## Use the helpdesk

1. Open **Request support** and submit a fresh ticket. Keep its private thread link for the customer view.
2. Use **Staff sign-in** and open **Queues**. Search for the ticket number. A reported hacked account or ransomware case should appear as Urgent in Security.
3. Open the ticket. Change the queue with a reason to report a routing correction. Use **Operational handoff only** when the initial queue was correct and the case simply needs another team.
4. Generate a draft, edit the reply, then send it. Open the private thread link to see the exact customer-visible reply. Use **Add internal note** for staff-only messages.
5. Use **Reports** to check routing reviews and response times. Sign in as `admin` to edit rules or the Triage confidence threshold.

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

## Configure, verify, and troubleshoot

- Set `HELPDESK_SEED_SAMPLES=0` before the first start for an empty installation. Keep the sample data for assessment review.
- Set `HELPDESK_ADMIN_PASSWORD` and `HELPDESK_AGENT_PASSWORD` before the first start to supply your own credentials. Generated credentials are written only to the setup file. An existing database keeps its current accounts.
- The local install binds to loopback. A shared pilot needs an HTTPS endpoint and `HELPDESK_SECURE_COOKIES=1`. Set it in the native Python environment or Compose `.env` file.
- `http://127.0.0.1:8000/health` checks app and database startup. If drafting fails, check the model endpoint, model name, and model pull. The ticket editor still accepts manual replies.
- Run `docker compose logs helpdesk` when Compose fails to start. If port 8000 is occupied, set `HELPDESK_PORT=8876` in a local `.env` file and open `http://127.0.0.1:8876`. For native Python, change the `--port` argument.
- Run `uv run --locked python -m pytest` for the automated tests and `uv run --locked python -m scripts.evaluate` for the dataset evaluation.

Use `docker compose down` to stop and uninstall the Compose containers while retaining their volumes. Back up the database before using `docker compose --profile local-model down --volumes`, which also removes the stored data and model volumes. For native Python, stop the process and remove the extracted directory after backing up `runtime/` if you need to retain tickets.

## Design and evaluation

1. [Requirements and reviewer checks](docs/REQUIREMENTS.md) records what Cehpoint asked for, the grading rubric, and the portal schedule.
2. [Architecture and diagrams](docs/ARCHITECTURE.md) covers the customer and staff screens, data flows, database model, and routing rules.
3. [Dataset and evaluation](docs/DATA_AND_EVALUATION.md) covers the 600 labelled tickets, accuracy calculations, and reply review.
4. [Platform and model decisions](docs/PLATFORM_AND_MODELS.md) covers deployment, misspellings, code-switching, and the future speech pilot.
5. [Measured accuracy](docs/ACCURACY.md) reports full-sample and held-out results.
6. [Five-day implementation checklist](docs/superpowers/plans/2026-12-15-helpdesk.md) tracks build and release work.
