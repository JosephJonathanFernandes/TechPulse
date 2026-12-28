# TechPulse — System Architecture (`ARCHITECTURE.md`)

TechPulse is a **modular monolith** built around one foundational data modeling decision: **an article is a publisher's report; an event is the underlying development being reported.**

## 1. Layered Architecture

```mermaid
flowchart TD
    S["Source Layer (RSS Feeds, CISA KEV API, NIST NVD API)"] --> C["Ingestion Engine (SourceAdapter, RSSAdapter, APIAdapter, CollectorManager)"]
    C --> F["Layer 1: Filters & Article Deduplication"]
    F --> CL["Layer 2: Multi-label Classifier & Event Clusterer (TF-IDF + Cosine)"]
    CL --> SC["Layer 3: Deterministic Importance Scorer"]
    SC --> SUM["Layer 4: Optional LLM Technical Explainer (Versioned JSON)"]
    SC --> DB[("SQLite (WAL Mode) via SQLAlchemy")]
    SUM --> DB
    DB --> SVC["Services (Event, Alert, Digest, Trend)"]
    SVC --> WEB["Flask Web Dashboard + JSON API"]
    SVC --> NOTIF["NotificationManager -> Official WhatsApp Cloud API"]
```

## 2. Entity-Relationship Model

```mermaid
erDiagram
    SOURCES ||--o{ ARTICLES : publishes
    SOURCES ||--o{ COLLECTION_RUNS : logs
    ARTICLES }o--o{ EVENTS : "event_articles"
    EVENTS ||--o{ EVENT_SCORES : receives
    EVENTS ||--o{ SUMMARIES : has
    EVENTS ||--o{ ALERTS : triggers
    EVENTS ||--o{ EVENT_TAGS : classified
    TAGS ||--o{ EVENT_TAGS : categorizes
    USERS ||--o{ USER_INTERESTS : selects
    TAGS ||--o{ USER_INTERESTS : matches
    USERS ||--o{ SAVED_EVENTS : bookmarks
    EVENTS ||--o{ SAVED_EVENTS : saved
    USERS ||--o| USER_PREFERENCES : configures
    USERS ||--o{ NOTIFICATIONS : receives
    EVENTS ||--o{ NOTIFICATIONS : references
    NOTIFICATIONS ||--o{ DELIVERY_LOGS : records
    EVENTS ||--o{ EVENT_ENTITIES : mentions
    ENTITIES ||--o{ EVENT_ENTITIES : links
    EVENTS ||--o{ EVENT_RELATIONS : connects
    EVENTS ||--o{ RESEARCH_PAPERS : tracks
    USERS ||--o{ USER_FEEDBACK : rates
    EVENTS ||--o{ USER_FEEDBACK : receives
```

## 3. Process Separation & SQLite Concurrency
- **Web process**: `python app.py` serves Flask dashboard and REST API on `127.0.0.1:5000`.
- **Scheduler process**: `python -m app.scheduler.scheduler` runs APScheduler independently with an OS file lock (`instance/scheduler.lock` via `msvcrt.locking` on Windows, `fcntl.flock` on POSIX) preventing duplicate scheduler instances.
- **SQLite configuration**: `PRAGMA foreign_keys=ON; PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000;` enabled automatically on every file-backed SQLite connection so concurrent dashboard reads and scheduler writes operate safely without lock errors.

## 4. Folder Layout
```text
techpulse/
├── app.py                  # Flask entry point
├── config.py               # Environment configs
├── app/
│   ├── __init__.py         # App factory, filters, blueprints
│   ├── extensions.py       # SQLAlchemy, Migrate, logging, WAL hooks
│   ├── models/             # source, article, event, summary, user, notification, knowledge (V2)
│   ├── collectors/         # SourceAdapter, RSSAdapter, APIAdapter, CollectorManager
│   ├── intelligence/       # filters, deduplicator, classifier, event_clusterer (TF-IDF/LSA),
│   │                       # importance, summarizer, trend_detector, knowledge_graph (V2),
│   │                       # citation_analyzer (V2), anomaly_detector (V2), personalization (V2)
│   ├── services/           # News pipeline, events, alerts, digests
│   ├── notifications/      # NotificationProvider, WhatsApp Cloud API, templates
│   ├── scheduler/          # Standalone APScheduler jobs & single-instance lock
│   ├── routes/             # Dashboard, News, Events, Settings, REST API & webhooks
│   ├── templates/          # Corvus-inspired dark Jinja2 templates
│   └── static/             # CSS & vanilla JS
├── migrations/             # Flask-Migrate / Alembic schema migrations
├── scripts/                # Seed, collect, v2 analysis, digest, evaluate, backup CLI scripts
├── tests/                  # Pytest suite + 100-article labeled benchmark dataset
└── instance/               # Local SQLite DB, backups, logs, lockfile (gitignored)
```

## 5. V2 Connected Intelligence Modules
- `app/models/knowledge.py`: `Entity`, `EventEntity`, `EventRelation`, `ResearchPaper`, `AnomalySignal`, `UserFeedback`.
- `app/intelligence/knowledge_graph.py`: deterministic entity extraction, canonical undirected edges, cross-domain bridge rules, and `export_graph_payload()`.
- `app/intelligence/citation_analyzer.py`: arXiv/DOI/GitHub extraction, concept tagging, impact score, and opt-in `OpenAlexCitationProvider` / `SemanticScholarCitationProvider`.
- `app/intelligence/anomaly_detector.py`: 4 statistical detectors (`topic_burst`, `weak_signal`, `cross_domain_convergence`, `source_spike`).
- `app/intelligence/personalization.py`: feedback-driven `UserInterest` weight learning, entity affinity ranking, and "Worth Studying Next" queue.
- `LsaSimilarityBackend` in `app/intelligence/event_clusterer.py`: CPU-only `TfidfVectorizer` + `TruncatedSVD` semantic similarity backend.
