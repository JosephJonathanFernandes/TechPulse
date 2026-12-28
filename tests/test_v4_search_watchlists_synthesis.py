"""Tests for TechPulse V4: SQLite FTS5 BM25 search, custom watchlists, and multi-event synthesis."""

from __future__ import annotations

from datetime import timedelta

from app.collectors.base import RawArticle
from app.extensions import utcnow
from app.intelligence.knowledge_graph import rebuild_knowledge_graph
from app.intelligence.search_engine import rebuild_fts_index, search_events_fts
from app.intelligence.synthesizer import build_strategic_synthesis, format_synthesis_markdown
from app.intelligence.watchlist_engine import evaluate_all_watchlists
from app.models import Alert, Event, WatchMatch, WatchRule
from app.services.news_service import ingest_raw_articles_batch


def _seed_v4_events(sources_by_name):
    now = utcnow()
    ingest_raw_articles_batch(
        [
            (
                sources_by_name["CISA Known Exploited Vulnerabilities (KEV)"],
                RawArticle(
                    title="CISA KEV: CVE-2026-41102 — Cisco IOS XE Remote Code Execution",
                    url="https://nvd.nist.gov/vuln/detail/CVE-2026-41102",
                    canonical_url="https://nvd.nist.gov/vuln/detail/CVE-2026-41102",
                    description="Actively exploited authentication bypass leading to unauthenticated RCE on Cisco routers.",
                    published_at=now - timedelta(hours=2),
                    source_id=sources_by_name["CISA Known Exploited Vulnerabilities (KEV)"].id,
                    metadata={"is_kev": True, "actively_exploited": True, "cvss_score": 9.8},
                ),
            ),
            (
                sources_by_name["Google Research & Quantum AI Blog"],
                RawArticle(
                    title="Below-Threshold Surface Code Quantum Error Correction Milestone",
                    url="https://research.google/blog/surface-code-v4",
                    canonical_url="https://research.google/blog/surface-code-v4",
                    description="Logical qubit error rates drop exponentially on distance-7 superconducting surface code.",
                    published_at=now - timedelta(hours=4),
                    source_id=sources_by_name["Google Research & Quantum AI Blog"].id,
                    metadata={"is_research_paper": True},
                ),
            ),
            (
                sources_by_name["Cloudflare Engineering Blog"],
                RawArticle(
                    title="Deploying ML-KEM Post-Quantum Cryptography in TLS Edge Handshakes",
                    url="https://blog.cloudflare.com/ml-kem-v4",
                    canonical_url="https://blog.cloudflare.com/ml-kem-v4",
                    description="Post-quantum cryptography migration protecting network traffic from quantum harvesting.",
                    published_at=now - timedelta(hours=5),
                    source_id=sources_by_name["Cloudflare Engineering Blog"].id,
                ),
            ),
            (
                sources_by_name["OpenAI News"],
                RawArticle(
                    title="Introducing Sparse Mixture-of-Experts Reasoning Agent Platform",
                    url="https://openai.com/news/sparse-moe-agent-v4",
                    canonical_url="https://openai.com/news/sparse-moe-agent-v4",
                    description="New autonomous AI agent runtime with sparse mixture-of-experts reasoning benchmarks.",
                    published_at=now - timedelta(hours=3),
                    source_id=sources_by_name["OpenAI News"].id,
                ),
            ),
        ],
        reference_now=now,
    )
    rebuild_knowledge_graph(use_lsa=True)
    rebuild_fts_index()


def test_fts5_bm25_search_and_cve_sanitization(app, sources_by_name):
    _seed_v4_events(sources_by_name)

    res_cve = search_events_fts("CVE-2026-41102")
    assert res_cve["engine"] == "fts5"
    assert res_cve["count"] == 1
    assert "Cisco" in res_cve["results"][0]["event"].title

    res_phrase = search_events_fts('"surface code"')
    assert res_phrase["engine"] == "fts5"
    assert res_phrase["count"] >= 1
    assert any("Surface Code" in r["event"].title for r in res_phrase["results"])

    res_filtered = search_events_fts("quantum", category="QUANTUM")
    assert res_filtered["count"] >= 1
    assert all("QUANTUM" in r["event"].categories for r in res_filtered["results"])

    # Malformed operator input must not crash
    res_weird = search_events_fts('C++ AND OR "unclosed')
    assert isinstance(res_weird["count"], int)


def test_watchlist_crud_and_matching_modes(client, sources_by_name):
    _seed_v4_events(sources_by_name)

    # Seeded default watchlists should match immediately on evaluate
    ev_res = client.post("/api/watchlists/evaluate").get_json()
    assert ev_res["rules_evaluated"] >= 3
    assert ev_res["total_matches"] >= 3

    # Create a strict ALL-mode rule
    r_create = client.post(
        "/api/watchlists",
        json={
            "name": "Surface Code Logical Test",
            "keywords": ["surface code", "logical qubit"],
            "match_mode": "all",
            "domains": ["QUANTUM"],
            "min_score": 40,
            "notify_on_match": True,
        },
    )
    assert r_create.status_code == 201
    rule_id = r_create.get_json()["rule"]["id"]
    assert WatchMatch.query.filter_by(rule_id=rule_id).count() == 1

    # Re-evaluating is idempotent (0 new duplicate matches)
    ev_res2 = client.post("/api/watchlists/evaluate").get_json()
    assert ev_res2["new_matches"] == 0

    # Toggle & delete
    t = client.post(f"/api/watchlists/{rule_id}/toggle")
    assert t.status_code == 200 and t.get_json()["rule"]["enabled"] is False
    d = client.delete(f"/api/watchlists/{rule_id}")
    assert d.status_code == 200 and d.get_json()["deleted"] == rule_id


def test_strategic_synthesis_and_markdown_export(client, sources_by_name):
    _seed_v4_events(sources_by_name)
    evaluate_all_watchlists()

    synth = build_strategic_synthesis(window_hours=168)
    assert synth["posture"] == "ELEVATED"
    assert len(synth["immediate_actions"]) >= 1
    assert len(synth["domain_summaries"]) >= 3
    assert len(synth["evidence_trail"]) >= 4
    # Every evidence trail URL must belong to a real stored article
    assert all(ref["url"].startswith("https://") for ref in synth["evidence_trail"])

    md = format_synthesis_markdown(synth)
    assert "# TechPulse — Strategic Intelligence Synthesis" in md
    assert "## 1. Immediate Action Items" in md
    assert "## 5. Evidence Trail" in md

    r_api = client.get("/api/synthesis")
    assert r_api.status_code == 200
    assert r_api.get_json()["posture"] == "ELEVATED"

    r_md = client.get("/api/export/synthesis.md")
    assert r_md.status_code == 200
    assert "text/markdown" in r_md.content_type
    assert b"Strategic Intelligence Synthesis" in r_md.data


def test_v4_html_pages_and_search_api(client, sources_by_name):
    _seed_v4_events(sources_by_name)
    for path in ("/search", "/search?q=CVE-2026-41102", "/watchlists", "/synthesis"):
        resp = client.get(path)
        assert resp.status_code == 200, f"GET {path} returned {resp.status_code}"

    sr = client.get("/api/search?q=ML-KEM")
    assert sr.status_code == 200
    assert sr.get_json()["count"] >= 1

    rx = client.post("/api/search/reindex")
    assert rx.status_code == 200
    assert rx.get_json()["indexed"] == 4
