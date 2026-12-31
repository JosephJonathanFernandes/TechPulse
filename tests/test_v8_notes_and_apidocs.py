"""Tests for TechPulse V8: Saved Event notes, API Explorer, and weekly scheduler jobs."""

from __future__ import annotations

from app.collectors.base import RawArticle
from app.extensions import utcnow
from app.models import BriefingSnapshot, Event
from app.scheduler.jobs import job_weekly_prune, job_weekly_snapshot
from app.services.news_service import ingest_raw_articles_batch


def test_saved_event_notes_api_and_ui(client, sources_by_name):
    now = utcnow()
    ingest_raw_articles_batch(
        [
            (
                sources_by_name["OpenAI News"],
                RawArticle(
                    title="OpenAI Publishes Reasoning Benchmark Suite",
                    url="https://openai.com/news/reasoning-bench-v8",
                    canonical_url="https://openai.com/news/reasoning-bench-v8",
                    description="New reasoning benchmark.",
                    published_at=now,
                    source_id=sources_by_name["OpenAI News"].id,
                ),
            )
        ],
        reference_now=now,
    )
    ev = Event.query.first()

    resp = client.post(
        f"/api/events/{ev.id}/notes",
        json={"notes": "Review MoE routing latency section"},
    )
    assert resp.status_code == 200
    assert resp.get_json()["notes"] == "Review MoE routing latency section"

    r_saved = client.get("/saved")
    assert r_saved.status_code == 200
    assert b"Review MoE routing latency section" in r_saved.data


def test_api_docs_page_and_weekly_jobs(app, client):
    r_docs = client.get("/api-docs")
    assert r_docs.status_code == 200
    assert b"TechPulse REST API Explorer" in r_docs.data
    assert b"/api/diagnostics" in r_docs.data

    job_weekly_snapshot(app)
    assert BriefingSnapshot.query.count() == 2
    job_weekly_prune(app)
