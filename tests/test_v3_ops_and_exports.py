"""Tests for TechPulse V3: exports (CSV/JSON/MD), Briefings console, live source tester, and ops configs."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.collectors.base import RawArticle
from app.extensions import utcnow
from app.models import Article, CollectionRun, Source
from app.services.news_service import ingest_raw_articles_batch

ROOT_DIR = Path(__file__).resolve().parent.parent


def _seed_export_events(sources_by_name):
    now = utcnow()
    ingest_raw_articles_batch(
        [
            (
                sources_by_name["OpenAI News"],
                RawArticle(
                    title="OpenAI Releases Sparse Reasoning Model v3",
                    url="https://openai.com/news/sparse-v3",
                    canonical_url="https://openai.com/news/sparse-v3",
                    description="Sparse mixture-of-experts model with tool use benchmarks.",
                    published_at=now,
                    source_id=sources_by_name["OpenAI News"].id,
                ),
            ),
            (
                sources_by_name["CISA Known Exploited Vulnerabilities (KEV)"],
                RawArticle(
                    title="CISA KEV: CVE-2026-88001 — Edge Gateway Remote Code Execution",
                    url="https://nvd.nist.gov/vuln/detail/CVE-2026-88001",
                    canonical_url="https://nvd.nist.gov/vuln/detail/CVE-2026-88001",
                    description="Actively exploited critical authentication bypass.",
                    published_at=now,
                    source_id=sources_by_name["CISA Known Exploited Vulnerabilities (KEV)"].id,
                    metadata={"is_kev": True, "actively_exploited": True, "cvss_score": 9.8},
                ),
            ),
        ],
        reference_now=now,
    )


def test_export_endpoints_csv_json_markdown(client, sources_by_name):
    _seed_export_events(sources_by_name)

    r_csv = client.get("/api/export/events.csv")
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.content_type
    assert "techpulse_events.csv" in r_csv.headers.get("Content-Disposition", "")
    rows = list(csv.DictReader(io.StringIO(r_csv.data.decode("utf-8"))))
    assert len(rows) == 2
    assert {"id", "title", "primary_category", "priority", "latest_score"}.issubset(rows[0].keys())

    r_json = client.get("/api/export/events.json")
    assert r_json.status_code == 200
    data = r_json.get_json()
    assert data["count"] == 2
    assert len(data["events"]) == 2

    r_digest = client.get("/api/export/digest.md")
    assert r_digest.status_code == 200
    md = r_digest.data.decode("utf-8")
    assert "# TechPulse — Daily Intelligence Briefing" in md
    assert "CVE-2026-88001" in md

    r_weekly = client.get("/api/export/weekly.md")
    assert r_weekly.status_code == 200
    wmd = r_weekly.data.decode("utf-8")
    assert "# TechPulse — Weekly Intelligence Report" in wmd
    assert "## Events by Category" in wmd


def test_briefings_page_renders_200(client, sources_by_name):
    _seed_export_events(sources_by_name)
    resp = client.get("/briefings")
    assert resp.status_code == 200
    assert b"Briefings" in resp.data
    assert b"/api/export/events.csv" in resp.data


def test_source_dry_run_tester_does_not_write_to_db(client, sources_by_name):
    src = sources_by_name["OpenAI News"]
    fake_adapter = MagicMock()
    fake_adapter.fetch.return_value = [
        RawArticle(
            title="Dry Run Test Article",
            url="https://openai.com/news/dry-run",
            canonical_url="https://openai.com/news/dry-run",
            published_at=utcnow(),
            source_id=src.id,
        )
    ]

    with patch("app.collectors.collector_manager.CollectorManager.get_adapter", return_value=fake_adapter):
        resp = client.post(f"/api/sources/{src.id}/test")
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["ok"] is True
        assert body["articles_found"] == 1
        assert body["sample_titles"] == ["Dry Run Test Article"]
        assert body["latency_ms"] >= 0

    assert Article.query.count() == 0
    assert CollectionRun.query.count() == 0

    failing_adapter = MagicMock()
    failing_adapter.fetch.side_effect = RuntimeError("HTTP 503 upstream")
    with patch("app.collectors.collector_manager.CollectorManager.get_adapter", return_value=failing_adapter):
        resp2 = client.post(f"/api/sources/{src.id}/test")
        assert resp2.status_code == 200
        body2 = resp2.get_json()
        assert body2["ok"] is False
        assert "503" in body2["error"]

    assert CollectionRun.query.count() == 0


def test_v3_ops_and_ci_artifacts_exist():
    expected_files = [
        "pyproject.toml",
        ".github/workflows/ci.yml",
        "Dockerfile",
        "docker-compose.yml",
        "scripts/start_techpulse.ps1",
        "scripts/install_backup_task.ps1",
    ]
    for rel in expected_files:
        path = ROOT_DIR / rel
        assert path.exists(), f"Missing expected V3 artifact: {rel}"
        assert path.stat().st_size > 100, f"Artifact unexpectedly small: {rel}"
