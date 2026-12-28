"""CLI script to preview or dispatch the TechPulse daily intelligence digest."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.notifications.notification_manager import NotificationManager
from app.services.digest_service import build_daily_digest, format_daily_digest_text
from app.services.event_service import get_default_user


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate TechPulse daily digest")
    parser.add_argument("--dry-run", action="store_true", help="Print digest without sending")
    parser.add_argument("--send", action="store_true", help="Queue & dispatch via NotificationManager")
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        user = get_default_user()
        tz_name = (
            user.preferences.timezone
            if user and user.preferences
            else app.config.get("TIMEZONE", "Asia/Kolkata")
        )
        digest = build_daily_digest(
            tz_name=tz_name,
            dashboard_base_url=app.config.get("DASHBOARD_BASE_URL", "http://127.0.0.1:5000"),
        )
        text = format_daily_digest_text(digest)
        print(text)

        if args.send and not args.dry_run and user:
            mgr = NotificationManager.from_app_config(app.config)
            idem = f"daily_digest:{user.id}:{digest['date']}"
            notif, created = mgr.queue_notification(
                user_id=user.id,
                notification_type="daily_digest",
                payload=text,
                idempotency_key=idem,
            )
            result = mgr.dispatch_notification(notif)
            print(f"\n[Dispatch] created={created} status={result.status} error={result.error}")


if __name__ == "__main__":
    main()
