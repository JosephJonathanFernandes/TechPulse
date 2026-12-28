"""Safe online SQLite backup and restore utility with PRAGMA integrity verification."""

from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT_DIR / "instance" / "techpulse.db"
DEFAULT_BACKUP_DIR = ROOT_DIR / "instance" / "backups"


def verify_sqlite_integrity(db_path: Path) -> tuple[bool, str]:
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.execute("PRAGMA integrity_check;")
        row = cur.fetchone()
        msg = row[0] if row else "unknown"
        return msg.lower() == "ok", msg
    finally:
        conn.close()


def backup_database(
    db_path: Path = DEFAULT_DB, backup_dir: Path = DEFAULT_BACKUP_DIR
) -> Path:
    """Create an online hot backup using sqlite3.Connection.backup() and verify integrity."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    dest = backup_dir / f"techpulse_{stamp}.db"

    src_conn = sqlite3.connect(str(db_path))
    dst_conn = sqlite3.connect(str(dest))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    ok, msg = verify_sqlite_integrity(dest)
    if not ok:
        raise RuntimeError(f"Backup integrity check failed: {msg}")
    return dest


def restore_database(backup_path: Path, target_db: Path = DEFAULT_DB) -> Path:
    """Verify backup integrity and safely restore it onto target_db."""
    if not backup_path.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_path}")
    ok, msg = verify_sqlite_integrity(backup_path)
    if not ok:
        raise RuntimeError(f"Refusing to restore corrupted backup: {msg}")

    target_db.parent.mkdir(parents=True, exist_ok=True)
    # Remove stale WAL/SHM sidecars if restoring onto existing path
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(target_db) + suffix)
        if sidecar.exists():
            sidecar.unlink()

    shutil.copy2(backup_path, target_db)
    ok_after, msg_after = verify_sqlite_integrity(target_db)
    if not ok_after:
        raise RuntimeError(f"Restored DB failed integrity check: {msg_after}")
    return target_db


def main() -> None:
    parser = argparse.ArgumentParser(description="TechPulse SQLite backup & restore")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="Source DB path")
    parser.add_argument(
        "--backup-dir", type=Path, default=DEFAULT_BACKUP_DIR, help="Backup folder"
    )
    parser.add_argument(
        "--restore", type=Path, default=None, help="Restore from backup file path"
    )
    args = parser.parse_args()

    if args.restore:
        restored = restore_database(args.restore, args.db)
        print(f"Restore verified OK: {restored}")
    else:
        created = backup_database(args.db, args.backup_dir)
        print(f"Backup verified OK: {created}")


if __name__ == "__main__":
    main()
