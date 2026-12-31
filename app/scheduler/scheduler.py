"""Standalone single-instance APScheduler process for TechPulse.

Run separately from Flask:
    python -m app.scheduler.scheduler
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from apscheduler.schedulers.blocking import BlockingScheduler

from app import create_app
from app.scheduler import jobs

logger = logging.getLogger("techpulse.scheduler")


class SingleInstanceLock:
    """Cross-platform OS file lock preventing duplicate scheduler instances."""

    def __init__(self, lock_path: Path) -> None:
        self.lock_path = Path(lock_path)
        self._fh = None

    def acquire(self) -> bool:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._fh = open(self.lock_path, "a+")
            if os.name == "nt":
                import msvcrt

                self._fh.seek(0)
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._fh.seek(0)
            self._fh.truncate()
            self._fh.write(str(os.getpid()))
            self._fh.flush()
            return True
        except OSError:
            if self._fh:
                try:
                    self._fh.close()
                except Exception:
                    pass
                self._fh = None
            return False

    def release(self) -> None:
        if not self._fh:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self._fh.seek(0)
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            try:
                self._fh.close()
            except Exception:
                pass
            self._fh = None

    def __enter__(self):
        if not self.acquire():
            raise RuntimeError(
                f"Another TechPulse scheduler instance holds lock: {self.lock_path}"
            )
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()


def build_scheduler(app) -> BlockingScheduler:
    tz_name = app.config.get("TIMEZONE", "Asia/Kolkata")
    tz = ZoneInfo(tz_name)
    scheduler = BlockingScheduler(timezone=tz)

    scheduler.add_job(
        jobs.job_collect_ai_tech,
        "interval",
        minutes=app.config.get("COLLECTION_INTERVAL_MINUTES", 30),
        args=[app],
        id="collect_ai_tech",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.job_collect_security,
        "interval",
        minutes=app.config.get("SECURITY_COLLECTION_INTERVAL_MINUTES", 15),
        args=[app],
        id="collect_security",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.job_collect_research,
        "interval",
        minutes=app.config.get("RESEARCH_COLLECTION_INTERVAL_MINUTES", 120),
        args=[app],
        id="collect_research",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.job_dispatch_notifications,
        "interval",
        minutes=2,
        args=[app],
        id="dispatch_notifications",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.job_daily_digest,
        "cron",
        hour=app.config.get("DIGEST_HOUR", 20),
        minute=app.config.get("DIGEST_MINUTE", 0),
        args=[app],
        id="daily_digest",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.job_trend_analysis,
        "cron",
        hour=23,
        minute=30,
        args=[app],
        id="trend_analysis",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.job_source_health_check,
        "interval",
        hours=6,
        args=[app],
        id="source_health_check",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.job_v2_intelligence_refresh,
        "interval",
        hours=4,
        args=[app],
        id="v2_intelligence_refresh",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.job_weekly_snapshot,
        "cron",
        day_of_week="sun",
        hour=21,
        minute=0,
        args=[app],
        id="weekly_snapshot",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.job_weekly_prune,
        "cron",
        day_of_week="sun",
        hour=3,
        minute=30,
        args=[app],
        id="weekly_prune",
        max_instances=1,
        coalesce=True,
    )
    return scheduler


def main() -> None:
    app = create_app()
    lock_path = Path(app.instance_path) / "scheduler.lock"
    lock = SingleInstanceLock(lock_path)
    if not lock.acquire():
        logger.error("Scheduler already running (lock held at %s). Exiting.", lock_path)
        sys.exit(1)

    try:
        scheduler = build_scheduler(app)
        logger.info(
            "TechPulse scheduler started (timezone=%s, %d jobs)",
            app.config.get("TIMEZONE"),
            len(scheduler.get_jobs()),
        )
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("TechPulse scheduler stopped.")
    finally:
        lock.release()


if __name__ == "__main__":
    main()
