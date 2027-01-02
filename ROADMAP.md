# TechPulse — Development Roadmap (`ROADMAP.md`)

## V1 — Core Personal Intelligence System (Complete)
| Milestone | Name | Priority | Completion Criterion |
|---|---|---|---|
| **M1** | Foundation & Database | Essential | Flask app factory boots cleanly, SQLAlchemy models & Alembic migrations work, 22 sources seeded. |
| **M2** | Source Ingestion | Essential | RSS and official API adapters work with UTC normalization, dedup, `CollectionRun` logs, and fault isolation. |
| **M3** | Intelligence Pipeline | Essential | Multi-label classification, TF-IDF event clustering (without false merges), and deterministic explainable scoring. |
| **M4** | AI Explanations | Essential | Provider-abstracted LLM adapter, strict JSON + citation validation, retry-once, summary versioning, zero fabrication. |
| **M5** | Web Dashboard | Essential | All 11 dark-UI dashboard pages + quick drawer + search/filters + manual merge/split + REST API usable without WhatsApp. |
| **M6** | Notifications & WhatsApp | Essential | 5-gate alert pipeline, daily digest generator, official WhatsApp Cloud API adapter, webhook verification, test mode, `DeliveryLog`. |
| **M7** | Personalization & Trends | Enhancement | Topic interest weight sliders feeding `R`, trend velocity detection, weekly report, related-event discovery. |
| **M8** | Reliability & Deployment | Essential | Pytest suite green, 100-article evaluation benchmark, single-instance scheduler lock, SQLite hot backup/restore, security review. |

## V2 — Connected Technology Intelligence (Complete)
| Milestone | Name | Completion Criterion |
|---|---|---|
| **V2.1** | Knowledge Graph & Cross-Domain Discovery | `Entity`, `EventEntity`, `EventRelation` models, deterministic entity extraction, explicit cross-domain bridges (`QUANTUM ↔ CYBERSECURITY`, `AI ↔ CYBERSECURITY`, etc.), interactive Canvas `/graph` page & `/api/graph`. |
| **V2.2** | CPU-Only Semantic LSA Similarity | `LsaSimilarityBackend` (`TfidfVectorizer` + `TruncatedSVD`) alongside optional `EmbeddingSimilarityBackend`. |
| **V2.3** | Research-Paper Citation & Study Analysis | `ResearchPaper` model, arXiv/DOI/GitHub extraction, opt-in OpenAlex & Semantic Scholar enrichment, impact score & velocity. |
| **V2.4** | Advanced Anomaly Detection & Weak Signals | 4 statistical detectors (`topic_burst`, `weak_signal`, `cross_domain_convergence`, `source_spike`), `/signals` console & ack/dismiss API. |
| **V2.5** | Adaptive Personalization & Study Queue | `UserFeedback` loop updating `UserInterest` weights, entity affinity ranking, `/study` "Worth Studying Next" queue. |

## V3 — Exports, CI/CD & Production Ops (Complete)
| Milestone | Name | Completion Criterion |
|---|---|---|
| **V3.1** | Exports & Briefings Console | `export_service.py` (CSV/JSON/Markdown), `/briefings` page, `/api/export/*` download routes. |
| **V3.2** | Live Source Connection Tester | `POST /api/sources/<id>/test` dry-run endpoint and **Test** button on `/sources`. |
| **V3.3** | CI/CD, Tooling & Deployment | `pyproject.toml` (`pytest` + `ruff`), `.github/workflows/ci.yml` (Ubuntu + Windows matrix), `Dockerfile`, `docker-compose.yml`, `scripts/start_techpulse.ps1`, `scripts/install_backup_task.ps1`. |

## V4 — Full-Text Search, Custom Watchlists & Strategic Synthesis (Complete)
| Milestone | Name | Completion Criterion |
|---|---|---|
| **V4.1** | SQLite FTS5 BM25 Search | `search_engine.py` with Porter stemming, CVE-safe sanitization, snippet highlighting, `/search`, `/api/search`, `/api/search/reindex`. |
| **V4.2** | Custom Watchlists | `WatchRule` & `WatchMatch` models + migration `fb007c9aedb1`, `watchlist_engine.py` (`any`/`all`, domain/score filters, alert escalation), `/watchlists`, `/api/watchlists*`. |
| **V4.3** | Multi-Event Strategic Synthesis | Deterministic `synthesizer.py` with posture, action items, cross-domain bridges, domain summaries & full evidence trail, `/synthesis`, `/api/synthesis`, `/api/export/synthesis.md`. |

## V5 — Feed Auto-Discovery, Quarantine, Snapshots & Retention (Complete)
| Milestone | Name | Completion Criterion |
|---|---|---|
| **V5.1** | Feed Auto-Discovery | `discover_feed_url()` + `POST /api/sources/discover` + **Discover** button on `/sources`. |
| **V5.2** | Source Auto-Quarantine | `Source.consecutive_failures` tracking (migration `b6d7e94a3650`), auto-disable after 5 consecutive failures with `AuditLog` audit trail. |
| **V5.3** | Briefing Snapshots | `BriefingSnapshot` archive, `POST /api/briefings/snapshot`, `GET /api/briefings/snapshots/<id>.md`, `/briefings` archive table. |
| **V5.4** | Diagnostics & Retention | `GET /api/diagnostics` and `scripts/prune_old_data.py` (`--days 90 --dry-run --vacuum`). |

## V6 — CVE Radar & System Operations Console (Complete)
| Milestone | Name | Completion Criterion |
|---|---|---|
| **V6.1** | CVE & KEV Security Radar | `cve_tracker.py`, `/cves`, `GET /api/cves` aggregating CVEs, CVSS, KEV, and active-exploitation flags. |
| **V6.2** | System Ops & Source Recovery | `/ops` console, `POST /api/ops/backup`, `POST /api/ops/prune`, `POST /api/sources/<id>/reset`. |

## V7 — OPML Portability & Delivery Audit API (Complete)
| Milestone | Name | Completion Criterion |
|---|---|---|
| **V7.1** | OPML 2.0 Import / Export | `opml_service.py`, `GET /api/sources/export.opml`, `POST /api/sources/import.opml`, **Export OPML** button on `/sources`. |
| **V7.2** | Delivery Audit API | `GET /api/notifications/logs` exposing queued/sent/test-logged notifications and `DeliveryLog` history. |

## V8 — Study Annotations, Weekly Automation & API Explorer (Complete)
| Milestone | Name | Completion Criterion |
|---|---|---|
| **V8.1** | Saved Event Study Notes | `POST /api/events/<id>/notes` and inline editable study notes on `/saved`. |
| **V8.2** | Weekly Scheduler Automation | `job_weekly_snapshot` & `job_weekly_prune` registered in `scheduler.py`. |
| **V8.3** | Interactive API Explorer | `/api-docs` page with live GET response inspector. |

- **V9 (Implemented)**: Related Events API (`GET /api/events/<id>/related`), Event Reading Triage (`POST /api/events/<id>/triage`), 7-day Domain Velocity API (`GET /api/trends/velocity`), and Saved Events JSON/CSV export (`GET /api/saved/export`).
- **V10 (Implemented)**: Domain Velocity cards on `/trends`, Saved Events JSON/CSV export buttons on `/saved`, and Manual Article Quick-Ingest API (`POST /api/articles/ingest`).
