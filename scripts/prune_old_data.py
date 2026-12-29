"""Safe SQLite retention & cleanup utility preserving all Events, Summaries, and Snapshots."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta
from pathlib import Path

from sqlalchemy import text

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.extensions import db, utcnow
from app.models import Article, CollectionRun, DeliveryLog, EventArticle


def prune_database(
    days: int = 90,
    dry_run: bool = False,
    vacuum: bool = False,
) -> dict:
    """Prune expired operational logs and unlinked filtered articles older than `days`."""
    cutoff = utcnow() - timedelta(days=max(1, days))

    old_runs_q = CollectionRun.query.filter(CollectionRun.started_at < cutoff)
    old_logs_q = DeliveryLog.query.filter(DeliveryLog.sent_at < cutoff)
    linked_ids = db.session.query(EventArticle.article_id)
    old_filtered_q = Article.query.filter(
        Article.is_filtered.is_(True),
        Article.fetched_at < cutoff,
        ~Article.id.in_(linked_ids),
    )

    runs_count = old_runs_q.count()
    logs_count = old_logs_q.count()
    filtered_count = old_filtered_q.count()

    if not dry_run:
        old_runs_q.delete(synchronize_session=False)
        old_logs_q.delete(synchronize_session=False)
        old_filtered_q.delete(synchronize_session=False)
        db.session.commit()
        if vacuum:
            db.session.execute(text("VACUUM"))

    return {
        "dry_run": dry_run,
        "retention_days": days,
        "cutoff": cutoff.isoformat(),
        "collection_runs_pruned": runs_count,
        "delivery_logs_pruned": logs_count,
        "filtered_articles_pruned": filtered_count,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prune old operational TechPulse logs")
    parser.add_argument("--days", type=int, default=90, help="Retention window in days")
    parser.add_argument("--dry-run", action="store_true", help="Report counts without deleting")
    parser.add_argument("--vacuum", action="store_true", help="Run SQLite VACUUM after pruning")
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        print(json.dumps(prune_database(days=args.days, dry_run=args.dry_run, vacuum=args.vacuum), indent=2))
