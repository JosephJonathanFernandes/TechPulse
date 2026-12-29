"""Tests for TechPulse V5: feed discovery, auto-quarantine, briefing snapshots, pruning, diagnostics."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock, patch

from app.collectors.base import RawArticle, discover_feeds_from_html
from app.collectors.collector_manager import CollectorManager
from app.extensions import db, utcnow
from app.models import Article, AuditLog, BriefingSnapshot, CollectionRun, Source
from app.services.news_service import ingest_raw_articles_batch
from scripts.prune_old_data import prune_database


def test_discover_feeds_from_html_and_api(client):
    html = """
    <html><head>
      <link rel="alternate" type="application/rss+xml" title="Main RSS" href="/blog/rss.xml">
      <link rel="alternate" type="application/atom+xml" title="Atom Feed" href="https://example.org/atom.xml">
    </head></html>
    """
    cands = discover_feeds_from_html(html, "https://example.org/home")
    assert len(cands) == 2
    assert cands[0]["feed_url"] == "https://example.org/blog/rss.xml"
    assert cands[0]["adapter_type"] == "rss"
    assert cands[1]["feed_url"] == "https://example.org/atom.xml"

    with patch("app.collectors.base.discover_feed_url", return_value=cands):
        resp = client.post("/api/sources/discover", json={"url": "https://example.org/home"})
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True
        assert len(data["candidates"]) == 2


def test_source_auto_quarantine_and_recovery(app, sources_by_name):
    src = sources_by_name["OpenAI News"]
    failing_adapter = MagicMock()
    failing_adapter.fetch.side_effect = RuntimeError("404 Not Found")

    mgr = CollectorManager(
        adapters={"rss": failing_adapter, "api": failing_adapter},
        max_consecutive_failures=3,
    )
    for _ in range(3):
        mgr.collect_source(src)

    refreshed = db.session.get(Source, src.id)
    assert refreshed.consecutive_failures == 3
    assert refreshed.enabled is False
    assert AuditLog.query.filter_by(action="source_auto_quarantined", entity_id=src.id).first() is not None

    # Re-enable and verify recovery resets consecutive_failures to 0
    refreshed.enabled = True
    db.session.commit()
    ok_adapter = MagicMock()
    ok_adapter.fetch.return_value = []
    mgr_ok = CollectorManager(adapters={"rss": ok_adapter, "api": ok_adapter})
    mgr_ok.collect_source(refreshed)
    assert db.session.get(Source, src.id).consecutive_failures == 0


def test_briefing_snapshots_and_diagnostics_api(client, sources_by_name):
    now = utcnow()
    ingest_raw_articles_batch(
        [
            (
                sources_by_name["OpenAI News"],
                RawArticle(
                    title="OpenAI Releases Compact Reasoning Checkpoint",
                    url="https://openai.com/news/compact-v5",
                    canonical_url="https://openai.com/news/compact-v5",
                    description="Compact reasoning architecture.",
                    published_at=now,
                    source_id=sources_by_name["OpenAI News"].id,
                ),
            )
        ],
        reference_now=now,
    )

    r_snap = client.post("/api/briefings/snapshot", json={"briefing_type": "daily_digest"})
    assert r_snap.status_code == 201
    snap_id = r_snap.get_json()["snapshot"]["id"]

    r_dl = client.get(f"/api/briefings/snapshots/{snap_id}.md")
    assert r_dl.status_code == 200
    assert b"Daily Intelligence Briefing" in r_dl.data

    r_page = client.get("/briefings")
    assert r_page.status_code == 200
    assert b"Saved Briefing Archive" in r_page.data

    r_diag = client.get("/api/diagnostics")
    assert r_diag.status_code == 200
    diag = r_diag.get_json()
    assert diag["counts"]["briefing_snapshots"] == 1
    assert diag["counts"]["events_active"] == 1


def test_prune_old_data_preserves_events(app, sources_by_name):
    src = sources_by_name["OpenAI News"]
    old_ts = utcnow() - timedelta(days=120)
    db.session.add(
        CollectionRun(
            source_id=src.id,
            started_at=old_ts,
            finished_at=old_ts,
            status="success",
            articles_found=0,
            articles_new=0,
        )
    )
    db.session.add(
        Article(
            source_id=src.id,
            title="Old Promo Article",
            url="https://example.com/old-promo",
            canonical_url="https://example.com/old-promo",
            normalized_title_hash="hash-old-promo",
            published_at=old_ts,
            fetched_at=old_ts,
            is_filtered=True,
            filter_reason="promotional_content",
        )
    )
    db.session.commit()

    dry = prune_database(days=90, dry_run=True)
    assert dry["collection_runs_pruned"] == 1
    assert dry["filtered_articles_pruned"] == 1
    assert CollectionRun.query.count() == 1

    real = prune_database(days=90, dry_run=False)
    assert real["collection_runs_pruned"] == 1
    assert real["filtered_articles_pruned"] == 1
    assert CollectionRun.query.count() == 0
    assert Article.query.count() == 0
