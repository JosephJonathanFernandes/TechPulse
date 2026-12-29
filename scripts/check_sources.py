"""Live connectivity audit of all registered sources (dry-run: no DB writes to articles)."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.collectors.base import PoliteHttpClient
from app.collectors.collector_manager import CollectorManager
from app.extensions import db
from app.models import Source


def check_sources(only_enabled: bool = True) -> list[dict]:
    app = create_app()
    results: list[dict] = []
    with app.app_context():
        client = PoliteHttpClient(
            user_agent=app.config.get("USER_AGENT", "TechPulse/1.0"),
            timeout=12,
            respect_robots=app.config.get("RESPECT_ROBOTS_TXT", True),
        )
        mgr = CollectorManager(http_client=client)
        q = Source.query.order_by(Source.id.asc())
        if only_enabled:
            q = q.filter_by(enabled=True)
        for src in q.all():
            t0 = time.monotonic()
            try:
                items = mgr.get_adapter(src.adapter_type).fetch(src)
                results.append(
                    {
                        "id": src.id,
                        "name": src.name,
                        "ok": True,
                        "articles": len(items),
                        "latency_ms": round((time.monotonic() - t0) * 1000),
                        "error": None,
                    }
                )
            except Exception as exc:
                results.append(
                    {
                        "id": src.id,
                        "name": src.name,
                        "feed_url": src.feed_url,
                        "ok": False,
                        "articles": 0,
                        "latency_ms": round((time.monotonic() - t0) * 1000),
                        "error": str(exc)[:160],
                    }
                )
            finally:
                db.session.rollback()
    return results


if __name__ == "__main__":
    out = check_sources()
    for r in out:
        flag = "OK  " if r["ok"] else "FAIL"
        print(f"{flag} #{r['id']:<3} {r['name'][:44]:44s} {r['articles']:>3} items {r['latency_ms']:>5} ms {r['error'] or ''}")
    ok = sum(1 for r in out if r["ok"])
    print(json.dumps({"healthy": ok, "total": len(out)}))
