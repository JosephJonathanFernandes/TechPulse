---
trigger: glob
globs:
  - "app/intelligence/**/*.py"
description: Domain invariants for TechPulse intelligence, scoring, clustering, LLM summaries, and V2 analytics modules.
---

# Intelligence Engine Rules

- Keep all default pipelines **CPU-only** (`scikit-learn` TF-IDF / `TruncatedSVD`, deterministic regex/statistics). Optional `sentence_transformers` stays lazy-imported inside `EmbeddingSimilarityBackend`.
- Preserve the exact deterministic formula in `importance.py`: `0.25*N + 0.25*T + 0.20*P + 0.15*C + 0.15*R`. Never let an LLM override importance scores.
- Keep `verification_status` (`confirmed`/`reported`/`unverified`) strictly independent of publisher `credibility`. Unverified claims must never auto-escalate to `critical`.
- In `event_clusterer.py`, require exact CVE match or TF-IDF similarity **plus** distinguishing-token overlap (`GENERIC_STOP_TOKENS` excluded) and category compatibility so distinct stories sharing buzzwords do not merge.
- In `summarizer.py`, validate returned JSON against `validate_summary_payload()` and enforce that every citation URL exists in `allowed_urls`. On failure after retry, log to `AuditLog` and return `None` — never fabricate prose.
- In `deduplicator.py`, keep `from app.collectors.base import canonicalize_url` inside `is_duplicate_article()` to prevent circular imports.
- In `citation_analyzer.py`, keep OpenAlex/Semantic Scholar calls strictly opt-in behind `CITATION_ENRICHMENT_ENABLED` and guard nullable integer columns with `int(val or 0)`.
