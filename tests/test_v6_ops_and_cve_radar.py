"""Tests for TechPulse V6: CVE & KEV Radar, Ops Console, Source Reset, and Backup/Prune APIs."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

from app.collectors.base import RawArticle
from app.extensions import db, utcnow
from app.intelligence.cve_tracker import build_cve_radar
from app.models import CollectionRun, Source
from app.services.news_service import ingest_raw_articles_batch


def _seed_cves(sources_by_name):
    now = utcnow()
    ingest_raw_articles_batch(
        [
            (
                sources_by_name["CISA Known Exploited Vulnerabilities (KEV)"],
                RawArticle(
                    title="CISA KEV: CVE-2026-41102 — Cisco IOS XE Auth Bypass",
                    url="https://nvd.nist.gov/vuln/detail/CVE-2026-41102",
                    canonical_url="https://nvd.nist.gov/vuln/detail/CVE-2026-41102",
                    description="Actively exploited RCE in Cisco IOS XE.",
                    published_at=now,
                    source_id=sources_by_name["CISA Known Exploited Vulnerabilities (KEV)"].id,
                    metadata={"is_kev": True, "actively_exploited": True, "cvss_score": 9.8, "cve_id": "CVE-2026-41102"},
                ),
            ),
            (
                sources_by_name["NIST NVD CVE Feed"],
                RawArticle(
                    title="CVE-2026-30112 (CVSS 5.3 MEDIUM): Path Traversal in CLI",
                    url="https://nvd.nist.gov/vuln/detail/CVE-2026-30112",
                    canonical_url="https://nvd.nist.gov/vuln/detail/CVE-2026-30112",
                    description="Local path traversal vulnerability.",
                    published_at=now - timedelta(hours=3),
                    source_id=sources_by_name["NIST NVD CVE Feed"].id,
                    metadata={"cvss_score": 5.3, "cve_id": "CVE-2026-30112"},
                ),
            ),
        ],
        reference_now=now,
    )


def test_cve_radar_aggregation_and_routes(client, sources_by_name):
    _seed_cves(sources_by_name)
    cves = build_cve_radar()
    assert len(cves) == 2
    assert cves[0]["cve_id"] == "CVE-2026-41102"
    assert cves[0]["is_kev"] is True
    assert cves[0]["max_cvss"] == 9.8

    r_page = client.get("/cves")
    assert r_page.status_code == 200
    assert b"CVE-2026-41102" in r_page.data

    r_api = client.get("/api/cves")
    assert r_api.status_code == 200
    assert r_api.get_json()["count"] == 2


def test_ops_page_prune_and_source_reset(client, sources_by_name):
    src = sources_by_name["OpenAI News"]
    src.enabled = False
    src.consecutive_failures = 5
    src.last_error = "HTTP 404"
    old_ts = utcnow() - timedelta(days=120)
    db.session.add(
        CollectionRun(
            source_id=src.id,
            started_at=old_ts,
            finished_at=old_ts,
            status="failed",
        )
    )
    db.session.commit()

    r_ops = client.get("/ops")
    assert r_ops.status_code == 200
    assert b"System Operations" in r_ops.data

    r_reset = client.post(f"/api/sources/{src.id}/reset")
    assert r_reset.status_code == 200
    refreshed = db.session.get(Source, src.id)
    assert refreshed.enabled is True
    assert refreshed.consecutive_failures == 0
    assert refreshed.last_error is None

    r_prune = client.post("/api/ops/prune", json={"days": 90, "dry_run": False})
    assert r_prune.status_code == 200
    assert r_prune.get_json()["collection_runs_pruned"] == 1


def test_ops_backup_endpoint_mocked(client, tmp_path):
    # TestingConfig uses :memory:, so mock backup_database + Path.exists cleanly
    fake_dest = tmp_path / "techpulse_test.db"
    fake_dest.write_bytes(b"SQLite format 3\x00")
    with (
        patch("pathlib.Path.exists", return_value=True),
        patch("scripts.backup_db.backup_database", return_value=fake_dest),
    ):
        resp = client.post("/api/ops/backup")
        assert resp.status_code == 201
        data = resp.get_json()
        assert data["ok"] is True
        assert data["backup_file"] == "techpulse_test.db"
