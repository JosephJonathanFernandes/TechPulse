# TechPulse — Personal Technology Intelligence System

TechPulse monitors AI, cybersecurity, quantum computing, computer science, emerging technologies, and industry developments from reliable RSS feeds and official APIs. It deduplicates coverage, clusters related articles into underlying **events**, computes deterministic explainable importance scores, optionally generates verifiable technical explanations via an LLM adapter, renders a dark intelligence dashboard, and delivers low-noise critical alerts and daily briefings via the official Meta WhatsApp Cloud API (with a safe local test mode).

Designed to run smoothly on **Windows 11, 8 GB RAM, Intel i5, CPU-only** with zero local GPU or heavy embedding models required.

## Quick Start (Windows PowerShell)

```powershell
cd c:\Users\Joseph\Desktop\projects\techpulse
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env

# Initialize database schema, seed 22 sources + tags + local user
.\.venv\Scripts\flask.exe --app app db upgrade
.\.venv\Scripts\python.exe scripts\seed_sources.py

# Optional: populate offline demo events to explore immediately
.\.venv\Scripts\python.exe scripts\seed_demo_data.py

# Start the web dashboard (http://127.0.0.1:5000)
.\.venv\Scripts\python.exe app.py
```

In a second terminal, run the standalone single-instance scheduler:

```powershell
cd c:\Users\Joseph\Desktop\projects\techpulse
.\.venv\Scripts\python.exe -m app.scheduler.scheduler
```

## Useful CLI Scripts

| Command | Purpose |
|---|---|
| `.\.venv\Scripts\python.exe scripts\seed_sources.py` | Idempotently seed 22 official RSS/API sources, taxonomy tags, and default local user |
| `.\.venv\Scripts\python.exe scripts\seed_demo_data.py` | Populate realistic offline events & verified summaries through the real pipeline |
| `.\.venv\Scripts\python.exe scripts\run_collection.py` | Execute a collection + classification + clustering + scoring cycle (`--category`, `--source-id`) |
| `.\.venv\Scripts\python.exe scripts\check_sources.py` | Dry-run connectivity & latency check across all enabled RSS/API sources |
| `.\.venv\Scripts\python.exe scripts\run_v2_analysis.py` | Rebuild V2 knowledge graph, cross-domain bridges, research paper index, and anomaly signals |
| `.\.venv\Scripts\python.exe scripts\run_v4_reindex.py` | Rebuild V4 SQLite FTS5 BM25 search index, evaluate custom watchlists, and summarize synthesis |
| `.\.venv\Scripts\python.exe scripts\generate_digest.py --dry-run` | Preview the formatted daily intelligence briefing (`--send` queues/delivers) |
| `.\.venv\Scripts\python.exe scripts\evaluate_pipeline.py` | Run the 100-article labeled benchmark and print precision, recall, and F1 |
| `.\.venv\Scripts\python.exe scripts\backup_db.py` | Hot-backup SQLite database with integrity check (`--restore <file>`) |
| `.\.venv\Scripts\python.exe scripts\prune_old_data.py --dry-run` | Preview pruning of old logs & unlinked filtered articles (`--days 90 --vacuum`) |
| `.\scripts\start_techpulse.ps1` | Launch both web dashboard and standalone scheduler cleanly on Windows 11 |
| `.\scripts\install_backup_task.ps1 -DryRun` | Preview daily Windows Scheduled Task backup registration |

## Docker Deployment (Optional Always-On)

```powershell
Copy-Item .env.example .env
docker compose up --build -d
```

Runs `web` (port `127.0.0.1:5000`) and `scheduler` as separate containers sharing `./instance:/app/instance`.

## Exports & Briefings (`/briefings`)

- `GET /api/export/digest.md` — Markdown daily briefing with clickable source links
- `GET /api/export/weekly.md` — Markdown weekly intelligence report
- `GET /api/export/events.csv` — CSV event export
- `GET /api/export/events.json` — JSON archive export
- `POST /api/sources/<id>/test` — Live dry-run source connectivity test (zero DB writes)

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```

## Optional LLM Technical Explanations

Set in `.env` (never commit `.env`):

```env
AI_ENABLED=true
AI_PROVIDER=gemini   # or openai (OpenAI-compatible endpoint)
AI_API_KEY=your-key
AI_MODEL=gemini-2.5-flash
```

When `AI_ENABLED=false`, TechPulse still works end-to-end with deterministic scoring and structured source facts — no fabricated AI prose is ever generated.

## Optional Official WhatsApp Cloud API

TechPulse uses Meta's official [WhatsApp Business Platform Cloud API](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview). By default `WHATSAPP_ENABLED=false` and `WHATSAPP_TEST_MODE=true`, so notifications are safely printed/logged locally.

```env
WHATSAPP_ENABLED=true
WHATSAPP_TEST_MODE=false
WHATSAPP_ACCESS_TOKEN=...
WHATSAPP_PHONE_NUMBER_ID=...
WHATSAPP_BUSINESS_ACCOUNT_ID=...
WHATSAPP_API_VERSION=v21.0
WHATSAPP_RECIPIENT=91XXXXXXXXXX
WHATSAPP_WEBHOOK_VERIFY_TOKEN=...
META_APP_SECRET=...
```

Webhook endpoints:
- `GET /api/webhooks/whatsapp` — Meta `hub.challenge` verification
- `POST /api/webhooks/whatsapp` — HMAC-SHA256 verified asynchronous delivery status updates

## Documentation

- [SPEC.md](SPEC.md) — Functional & non-functional requirements (F01–F09)
- [ARCHITECTURE.md](ARCHITECTURE.md) — System design, ER diagram, and processing pipeline
- [ROADMAP.md](ROADMAP.md) — Milestones M1–M8
- [TASKS.md](TASKS.md) — Implementation progress checklist
- [SOURCE_POLICY.md](SOURCE_POLICY.md) — Source quality, ethics, and verification policy
- [SCORING.md](SCORING.md) — Deterministic importance scoring methodology
- [TESTING.md](TESTING.md) — Test matrix and 100-article evaluation protocol
