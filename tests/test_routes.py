"""Tests for all 11 dashboard pages and JSON REST API routes."""

from __future__ import annotations

from app.collectors.base import RawArticle
from app.extensions import utcnow
from app.models import Alert, Event, Source
from app.services.news_service import ingest_raw_articles_batch


def _seed_two_events(sources_by_name):
    s1 = sources_by_name["OpenAI News"]
    s2 = sources_by_name["IBM Quantum Blog"]
    ingest_raw_articles_batch(
        [
            (
                s1,
                RawArticle(
                    title="OpenAI Launches Agentic Coding Sandbox Alpha",
                    url="https://openai.com/news/coding-sandbox",
                    canonical_url="https://openai.com/news/coding-sandbox",
                    description="New isolated runtime for LLM coding agents.",
                    published_at=utcnow(),
                    source_id=s1.id,
                ),
            ),
            (
                s2,
                RawArticle(
                    title="IBM Quantum Unveils Heron-3 Superconducting Processor",
                    url="https://ibm.com/quantum/blog/heron-3",
                    canonical_url="https://ibm.com/quantum/blog/heron-3",
                    description="Improved two-qubit gate fidelity for error correction.",
                    published_at=utcnow(),
                    source_id=s2.id,
                ),
            ),
        ],
        evaluate_alerts=True,
    )
    return Event.query.order_by(Event.id.asc()).all()


def test_all_dashboard_pages_render_200(client, sources_by_name):
    events = _seed_two_events(sources_by_name)
    pages = [
        "/",
        "/news",
        f"/events/{events[0].id}",
        "/ai",
        "/cybersecurity",
        "/quantum",
        "/research",
        "/trends",
        "/saved",
        "/sources",
        "/settings",
    ]
    for path in pages:
        resp = client.get(path)
        assert resp.status_code == 200, f"GET {path} returned {resp.status_code}"


def test_save_merge_split_and_source_api(client, sources_by_name):
    ev1, ev2 = _seed_two_events(sources_by_name)

    # Save toggle
    r_save = client.post(f"/api/events/{ev1.id}/save", json={})
    assert r_save.status_code == 200
    assert r_save.get_json()["saved"] is True
    assert b"Agentic Coding Sandbox" in client.get("/saved").data

    # Merge ev2 into ev1
    r_merge = client.post(f"/api/events/{ev2.id}/merge", json={"target_event_id": ev1.id})
    assert r_merge.status_code == 200
    assert r_merge.get_json()["target_event"]["article_count"] == 2

    # Split one article back out
    art_id = ev1.article_links[1].article_id
    r_split = client.post(f"/api/events/{ev1.id}/split", json={"article_id": art_id})
    assert r_split.status_code == 200
    assert r_split.get_json()["new_event"]["article_count"] == 1

    # Add new source via API and toggle it
    r_src = client.post(
        "/api/sources",
        json={
            "name": "Custom Test Feed",
            "feed_url": "https://custom.example.com/rss.xml",
            "category": "AI",
        },
    )
    assert r_src.status_code == 201
    src_id = r_src.get_json()["source"]["id"]
    r_toggle = client.post(f"/api/sources/{src_id}/toggle")
    assert r_toggle.status_code == 200
    assert r_toggle.get_json()["source"]["enabled"] is False


def test_health_digest_and_test_notification_api(client, sources_by_name):
    _seed_two_events(sources_by_name)
    assert client.get("/api/health").get_json()["status"] == "ok"
    digest = client.get("/api/digest/preview").get_json()
    assert "TECHPULSE" in digest["text"]
    tn = client.post("/api/notifications/test", json={"kind": "digest"}).get_json()
    assert tn["status"] == "test_logged"
    assert tn["success"] is True
