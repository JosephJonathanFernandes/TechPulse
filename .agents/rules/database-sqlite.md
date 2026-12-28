---
trigger: glob
globs:
  - "app/models/**/*.py"
  - "migrations/**/*.py"
description: SQLAlchemy ORM and SQLite migration rules for TechPulse.
---

# Database and SQLite Rules

- Maintain strict separation between `Article` (one publisher's report) and `Event` (underlying development linked via `EventArticle`).
- Preserve audit history: never overwrite original `Article` rows, increment `Summary.version` on regeneration, and append new `EventScore` rows on re-scoring.
- Use `app.extensions.utcnow` for timestamp defaults (never `datetime.utcnow()`).
- Keep `EventRelation` undirected edges canonical (`min_id`, `max_id`) with unique `(source_event_id, target_event_id, relation_type)`.
- SQLite uses `render_as_batch=True` for Alembic migrations and enables `WAL`, `busy_timeout=5000`, and `foreign_keys=ON` only on file-backed DBs (`register_sqlite_pragmas()` in `app/extensions.py`).
- Explicitly initialize numeric column defaults (`0`, `0.0`) when constructing models that undergo arithmetic prior to `db.session.flush()`.
- Export every new model class from `app/models/__init__.py`.
