"""Tests for AI technical explanation validation, retry-once, no fabrication, and versioning."""

from __future__ import annotations

import json

from app.collectors.base import RawArticle
from app.extensions import utcnow
from app.intelligence.summarizer import (
    MockLLMProvider,
    generate_and_store_summary,
    validate_summary_payload,
)
from app.models import AuditLog, Event, Summary
from app.services.news_service import ingest_raw_articles_batch


def _valid_payload(url: str, label: str = "v1") -> dict:
    return {
        "what_happened": f"Summary {label} of factual development.",
        "what_is_new": "New sparse routing architecture.",
        "how_it_works": "Conditional token dispatch reduces active parameters.",
        "why_it_matters": "Lowers serving cost on CPU/GPU clusters.",
        "limitations": "Training compute budget not disclosed.",
        "what_to_learn": "Mixture-of-Experts routing and load balancing.",
        "what_next": "Monitor independent benchmark reproductions.",
        "facts_from_sources": ["Release includes sparse routing."],
        "interpretation_notes": ["May benefit edge deployment."],
        "missing_information": "Exact parameter count omitted.",
        "citations": [url],
    }


def _create_sample_event(sources_by_name):
    src = sources_by_name["OpenAI News"]
    url = "https://openai.com/news/test-summary-event"
    ingest_raw_articles_batch(
        [
            (
                src,
                RawArticle(
                    title="Test Sparse Model Release",
                    url=url,
                    canonical_url=url,
                    description="OpenAI released a sparse routing model.",
                    published_at=utcnow(),
                    source_id=src.id,
                ),
            )
        ]
    )
    return Event.query.first(), url


def test_validate_rejects_hallucinated_citation_url():
    payload = _valid_payload("https://fake-hallucinated.example/post")
    ok, errs = validate_summary_payload(payload, {"https://real-source.example/post"})
    assert ok is False
    assert any("hallucinated" in e.lower() for e in errs)


def test_retry_once_succeeds_and_versions_summaries(app, sources_by_name):
    ev, url = _create_sample_event(sources_by_name)
    bad = json.dumps(_valid_payload("https://evil-hallucination.example"))
    good_v1 = json.dumps(_valid_payload(url, "v1"))
    provider = MockLLMProvider([bad, good_v1])

    s1 = generate_and_store_summary(ev, provider)
    assert provider.call_count == 2
    assert s1 is not None
    assert s1.version == 1

    # Regenerating produces version 2 while retaining version 1
    good_v2 = json.dumps(_valid_payload(url, "v2"))
    provider2 = MockLLMProvider([good_v2])
    s2 = generate_and_store_summary(ev, provider2)
    assert s2 is not None
    assert s2.version == 2
    assert Summary.query.filter_by(event_id=ev.id).count() == 2


def test_double_failure_leaves_event_without_fabricated_summary(app, sources_by_name):
    ev, _ = _create_sample_event(sources_by_name)
    provider = MockLLMProvider([RuntimeError("API down"), "{not-valid-json"])
    result = generate_and_store_summary(ev, provider, max_attempts=2)
    assert result is None
    assert Summary.query.filter_by(event_id=ev.id).count() == 0
    assert AuditLog.query.filter_by(action="summary_failed", entity_id=ev.id).first() is not None
