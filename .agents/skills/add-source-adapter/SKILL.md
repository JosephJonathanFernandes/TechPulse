---
name: add-source-adapter
description: >-
  Walks through registering a new RSS/Atom feed or official JSON API source in
  TechPulse without violating source quality or robots.txt policies. Use when
  adding news feeds, security advisory APIs, or new adapter formats under
  app/collectors/ and scripts/seed_sources.py.
---

# Add Source or API Adapter

## Steps

1. **Check policy compliance** in `SOURCE_POLICY.md`:
   - Prefer official RSS/Atom feeds or structured JSON APIs over HTML scraping.
   - Assign `reliability_score` (0–100) using the rubric in `SOURCE_POLICY.md` (gov/standards 92–100, lab blogs 85–94, societies/preprints 80–90, reputable journalism 74–85).

2. **For an RSS/Atom feed or generic JSON endpoint** (no adapter code needed):
   - Add an entry to `INITIAL_SOURCES` in `scripts/seed_sources.py` with `name`, `url`, `feed_url`, `adapter_type` (`"rss"` or `"api"`), `domain`, `category` (`AI`, `CYBERSECURITY`, `QUANTUM`, `COMPUTER_SCIENCE`, `EMERGING_TECH`, `INDUSTRY`), `collection_frequency_minutes`, and `reliability_score`.
   - Or add it live via the `/sources` UI or `POST /api/sources`.

3. **For a new structured JSON API format**:
   - Add a `_parse_<format>(self, payload, source) -> list[RawArticle]` method in `app/collectors/api_collector.py` and dispatch it from `APIAdapter.parse_payload`.
   - Normalize URLs with `canonicalize_url()`, strip HTML with `strip_html()`, and convert dates to UTC with `parse_timestamp_utc()` from `app/collectors/base.py`.

4. **Seed and test with mocked payloads** (never hit live external endpoints in pytest):
   - Add a unit test in `tests/test_collectors.py` covering parsing, canonicalization, and failure isolation.
   - Run:
     ```powershell
     .\.venv\Scripts\python.exe scripts\seed_sources.py
     .\.venv\Scripts\pytest.exe -v tests/test_collectors.py tests/test_deduplication.py
     ```
