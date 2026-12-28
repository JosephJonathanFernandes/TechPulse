"""CLI script to run TechPulse V2 analysis (knowledge graph, citations, anomalies)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.intelligence.anomaly_detector import detect_all_anomalies
from app.intelligence.citation_analyzer import analyze_all_research_events
from app.intelligence.knowledge_graph import rebuild_knowledge_graph


def run_v2_analysis() -> dict:
    app = create_app()
    with app.app_context():
        kg_stats = rebuild_knowledge_graph(use_lsa=True)
        paper_stats = analyze_all_research_events()
        anomaly_stats = detect_all_anomalies()
        return {
            "knowledge_graph": kg_stats,
            "research_papers": paper_stats,
            "anomaly_signals": anomaly_stats,
        }


if __name__ == "__main__":
    print(json.dumps(run_v2_analysis(), indent=2))
