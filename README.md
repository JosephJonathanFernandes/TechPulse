# TechPulse — Personal Technology Intelligence System

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/flask-3.1%2B-black.svg)](https://flask.palletsprojects.com/)
[![SQLite FTS5](https://img.shields.io/badge/sqlite-WAL%20%2B%20FTS5-003B57.svg)](https://www.sqlite.org/)
[![CI](https://github.com/JosephJonathanFernandes/TechPulse/actions/workflows/ci.yml/badge.svg)](https://github.com/JosephJonathanFernandes/TechPulse/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**TechPulse** is a CPU-only, event-centric personal technology intelligence system that monitors **AI**, **Cybersecurity**, **Quantum Computing**, **Computer Science**, **Emerging Tech**, and **Industry** developments. It deduplicates and clusters multi-source coverage into underlying **events**, computes deterministic explainable importance scores, builds a cross-domain knowledge graph, detects weak signals and topic bursts, and delivers briefings via a dark web dashboard and the official **Meta WhatsApp Cloud API**.

Designed to run smoothly on **Windows 11 (8 GB RAM, Intel i5, no GPU)** or in **Docker**.

---

## Key Capabilities

- **Event-Centric Ingestion (`app/collectors/`)**: 22 pre-configured RSS/Atom feeds and official JSON APIs (**CISA KEV**, **NIST NVD v2**), URL canonicalization, `robots.txt` compliance, per-source fault isolation, HTML `<link>` feed auto-discovery, 5-failure auto-quarantine, and **OPML 2.0** import/export.
- **Deterministic Intelligence Pipeline (`app/intelligence/`)**:
  - Multi-label domain & technical tag classification
  - TF-IDF & CPU-only LSA (`TruncatedSVD`) event clustering with false-merge guards
  - Explainable scoring (`I = 0.25N + 0.25T + 0.20P + 0.15C + 0.15R`) with confirmed critical security overrides and separate `verification_status`
  - **SQLite FTS5 BM25** full-text search (`/search`) with Porter stemming & snippet highlighting
  - **Knowledge Graph & Cross-Domain Discovery** (`/graph`) linking entities and domain intersections
  - **Research-Paper Citation Analysis & Study Queue** (`/study`) with opt-in OpenAlex / Semantic Scholar enrichment
  - **Statistical Anomaly Detection & Weak Signals** (`/signals`) + **CVE & KEV Radar** (`/cves`)
  - **Custom Watchlists** (`/watchlists`) & **Executive Strategic Synthesis** (`/synthesis`)
- **Optional Grounded AI Explanations**: Provider-abstracted LLM adapter (Gemini / OpenAI-compatible) enforcing strict JSON, source-URL citation allowlists, retry-once, and zero fabricated content when disabled.
- **Official WhatsApp Cloud API & Briefings**: 5-gate critical alert filtering, consolidated daily digests, HMAC-SHA256 webhook verification, safe local test mode, persistent `BriefingSnapshot` archive (`/briefings`), and CSV/JSON/Markdown exports.
- **Operations & Diagnostics (`/ops`)**: Live SQLite/WAL metrics, one-click hot backups, log retention pruning, and quarantined source recovery.

---

## Quick Start (Windows PowerShell)

```powershell
git clone https://github.com/JosephJonathanFernandes/TechPulse.git
cd TechPulse
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env

# Initialize database, seed 22 sources + tags + watchlists
.\.venv\Scripts\flask.exe --app app db upgrade
.\.venv\Scripts\python.exe scripts\seed_sources.py

# Optional: populate offline demo events & V2/V4 indexes
.\.venv\Scripts\python.exe scripts\seed_demo_data.py
.\.venv\Scripts\python.exe scripts\run_v4_reindex.py

# Launch dashboard (http://127.0.0.1:5000) + standalone scheduler
.\scripts\start_techpulse.ps1
```

Or run them in separate terminals:
```powershell
.\.venv\Scripts\python.exe app.py
.\.venv\Scripts\python.exe -m app.scheduler.scheduler
```

## Docker Deployment

```powershell
Copy-Item .env.example .env
docker compose up --build -d
```

Runs `web` (`127.0.0.1:5000`) and `scheduler` as separate containers sharing `./instance:/app/instance`.

---

## CLI & Operations Reference

| Command | Purpose |
|---|---|
| `.\.venv\Scripts\python.exe scripts\seed_sources.py` | Idempotently seed 22 sources, 23 tags, default user, and 3 watchlists |
| `.\.venv\Scripts\python.exe scripts\seed_demo_data.py` | Populate offline demo events, grounded summaries, and V2 graph |
| `.\.venv\Scripts\python.exe scripts\run_collection.py` | Run live collection + intelligence pipeline (`--category`, `--source-id`) |
| `.\.venv\Scripts\python.exe scripts\check_sources.py` | Dry-run connectivity & latency check across all enabled sources |
| `.\.venv\Scripts\python.exe scripts\run_v2_analysis.py` | Rebuild V2 knowledge graph, paper index, and anomaly signals |
| `.\.venv\Scripts\python.exe scripts\run_v4_reindex.py` | Rebuild SQLite FTS5 BM25 index and evaluate custom watchlists |
| `.\.venv\Scripts\python.exe scripts\generate_digest.py --dry-run` | Preview formatted daily briefing (`--send` queues/delivers) |
| `.\.venv\Scripts\python.exe scripts\evaluate_pipeline.py` | Run 100-article labeled benchmark (precision, recall, F1) |
| `.\.venv\Scripts\python.exe scripts\backup_db.py` | Online SQLite hot backup + integrity check (`--restore <file>`) |
| `.\.venv\Scripts\python.exe scripts\prune_old_data.py --dry-run` | Preview pruning of old logs & unlinked filtered articles |
| `.\.venv\Scripts\pytest.exe -v` | Run the full 55-test automated suite |

---

## Documentation

- [SPEC.md](SPEC.md) — Functional & non-functional requirements
- [ARCHITECTURE.md](ARCHITECTURE.md) — Modular monolith design, ER diagram, and V2 modules
- [ROADMAP.md](ROADMAP.md) — V1–V7 milestones
- [TASKS.md](TASKS.md) — Implementation checklist
- [SOURCE_POLICY.md](SOURCE_POLICY.md) — Source reliability rubric & verification policy
- [SCORING.md](SCORING.md) — Deterministic importance scoring methodology
- [TESTING.md](TESTING.md) — Test matrix & 100-article benchmark protocol
- [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [LICENSE](LICENSE)
