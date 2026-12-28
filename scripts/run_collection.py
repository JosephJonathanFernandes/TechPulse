"""CLI script to trigger a collection + intelligence pipeline run."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.services.news_service import run_ingestion_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TechPulse ingestion pipeline")
    parser.add_argument("--category", help="Filter sources by category", default=None)
    parser.add_argument(
        "--source-id", type=int, action="append", help="Specific source ID(s) to collect"
    )
    parser.add_argument(
        "--no-summaries", action="store_true", help="Skip optional LLM summary generation"
    )
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        stats = run_ingestion_pipeline(
            source_ids=args.source_id,
            category=args.category,
            generate_summaries=not args.no_summaries,
        )
        print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
