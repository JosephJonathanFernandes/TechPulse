"""Tests for article deduplication and event clustering (including false-friend safeguards)."""

from __future__ import annotations

from datetime import timedelta

from app.collectors.base import RawArticle, canonicalize_url
from app.extensions import utcnow
from app.intelligence.event_clusterer import EventClusterer
from app.models import Article, Event
from app.services.news_service import ingest_raw_articles_batch


def test_canonicalize_url_strips_tracking_and_trailing_slash():
    u1 = "https://EXAMPLE.com:443/blog/post/?utm_source=x&utm_medium=email&fbclid=123&a=1#section"
    u2 = "https://example.com/blog/post?a=1"
    assert canonicalize_url(u1) == canonicalize_url(u2)


def test_repeated_import_creates_no_duplicate_articles(app, sources_by_name):
    src = sources_by_name["OpenAI News"]
    now = utcnow()
    raw1 = RawArticle(
        title="Release of Reasoning Model Alpha-9",
        url="https://example.com/alpha-9?utm_source=rss",
        canonical_url=canonicalize_url("https://example.com/alpha-9?utm_source=rss"),
        description="A detailed technical release covering sparse reasoning architectures and evaluation benchmarks." * 2,
        published_at=now,
        source_id=src.id,
    )
    raw2_same_url = RawArticle(
        title="Release of Reasoning Model Alpha-9 (Updated)",
        url="https://example.com/alpha-9",
        canonical_url=canonicalize_url("https://example.com/alpha-9"),
        description="Different description.",
        published_at=now,
        source_id=src.id,
    )
    raw3_same_title = RawArticle(
        title="Release of Reasoning Model Alpha-9!",
        url="https://other.example.com/mirror/alpha-9",
        canonical_url=canonicalize_url("https://other.example.com/mirror/alpha-9"),
        description="Mirror copy.",
        published_at=now,
        source_id=src.id,
    )
    raw4_same_content = RawArticle(
        title="Completely Different Headline For Alpha-9",
        url="https://third.example.com/reprint",
        canonical_url=canonicalize_url("https://third.example.com/reprint"),
        description=raw1.description,
        published_at=now,
        source_id=src.id,
    )

    stats = ingest_raw_articles_batch(
        [(src, raw1), (src, raw2_same_url), (src, raw3_same_title), (src, raw4_same_content)],
        reference_now=now,
    )
    assert stats["articles_ingested"] == 1
    assert stats["duplicates_skipped"] == 3
    assert Article.query.count() == 1


def test_event_clustering_merges_same_story_across_sources(app, sources_by_name):
    s1 = sources_by_name["CISA Known Exploited Vulnerabilities (KEV)"]
    s2 = sources_by_name["Krebs on Security"]
    now = utcnow()
    items = [
        (
            s1,
            RawArticle(
                title="CISA KEV: CVE-2026-55012 — Fortinet FortiOS SSL VPN Buffer Overflow",
                url="https://nvd.nist.gov/vuln/detail/CVE-2026-55012",
                canonical_url="https://nvd.nist.gov/vuln/detail/CVE-2026-55012",
                description="Actively exploited SSL VPN heap overflow CVE-2026-55012.",
                published_at=now - timedelta(hours=2),
                source_id=s1.id,
                metadata={"is_kev": True, "cve_id": "CVE-2026-55012"},
            ),
        ),
        (
            s2,
            RawArticle(
                title="Hackers Exploit Fortinet FortiOS SSL VPN Flaw CVE-2026-55012",
                url="https://krebsonsecurity.com/2026/12/fortinet-cve-2026-55012",
                canonical_url="https://krebsonsecurity.com/2026/12/fortinet-cve-2026-55012",
                description="Attackers abuse CVE-2026-55012 to gain remote execution on FortiGate devices.",
                published_at=now - timedelta(hours=1),
                source_id=s2.id,
            ),
        ),
    ]
    ingest_raw_articles_batch(items, reference_now=now)
    events = Event.query.filter_by(status="active").all()
    assert len(events) == 1
    assert events[0].article_count == 2
    assert events[0].source_count == 2


def test_event_clustering_does_not_merge_keyword_only_false_friends(app, sources_by_name):
    s1 = sources_by_name["OpenAI News"]
    s2 = sources_by_name["Google DeepMind Blog"]
    now = utcnow()
    items = [
        (
            s1,
            RawArticle(
                title="OpenAI Announces Whisper-Next Multilingual Speech Transcription Model",
                url="https://openai.com/news/whisper-next",
                canonical_url="https://openai.com/news/whisper-next",
                description="New AI model for real-time audio transcription across 120 languages.",
                published_at=now,
                source_id=s1.id,
            ),
        ),
        (
            s2,
            RawArticle(
                title="DeepMind Launches AlphaFold-Crystal for Solid-State Battery Materials",
                url="https://deepmind.google/blog/alphafold-crystal",
                canonical_url="https://deepmind.google/blog/alphafold-crystal",
                description="New AI model predicting crystal structures for lithium-free electrolytes.",
                published_at=now,
                source_id=s2.id,
            ),
        ),
    ]
    ingest_raw_articles_batch(items, reference_now=now)
    assert Event.query.filter_by(status="active").count() == 2
