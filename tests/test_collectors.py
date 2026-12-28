"""Tests for RSSAdapter, APIAdapter (CISA KEV, NVD v2), and CollectorManager fault isolation."""

from __future__ import annotations

from unittest.mock import MagicMock

from app.collectors.api_collector import APIAdapter
from app.collectors.base import PoliteHttpClient
from app.collectors.collector_manager import CollectorManager
from app.collectors.rss_collector import RSSAdapter
from app.models import Article, CollectionRun, Source

SAMPLE_RSS = b"""<?xml version="1.0" encoding="UTF-8" ?>
<rss version="2.0">
  <channel>
    <title>Test AI Feed</title>
    <item>
      <title>New Open-Weights Sparse Transformer Released</title>
      <link>https://example.com/ai/sparse-transformer?utm_source=rss&amp;fbclid=abc</link>
      <description><![CDATA[<p>A <b>sparse transformer</b> cuts inference latency.</p>]]></description>
      <pubDate>Sun, 27 Dec 2026 10:00:00 +0000</pubDate>
    </item>
  </channel>
</rss>
"""


def test_rss_adapter_parses_and_normalizes(app, sources_by_name):
    src = sources_by_name["OpenAI News"]
    adapter = RSSAdapter()
    articles = adapter.parse_feed_content(SAMPLE_RSS, src)
    assert len(articles) == 1
    art = articles[0]
    assert art.title == "New Open-Weights Sparse Transformer Released"
    assert art.canonical_url == "https://example.com/ai/sparse-transformer"
    assert "<p>" not in art.description
    assert art.published_at is not None
    assert art.published_at.utcoffset().total_seconds() == 0


def test_cisa_kev_api_adapter(app, sources_by_name):
    src = sources_by_name["CISA Known Exploited Vulnerabilities (KEV)"]
    adapter = APIAdapter()
    payload = {
        "vulnerabilities": [
            {
                "cveID": "CVE-2026-99901",
                "vendorProject": "Ivanti",
                "product": "Connect Secure",
                "vulnerabilityName": "Authentication Bypass",
                "dateAdded": "2026-12-26",
                "shortDescription": "Allows unauthenticated remote code execution.",
                "requiredAction": "Apply vendor patch immediately.",
                "dueDate": "2027-01-09",
                "knownRansomwareCampaignUse": "Known",
            }
        ]
    }
    articles = adapter.parse_payload(payload, src)
    assert len(articles) == 1
    assert "CVE-2026-99901" in articles[0].title
    assert articles[0].metadata["is_kev"] is True
    assert articles[0].metadata["actively_exploited"] is True


def test_nvd_v2_api_adapter(app, sources_by_name):
    src = sources_by_name["NIST NVD CVE Feed"]
    adapter = APIAdapter()
    payload = {
        "vulnerabilities": [
            {
                "cve": {
                    "id": "CVE-2026-88811",
                    "published": "2026-12-26T08:30:00.000Z",
                    "descriptions": [
                        {"lang": "en", "value": "Heap buffer overflow in TLS parser."}
                    ],
                    "metrics": {
                        "cvssMetricV31": [
                            {"cvssData": {"baseScore": 9.8, "baseSeverity": "CRITICAL"}}
                        ]
                    },
                }
            }
        ]
    }
    articles = adapter.parse_payload(payload, src)
    assert len(articles) == 1
    assert articles[0].metadata["cvss_score"] == 9.8
    assert "9.8" in articles[0].title


def test_collector_manager_isolates_source_failure(app, sources_by_name):
    failing_src = sources_by_name["OpenAI News"]
    ok_src = sources_by_name["Hugging Face Blog"]

    mock_rss = MagicMock()
    def side_effect(source):
        if source.id == failing_src.id:
            raise RuntimeError("Simulated timeout")
        return RSSAdapter().parse_feed_content(SAMPLE_RSS, source)

    mock_rss.fetch.side_effect = side_effect
    mgr = CollectorManager(adapters={"rss": mock_rss, "api": mock_rss})
    stats = mgr.collect_all(source_ids=[failing_src.id, ok_src.id])

    assert stats["sources_attempted"] == 2
    assert stats["sources_failed"] == 1
    assert stats["sources_succeeded"] == 1
    assert stats["new_article_count"] == 1
    assert Article.query.count() == 1

    fail_run = CollectionRun.query.filter_by(source_id=failing_src.id).first()
    assert fail_run is not None
    assert fail_run.status == "failed"
    assert "Simulated timeout" in fail_run.error
    assert failing_src.last_error is not None
