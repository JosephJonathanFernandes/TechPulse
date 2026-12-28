---
name: tune-intelligence-pipeline
description: >-
  Guides tuning and verifying classification rules, TF-IDF/LSA event clustering
  thresholds, deterministic importance scoring, V2 knowledge graph extraction,
  and anomaly detectors. Use when editing app/intelligence/ modules or calibrating
  precision, recall, or F1 metrics.
---

# Tune Intelligence Pipeline

## Steps

1. **Record baseline metrics** before editing any rule, regex, or threshold:
   ```powershell
   .\.venv\Scripts\python.exe scripts\evaluate_pipeline.py
   ```
   Target thresholds (enforced in `tests/test_reliability.py`):
   - `critical_alert_precision >= 0.90`
   - `clustering_precision >= 0.85`
   - `clustering_recall >= 0.80`
   - `classification_micro_f1 >= 0.85`
   - `duplicate_notification_rate == 0.0`

2. **Make targeted, principled changes** in the relevant module:
   - `app/intelligence/filters.py` — promo/spam patterns, age gate, high-priority signals.
   - `app/intelligence/classifier.py` — weighted category regexes & secondary tag rules.
   - `app/intelligence/event_clusterer.py` — `GENERIC_STOP_TOKENS`, `EventClusterer`, `TfidfSimilarityBackend`, `LsaSimilarityBackend`. Preserve exact CVE matching and distinguishing-token overlap safeguards.
   - `app/intelligence/importance.py` — deterministic factor weights & confirmed security override. Keep `verification_status` separate from `credibility`.
   - `app/intelligence/knowledge_graph.py` / `citation_analyzer.py` / `anomaly_detector.py` / `personalization.py` — V2 graph, citation, anomaly, and feedback logic.

3. **Run tests and re-evaluate** to confirm zero regressions:
   ```powershell
   .\.venv\Scripts\pytest.exe -v tests/test_classification.py tests/test_deduplication.py tests/test_scoring.py tests/test_v2_intelligence.py tests/test_reliability.py
   .\.venv\Scripts\python.exe scripts\evaluate_pipeline.py
   ```
   Note: `important_recall` can shift slightly if wall-clock time moves further past the fixed timestamps in `tests/data/labeled_articles_100.json`.

4. **Refresh derived V2 artifacts** on the local DB when changing graph, paper, or anomaly logic:
   ```powershell
   .\.venv\Scripts\python.exe scripts\run_v2_analysis.py
   ```
