# TechPulse — Implementation Checklist (`TASKS.md`)

## V1
- [x] **M1 — Foundation & Database**: venv, deps, config, docs, Flask app factory, models, migrations, seed script
- [x] **M2 — Source Ingestion**: `SourceAdapter`, `RSSAdapter`, `APIAdapter` (CISA KEV, NIST NVD), `CollectorManager`, CLI runner
- [x] **M3 — Intelligence Pipeline**: Layer 1 filters, article dedup, multi-label classifier, TF-IDF event clusterer, deterministic importance scorer
- [x] **M4 — AI Explanations**: `LLMProvider` abstraction (Gemini/OpenAI/Mock), strict JSON & URL citation validator, retry-once, summary versioning
- [x] **M5 — Web Dashboard**: Corvus-inspired dark UI, all 11 pages, slide-over assessment drawer, Chart.js charts, REST API
- [x] **M6 — Notifications & WhatsApp**: 5-gate alerts, daily digest generator, WhatsApp Cloud API provider, webhook HMAC verification, test mode, delivery logs
- [x] **M7 — Personalization & Trends**: Interest weight sliders, trend velocity detector, weekly report, related-event discovery
- [x] **M8 — Reliability & Verification**: Scheduler file lock, SQLite backup/restore, 100-article evaluation benchmark, demo seed data, full pytest suite, live server smoke test

## V2 — Connected Technology Intelligence
- [x] **V2.1 — Data Models & Migration**: `Entity`, `EventEntity`, `EventRelation`, `ResearchPaper`, `AnomalySignal`, `UserFeedback` + Alembic migration `fab4646c4589`
- [x] **V2.2 — Knowledge Graph & LSA Backend**: `LsaSimilarityBackend`, deterministic entity extraction, cross-domain bridge discovery, graph JSON export
- [x] **V2.3 — Research-Paper Citation Analysis**: arXiv/DOI/GitHub extraction, OpenAlex & Semantic Scholar providers, citation velocity & impact score
- [x] **V2.4 — Anomaly Detection & Weak Signals**: `topic_burst`, `weak_signal`, `cross_domain_convergence`, `source_spike` detectors + lifecycle actions
- [x] **V2.5 — Adaptive Personalization & Study Queue**: Feedback weight learning, entity affinity ranking, "Worth Studying Next" queue
- [x] **V2.6 — Pipeline, Scheduler, UI & Verification**: `scripts/run_v2_analysis.py`, 4h scheduler job, `/graph`, `/signals`, `/study`, event detail enhancements, V2 REST API, full pytest suite

## V3 — Exports, CI/CD & Production Ops
- [x] **V3.1 — Exports & Briefings Console**: `app/services/export_service.py`, `/briefings`, `/api/export/{events.csv,events.json,digest.md,weekly.md}`
- [x] **V3.2 — Live Source Tester**: `POST /api/sources/<id>/test` dry-run endpoint + **Test** button on `/sources`
- [x] **V3.3 — Tooling, CI & Deployment**: `pyproject.toml`, `.github/workflows/ci.yml`, `Dockerfile`, `docker-compose.yml`, `scripts/start_techpulse.ps1`, `scripts/install_backup_task.ps1`
- [x] **V3.4 — V3 Tests & Verification**: `tests/test_v3_ops_and_exports.py`, 22-route live smoke test, phased commits & push

## V4 — FTS5 BM25 Search, Custom Watchlists & Strategic Synthesis
- [x] **V4.1 — Watchlist Schema & Migration**: `app/models/watchlist.py` (`WatchRule`, `WatchMatch`) + migration `fb007c9aedb1` + 3 seeded default watchlists
- [x] **V4.2 — FTS5 BM25 Search Engine**: `app/intelligence/search_engine.py`, `/search`, `/api/search`, `/api/search/reindex`
- [x] **V4.3 — Custom Watchlist Engine**: `app/intelligence/watchlist_engine.py`, `/watchlists`, `/api/watchlists*`
- [x] **V4.4 — Multi-Event Strategic Synthesizer**: `app/intelligence/synthesizer.py`, `/synthesis`, `/api/synthesis`, `/api/export/synthesis.md`
- [x] **V4.5 — V4 CLI, Tests & Verification**: `scripts/run_v4_reindex.py`, `tests/test_v4_search_watchlists_synthesis.py`, 26-route smoke test, phased commits & push

## V5 — Feed Auto-Discovery, Quarantine, Snapshots & Retention
- [x] **V5.1 — Schema & Migration**: `Source.consecutive_failures` + `BriefingSnapshot` (`b6d7e94a3650`), `events_fts*` excluded in `migrations/env.py`
- [x] **V5.2 — Feed Discovery & Quarantine**: `discover_feed_url()`, `POST /api/sources/discover`, **Discover** UI button, 5-failure auto-quarantine
- [x] **V5.3 — Briefing Snapshots**: `save_briefing_snapshot()`, `/briefings` archive, `POST /api/briefings/snapshot`, `GET /api/briefings/snapshots/<id>.md`
- [x] **V5.4 — Diagnostics, Retention & Tests**: `GET /api/diagnostics`, `scripts/prune_old_data.py`, `tests/test_v5_resilience_and_snapshots.py`, 27-route smoke test, push

## V6 — CVE Radar & System Operations Console
- [x] **V6.1 — CVE & KEV Radar**: `app/intelligence/cve_tracker.py`, `/cves`, `GET /api/cves`
- [x] **V6.2 — Ops Console & Source Recovery**: `/ops`, `POST /api/ops/backup`, `POST /api/ops/prune`, `POST /api/sources/<id>/reset`
- [x] **V6.3 — Tests & Verification**: `tests/test_v6_ops_and_cve_radar.py`, 30-route smoke test, commits & push

## V7 — OPML Portability & Delivery Audit API
- [x] **V7.1 — OPML 2.0 Import/Export**: `app/services/opml_service.py`, `/api/sources/export.opml`, `/api/sources/import.opml`, `/sources` UI button
- [x] **V7.2 — Delivery Audit & Tests**: `GET /api/notifications/logs`, `tests/test_v7_opml_and_delivery.py`, full pytest & push

## V8 — Study Annotations, Weekly Automation & API Explorer
- [x] **V8.1 — Saved Event Study Notes**: `POST /api/events/<id>/notes`, `/saved` inline notes UI
- [x] **V8.2 — Weekly Scheduler & API Explorer**: `job_weekly_snapshot`, `job_weekly_prune`, `/api-docs`, `tests/test_v8_notes_and_apidocs.py`

- [x] V9: Related Events API, Event Reading Triage (`unread`/`reading`/`reviewed`), 7-day Domain Velocity API, and Saved Events JSON/CSV export
- [x] V10: Domain Velocity UI cards on `/trends`, Export JSON/CSV buttons on `/saved`, and `POST /api/articles/ingest`
