"""Reliability tests: scheduler single-instance lock, DB backup/restore, benchmark, and secrets scan."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from app.scheduler.scheduler import SingleInstanceLock
from scripts.backup_db import backup_database, restore_database
from scripts.evaluate_pipeline import run_evaluation

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_scheduler_single_instance_lock_prevents_duplicates(tmp_path):
    lock_file = tmp_path / "scheduler.lock"
    lock1 = SingleInstanceLock(lock_file)
    lock2 = SingleInstanceLock(lock_file)
    assert lock1.acquire() is True
    try:
        assert lock2.acquire() is False
    finally:
        lock1.release()
    assert lock2.acquire() is True
    lock2.release()


def test_sqlite_backup_and_restore_roundtrip(tmp_path):
    db_file = tmp_path / "orig.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT);")
    conn.execute("INSERT INTO items (name) VALUES ('techpulse-ok');")
    conn.commit()
    conn.close()

    backup_dir = tmp_path / "backups"
    backup_file = backup_database(db_file, backup_dir)
    assert backup_file.exists()

    # Overwrite/corrupt live db, then restore from backup
    conn = sqlite3.connect(str(db_file))
    conn.execute("DELETE FROM items;")
    conn.commit()
    conn.close()

    restore_database(backup_file, db_file)
    conn = sqlite3.connect(str(db_file))
    rows = conn.execute("SELECT name FROM items;").fetchall()
    conn.close()
    assert rows == [("techpulse-ok",)]


def test_100_article_evaluation_benchmark_thresholds():
    metrics = run_evaluation(verbose=False)
    assert metrics["total_input_records"] == 100
    assert metrics["duplicate_notification_rate"] == 0.0
    assert metrics["critical_alert_precision"] >= 0.90, metrics
    assert metrics["clustering_precision"] >= 0.85, metrics
    assert metrics["clustering_recall"] >= 0.80, metrics
    assert metrics["classification_micro_f1"] >= 0.85, metrics


def test_no_hardcoded_secrets_in_source_code():
    secret_patterns = [
        re.compile(r"EAA[A-Za-z0-9]{25,}"),  # Meta Graph API token pattern
        re.compile(r"AIza[0-9A-Za-z\-_]{30,}"),  # Google API key pattern
        re.compile(r"sk-[A-Za-z0-9]{30,}"),  # OpenAI key pattern
    ]
    checked = 0
    for py_file in list((ROOT_DIR / "app").rglob("*.py")) + list((ROOT_DIR / "scripts").rglob("*.py")):
        text = py_file.read_text(encoding="utf-8", errors="ignore")
        checked += 1
        for pat in secret_patterns:
            assert not pat.search(text), f"Potential hardcoded secret found in {py_file}"
    assert checked > 10
