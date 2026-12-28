"""Shared Flask extensions, logging setup, UTC time helpers, and SQLite pragmas."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from zoneinfo import ZoneInfo

from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.engine import Engine

db = SQLAlchemy()
migrate = Migrate()

_sqlite_listener_registered = False


def utcnow() -> datetime:
    """Return a timezone-aware UTC datetime (replaces deprecated datetime.utcnow())."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    """Normalize a datetime to timezone-aware UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_local_tz(dt: datetime | None, tz_name: str = "Asia/Kolkata") -> datetime | None:
    """Convert a UTC datetime to the requested IANA timezone."""
    if dt is None:
        return None
    utc_dt = ensure_utc(dt)
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = timezone.utc
    return utc_dt.astimezone(tz)


def register_sqlite_pragmas() -> None:
    """Configure SQLite connections for foreign keys, busy timeout, and WAL mode."""
    global _sqlite_listener_registered
    if _sqlite_listener_registered:
        return

    @event.listens_for(Engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record) -> None:
        module_name = type(dbapi_connection).__module__
        if "sqlite" not in module_name:
            return
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA busy_timeout=5000;")
            # WAL mode is only valid for file-backed SQLite databases, not :memory:.
            cursor.execute("PRAGMA database_list;")
            dbs = cursor.fetchall()
            is_file_db = any(row[1] == "main" and row[2] for row in dbs)
            if is_file_db:
                cursor.execute("PRAGMA journal_mode=WAL;")
        except Exception:
            pass
        finally:
            cursor.close()

    _sqlite_listener_registered = True


def configure_logging(app) -> None:
    """Configure structured console + rotating file logging."""
    log_level = logging.DEBUG if app.config.get("DEBUG") else logging.INFO
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )

    root_logger = logging.getLogger("techpulse")
    root_logger.setLevel(log_level)
    if root_logger.handlers:
        return

    console_handler = logging.StreamHandler()
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    if not app.config.get("TESTING"):
        log_dir = Path(app.config.get("LOG_DIR", Path(app.instance_path) / "logs"))
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                log_dir / "techpulse.log",
                maxBytes=5 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
            file_handler.setLevel(logging.INFO)
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)
        except OSError:
            pass
