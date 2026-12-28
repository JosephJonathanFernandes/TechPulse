"""CLI script to rebuild V4 FTS5 search index, evaluate watchlists, and print synthesis summary."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.intelligence.search_engine import rebuild_fts_index
from app.intelligence.synthesizer import build_strategic_synthesis
from app.intelligence.watchlist_engine import evaluate_all_watchlists


def run_v4_reindex() -> dict:
    app = create_app()
    with app.app_context():
        fts_stats = rebuild_fts_index()
        wl_stats = evaluate_all_watchlists()
        synth = build_strategic_synthesis(
            dashboard_base_url=app.config.get("DASHBOARD_BASE_URL", "http://127.0.0.1:5000")
        )
        return {
            "fts5_index": fts_stats,
            "watchlists": wl_stats,
            "synthesis": {
                "posture": synth["posture"],
                "total_events": synth["total_events"],
                "immediate_actions": len(synth["immediate_actions"]),
                "cross_domain_bridges": len(synth["cross_domain_bridges"]),
                "evidence_sources": len(synth["evidence_trail"]),
            },
        }


if __name__ == "__main__":
    print(json.dumps(run_v4_reindex(), indent=2))
