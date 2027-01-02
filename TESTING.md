# TechPulse — Testing & Evaluation Strategy (`TESTING.md`)

## 1. Automated Pytest Suite
Run with:
```powershell
.\.venv\Scripts\pytest.exe -v
```

| Test Module | Coverage |
|---|---|
| `tests/test_collectors.py` | `RSSAdapter`, `APIAdapter` (CISA KEV, NIST NVD), source failure isolation, `CollectionRun` persistence |
| `tests/test_deduplication.py` | URL canonicalization, title/content hashing, zero duplicate re-imports, clustering consolidation vs false-friend separation |
| `tests/test_classification.py` | Multi-label primary categories across all 6 domains, secondary tags, promotional filtering |
| `tests/test_scoring.py` | Formula exactness, determinism, explanation persistence, score history, security override, verification separation, interest weight impact |
| `tests/test_summaries.py` | Strict JSON schema validation, hallucinated URL rejection, retry-once, no fabrication on double failure, versioning |
| `tests/test_notifications.py` | 5-gate alert filtering, idempotency + cooldown, daily digest formatting, WhatsApp Cloud API retry/backoff, `DeliveryLog`, webhook challenge & HMAC verification, test mode |
| `tests/test_routes.py` | All 11 V1 dashboard pages, search/filters, save toggle, manual merge/split, source CRUD/toggle, alert acknowledgment, digest preview, webhook routes |
| `tests/test_reliability.py` | Single-instance scheduler lock, SQLite backup/restore roundtrip, 100-article evaluation benchmark thresholds, no-secret static scan |
| `tests/test_v2_intelligence.py` | V2 entity extraction, `LsaSimilarityBackend`, cross-domain bridges & graph export, mocked OpenAlex/Semantic Scholar citation enrichment, 4 anomaly detectors + ack/dismiss, adaptive feedback & study queue, `/graph`, `/signals`, `/study` pages and V2 JSON APIs |
| `tests/test_v3_ops_and_exports.py` | CSV/JSON/Markdown export endpoints, `/briefings` page, dry-run `POST /api/sources/<id>/test` (no DB writes), presence of `pyproject.toml`, CI workflow, Docker & Windows ops scripts |
| `tests/test_v4_search_watchlists_synthesis.py` | SQLite FTS5 BM25 search & CVE sanitization, `WatchRule` CRUD & `any`/`all` matching, idempotent `WatchMatch` creation, strategic synthesis & evidence trail Markdown export, `/search`, `/watchlists`, `/synthesis` pages |
| `tests/test_v5_resilience_and_snapshots.py` | HTML `<link rel='alternate'>` feed discovery, 5-failure source auto-quarantine & recovery, `BriefingSnapshot` archive & `.md` download, `prune_database` retention, `GET /api/diagnostics` |
| `tests/test_v6_ops_and_cve_radar.py` | `build_cve_radar()` aggregation & sorting, `/cves` & `/api/cves`, `/ops` console, `POST /api/sources/<id>/reset`, `POST /api/ops/prune`, `POST /api/ops/backup` |
| `tests/test_v7_opml_and_delivery.py` | OPML 2.0 export/import roundtrip & idempotent duplicate skipping, `GET /api/notifications/logs` |
| `tests/test_v8_notes_and_apidocs.py` | Saved event personal study notes API & UI, `/api-docs` explorer, `job_weekly_snapshot` & `job_weekly_prune` |

## 2. 100-Article Labeled Evaluation Benchmark
Run with:
```powershell
.\.venv\Scripts\python.exe scripts\evaluate_pipeline.py
```

Dataset: `tests/data/labeled_articles_100.json` covering all 6 domains, multi-source event clusters, exact duplicates, false-friend keyword-sharing non-clusters, confirmed CVEs, unverified rumors, and promotional noise.

Target thresholds:
- Critical Alert Precision >= `0.90`
- Event Clustering Precision >= `0.85`
- Event Clustering Recall >= `0.80`
- Multi-label Classification Micro F1 >= `0.85`
- Duplicate Notification Rate == `0.0%`

- `tests/test_v9_related_triage_velocity.py`: Related events API, event triage, 7-day domain velocity, and saved events JSON/CSV export.
- `tests/test_v10_ui_and_ingest.py`: Trends velocity UI cards, saved export buttons, and manual article quick-ingest API.
