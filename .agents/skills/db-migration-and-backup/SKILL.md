---
name: db-migration-and-backup
description: >-
  Guides safe SQLAlchemy schema changes, SQLite hot backups, Alembic migrations,
  and integrity verification for TechPulse. Use when adding or modifying models
  in app/models/, updating migrations/, or backing up/restoring instance/techpulse.db.
---

# Database Migration and Backup

## Steps

1. **Back up the live SQLite database first** (online hot backup + `PRAGMA integrity_check`):
   ```powershell
   .\.venv\Scripts\python.exe scripts\backup_db.py
   ```
   Backups are written to `instance/backups/techpulse_<timestamp>.db`.

2. **Edit or add ORM models** under `app/models/` and re-export any new model class in `app/models/__init__.py` so Alembic autogenerate detects it.
   - Always use `default=utcnow` from `app/extensions.py`.
   - When constructing SQLAlchemy objects and computing derived fields *before* `db.session.flush()`, explicitly initialize numeric defaults (e.g., `citation_count=0`) to avoid `NoneType` arithmetic errors.

3. **Generate and apply the migration** (`render_as_batch=True` is already configured in `app/__init__.py`):
   ```powershell
   .\.venv\Scripts\flask.exe --app app db migrate -m "<short description>"
   .\.venv\Scripts\flask.exe --app app db upgrade
   ```
   Inspect the generated script under `migrations/versions/` before deploying.

4. **Verify**:
   - Confirm integrity:
     ```powershell
     .\.venv\Scripts\python.exe -c "from pathlib import Path; from scripts.backup_db import verify_sqlite_integrity; print(verify_sqlite_integrity(Path('instance/techpulse.db')))"
     ```
   - Run the test suite (in-memory SQLite + roundtrip backup/restore test):
     ```powershell
     .\.venv\Scripts\pytest.exe -v tests/test_reliability.py
     ```

## Rollback

Restore from the backup created in Step 1 (automatically removes stale `-wal`/`-shm` sidecars):
```powershell
.\.venv\Scripts\python.exe scripts\backup_db.py --restore instance\backups\<file>.db
```
