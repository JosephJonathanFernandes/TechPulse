# TechPulse V1 — Specification (`SPEC.md`)

## 1. Purpose
TechPulse is a personal technology intelligence system that monitors high-signal developments across AI, cybersecurity, quantum computing, computer science, emerging technologies, and the technology industry. It filters noise, consolidates multi-source coverage into distinct **events**, calculates explainable deterministic importance scores, produces source-cited technical explanations, and delivers low-noise alerts and daily briefings through a web dashboard and official WhatsApp Cloud API.

## 2. Target Environment & Constraints
- OS: Windows 11
- Hardware: Intel i5, 8 GB RAM, no discrete GPU
- Runtime: Python 3 + Flask + SQLite (WAL mode) + APScheduler (separate process)
- Zero mandatory local LLMs or heavy embedding models

## 3. Functional Requirements

| ID | Feature | Summary |
|---|---|---|
| F01 | Source management | Configurable registry of 15–25 reliable RSS/API sources with domain, category, frequency, enabled flag, reliability score, last fetch, and error state. Add sources without code changes. |
| F02 | News ingestion | `SourceAdapter` interface with `RSSAdapter` and `APIAdapter` (CISA KEV, NIST NVD). UTC normalization, canonical URLs, `robots.txt` & rate-limit respect, failure isolation, `CollectionRun` audit records. |
| F03 | Classification | Multi-label primary categories (`AI`, `CYBERSECURITY`, `QUANTUM`, `COMPUTER_SCIENCE`, `EMERGING_TECH`, `INDUSTRY`) plus secondary technical tags (`LLM`, `AGENTS`, `CVE`, `QUANTUM_ERROR_CORRECTION`, etc.). |
| F04 | Duplicate & event detection | Article dedup via canonical URL, normalized title hash, and content hash. Event clustering via TF-IDF + cosine similarity + time window + distinguishing-token overlap safeguard. Manual merge/split supported. |
| F05 | Importance scoring | Deterministic `I = 0.25N + 0.25T + 0.20P + 0.15C + 0.15R` (0–100), explainable factor breakdown & history, confirmed high-severity security advisory override, credibility separated from verification status. |
| F06 | Technical explanations | Optional LLM adapter returning validated JSON answering 7 questions (what happened, technically new, how it works, why it matters, limitations, what to learn, what next). Strict fact vs interpretation separation, source URL citation check, retry-once, no fabricated fallback, versioned summaries. |
| F07 | Critical alerts | 5-gate eligibility (importance, credibility/verification, duplicate check, cooldown + daily cap, delivery enabled). Acknowledge/dismiss actions in dashboard. |
| F08 | Daily digest | One consolidated briefing targeting 5–10 substantial developments plus Today's Research Pick and Watchlist, formatted for dashboard and WhatsApp. |
| F09 | Web dashboard | Corvus-inspired dark UI with 11 V1 pages (Overview, News Feed, Event Details, AI, Cybersecurity, Quantum, Research, Trends, Saved, Sources, Settings) plus 3 V2 pages (`/graph`, `/signals`, `/study`), Chart.js visualizations, and JSON REST API. |
| F10 | V2 Connected Intelligence | Knowledge Graph & cross-domain discovery (`/graph`), CPU-only `LsaSimilarityBackend`, opt-in research-paper citation analysis (`/study`), 4 statistical anomaly/weak-signal detectors (`/signals`), and adaptive `UserFeedback` ranking. |

## 4. Non-Goals for V1
- General-purpose AI chatbot
- Social media scraping across all platforms
- Trading/investment recommendations
- Training custom language models
- Indiscriminate web scraping

## 5. Non-Functional Requirements
- **Traceability**: Every factual claim and summary cites original source URLs.
- **Reliability**: One source failure cannot crash collection; messaging failure cannot break the dashboard or intelligence engine; single-instance scheduler lock prevents duplicates.
- **Security**: No credentials in source code; `.env` excluded from Git; HMAC-SHA256 webhook verification; SQLite parameterized ORM queries; HTTP-only session cookies.
- **Maintainability**: Modular monolith with clean separation between collectors, intelligence, services, notifications, scheduler, and routes.
