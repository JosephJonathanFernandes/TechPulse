"""Tests for TechPulse V2: Knowledge Graph, Cross-Domain Discovery, LSA, Citations, Anomalies, and Personalization."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from app.collectors.base import RawArticle
from app.extensions import db, utcnow
from app.intelligence.anomaly_detector import (
    acknowledge_signal,
    detect_all_anomalies,
    dismiss_signal,
)
from app.intelligence.citation_analyzer import (
    CitationSnapshot,
    OpenAlexCitationProvider,
    SemanticScholarCitationProvider,
    analyze_event_paper,
    enrich_paper_citations,
)
from app.intelligence.event_clusterer import LsaSimilarityBackend
from app.intelligence.knowledge_graph import (
    export_graph_payload,
    extract_and_link_entities,
    extract_entities_from_text,
    rebuild_knowledge_graph,
)
from app.intelligence.personalization import (
    build_study_queue,
    rank_events_personalized,
    record_user_feedback,
)
from app.models import (
    AnomalySignal,
    Entity,
    Event,
    EventRelation,
    ResearchPaper,
    Tag,
    UserInterest,
)
from app.services.news_service import ingest_raw_articles_batch


def _seed_v2_events(sources_by_name):
    now = utcnow()
    items = [
        # Event 1: Quantum / Post-Quantum ML-KEM standard
        (
            sources_by_name["NIST Information Technology & Quantum News"],
            RawArticle(
                title="NIST Publishes ML-KEM and ML-DSA Post-Quantum Cryptography Migration Profile",
                url="https://www.nist.gov/news/ml-kem-ml-dsa-profile-v2",
                canonical_url="https://www.nist.gov/news/ml-kem-ml-dsa-profile-v2",
                description="Lattice-based post-quantum cryptography replacing RSA and ECC keys.",
                published_at=now - timedelta(hours=4),
                source_id=sources_by_name["NIST Information Technology & Quantum News"].id,
            ),
        ),
        # Event 2: Cybersecurity adopting ML-KEM (cross-domain bridge with Quantum!)
        (
            sources_by_name["Cloudflare Engineering Blog"],
            RawArticle(
                title="Deploying ML-KEM Post-Quantum Cryptography Across TLS Edge Networks",
                url="https://blog.cloudflare.com/ml-kem-tls-edge-v2",
                canonical_url="https://blog.cloudflare.com/ml-kem-tls-edge-v2",
                description="Cuts handshake latency while hardening VPN and TLS cryptography against harvest-now-decrypt-later attacks.",
                published_at=now - timedelta(hours=3),
                source_id=sources_by_name["Cloudflare Engineering Blog"].id,
            ),
        ),
        # Event 3: AI Research paper on arXiv with GitHub URL
        (
            sources_by_name["arXiv cs.LG"],
            RawArticle(
                title="FlashKV-Quant: Sub-4-Bit KV-Cache Compression for Long-Context Transformer Inference",
                url="https://arxiv.org/abs/2612.19042",
                canonical_url="https://arxiv.org/abs/2612.19042",
                description="Outlier-aware KV-cache quantization reducing GPU memory 4.2x. Code at https://github.com/example/flashkv-quant.",
                published_at=now - timedelta(hours=5),
                source_id=sources_by_name["arXiv cs.LG"].id,
                metadata={"is_research_paper": True, "author": "A. Rao, B. Chen"},
            ),
        ),
        # Event 4: AI Agent prompt injection security research (AI <-> CYBERSECURITY bridge)
        (
            sources_by_name["arXiv cs.AI"],
            RawArticle(
                title="Capability Tokens for Mitigating Prompt Injection in Autonomous AI Agents",
                url="https://arxiv.org/abs/2612.20118",
                canonical_url="https://arxiv.org/abs/2612.20118",
                description="Formal verification framework isolating untrusted tool outputs from LLM agent control flow.",
                published_at=now - timedelta(hours=6),
                source_id=sources_by_name["arXiv cs.AI"].id,
                metadata={"is_research_paper": True},
            ),
        ),
    ]
    ingest_raw_articles_batch(items, reference_now=now, max_age_days=30)
    return Event.query.order_by(Event.id.asc()).all(), now


def test_entity_extraction_and_idempotency(app, sources_by_name):
    found = extract_entities_from_text(
        "CISA confirmed CVE-2026-41102 remote code execution in Cisco IOS XE alongside ML-KEM deployment."
    )
    names = {e["name"] for e in found}
    assert "CVE-2026-41102" in names
    assert "CISA" in names
    assert "ML-KEM" in names
    assert "Cisco" in names

    events, _ = _seed_v2_events(sources_by_name)
    ev = events[0]
    first_count = len(extract_and_link_entities(ev))
    second_count = len(extract_and_link_entities(ev))
    assert first_count > 0
    assert first_count == second_count


def test_lsa_similarity_backend_returns_valid_scores():
    backend = LsaSimilarityBackend(n_components=4)
    query = "quantum error correction logical qubit surface code threshold"
    cands = [
        "surface code quantum error correction suppresses logical qubit errors",
        "rust compiler loop vectorizer optimization for risc-v cpu",
        "eu ai act compliance deadline for enterprise cloud platforms",
        "trapped ion quantum gate calibration for error correction",
        "distributed raft consensus fault injection simulation harness",
        "post quantum ml-kem lattice cryptography migration guidance",
    ]
    scores = backend.score_one_to_many(query, cands)
    assert len(scores) == len(cands)
    assert all(0.0 <= s <= 1.0001 for s in scores)
    assert scores[0] > scores[1]


def test_knowledge_graph_cross_domain_bridges_and_export(app, sources_by_name):
    _seed_v2_events(sources_by_name)
    stats = rebuild_knowledge_graph(use_lsa=True)
    assert stats["events_processed"] == 4
    assert stats["total_entities"] >= 5
    assert stats["total_relations"] >= 1
    assert stats["cross_domain_bridges"] >= 1

    payload = export_graph_payload(cross_domain_only=False)
    assert len(payload["nodes"]) == 4
    assert len(payload["edges"]) >= 1
    assert len(payload["hub_entities"]) >= 1
    assert any(e["is_cross_domain"] for e in payload["edges"])


def test_research_paper_extraction_and_mocked_citation_enrichment(app, sources_by_name):
    events, _ = _seed_v2_events(sources_by_name)
    paper_ev = next(e for e in events if "FlashKV-Quant" in e.title)
    paper = analyze_event_paper(paper_ev)
    assert paper is not None
    assert paper.arxiv_id == "2612.19042"
    assert paper.github_url == "https://github.com/example/flashkv-quant"
    assert "KV-Cache Quantization" in paper.concepts

    mock_provider = MagicMock()
    mock_provider.lookup.return_value = CitationSnapshot(
        citation_count=42,
        influential_citation_count=6,
        authors=["A. Rao", "B. Chen"],
        venue="ICLR",
        doi="10.48550/arXiv.2612.19042",
        references=["Attention Is All You Need"],
    )
    ok, msg = enrich_paper_citations(paper, mock_provider)
    assert ok is True
    assert "42" in msg
    assert paper.citation_count == 42
    assert paper.influential_citation_count == 6
    assert paper.citation_velocity > 0
    assert paper.doi == "10.48550/arXiv.2612.19042"


def test_citation_providers_parse_mocked_http_responses():
    oa_session = MagicMock()
    oa_resp = MagicMock(status_code=200)
    oa_resp.json.return_value = {
        "results": [
            {
                "cited_by_count": 15,
                "doi": "https://doi.org/10.1000/test",
                "authorships": [{"author": {"display_name": "Jane Doe"}}],
                "primary_location": {"source": {"display_name": "NeurIPS"}},
                "referenced_works": ["https://openalex.org/W1"],
            }
        ]
    }
    oa_session.get.return_value = oa_resp
    snap = OpenAlexCitationProvider(session=oa_session).lookup(None, None, "Test Paper")
    assert snap is not None and snap.citation_count == 15 and snap.venue == "NeurIPS"

    ss_session = MagicMock()
    ss_resp = MagicMock(status_code=200)
    ss_resp.json.return_value = {
        "citationCount": 30,
        "influentialCitationCount": 5,
        "authors": [{"name": "John Smith"}],
        "venue": "CCS",
        "externalIds": {"DOI": "10.1145/test"},
        "references": [{"title": "Ref A"}],
    }
    ss_session.get.return_value = ss_resp
    snap2 = SemanticScholarCitationProvider(session=ss_session).lookup("2612.19042v1", None, "Test")
    assert snap2 is not None and snap2.citation_count == 30 and snap2.influential_citation_count == 5


def test_anomaly_detection_and_lifecycle(app, sources_by_name):
    _, now = _seed_v2_events(sources_by_name)
    # Add 3 high-reliability CISA items in 24h to trigger source_spike
    cisa = sources_by_name["CISA Cybersecurity Advisories"]
    extra = [
        (
            cisa,
            RawArticle(
                title=f"CISA Advisory #{i}: Critical Network Appliance Vulnerability CVE-2026-7000{i}",
                url=f"https://www.cisa.gov/advisory-spike-{i}",
                canonical_url=f"https://www.cisa.gov/advisory-spike-{i}",
                description="Official security advisory covering active remote code execution flaw.",
                published_at=now - timedelta(hours=1),
                source_id=cisa.id,
            ),
        )
        for i in range(1, 4)
    ]
    ingest_raw_articles_batch(extra, reference_now=now)
    rebuild_knowledge_graph(use_lsa=True)

    stats = detect_all_anomalies(reference_now=now)
    assert stats["total_active_signals"] >= 1
    sig_types = {s.signal_type for s in AnomalySignal.query.all()}
    assert "source_spike" in sig_types or "weak_signal" in sig_types
    assert "topic_burst" in sig_types or "cross_domain_convergence" in sig_types

    sig = AnomalySignal.query.first()
    acknowledge_signal(sig.id)
    assert sig.status == "acknowledged"
    dismiss_signal(sig.id)
    assert sig.status == "dismissed"


def test_adaptive_feedback_and_study_queue(app, sources_by_name, owner_user):
    events, _ = _seed_v2_events(sources_by_name)
    rebuild_knowledge_graph(use_lsa=True)
    target_ev = next(e for e in events if "FlashKV-Quant" in e.title)

    llm_tag = Tag.query.filter_by(name="LLM").first()
    before_w = (
        UserInterest.query.filter_by(user_id=owner_user.id, tag_id=llm_tag.id).first().weight
        if llm_tag
        else None
    )

    res = record_user_feedback(owner_user.id, target_ev.id, "upvote")
    assert res["action"] == "upvote"
    assert len(res["updated_tags"]) >= 1
    if llm_tag and before_w is not None:
        after_w = UserInterest.query.filter_by(user_id=owner_user.id, tag_id=llm_tag.id).first().weight
        assert after_w >= before_w

    ranked = rank_events_personalized(events, owner_user.id)
    assert len(ranked) == len(events)
    assert "personalized_score" in ranked[0]

    queue_before = build_study_queue(owner_user.id, limit=10)
    assert any(item["event"].id == target_ev.id for item in queue_before)

    # Mark studied -> removed from study queue
    record_user_feedback(owner_user.id, target_ev.id, "studied")
    queue_after = build_study_queue(owner_user.id, limit=10)
    assert all(item["event"].id != target_ev.id for item in queue_after)


def test_v2_routes_and_api_endpoints(client, sources_by_name):
    events, _ = _seed_v2_events(sources_by_name)
    rebuild_knowledge_graph(use_lsa=True)
    detect_all_anomalies()

    # HTML pages
    for path in ("/graph", "/signals", "/study", f"/events/{events[0].id}"):
        resp = client.get(path)
        assert resp.status_code == 200, f"GET {path} returned {resp.status_code}"

    # JSON APIs
    g = client.get("/api/graph").get_json()
    assert "nodes" in g and "edges" in g and "hub_entities" in g

    s = client.get("/api/signals").get_json()
    assert "signals" in s

    p = client.get("/api/papers").get_json()
    assert p["count"] >= 1

    sq = client.get("/api/study-queue").get_json()
    assert "items" in sq

    conn = client.get(f"/api/events/{events[0].id}/connections").get_json()
    assert "entities" in conn and "connections" in conn

    fb = client.post(f"/api/events/{events[0].id}/feedback", json={"action": "upvote"})
    assert fb.status_code == 200
    assert fb.get_json()["action"] == "upvote"

    # Detection trigger endpoint
    det = client.post("/api/signals/detect")
    assert det.status_code == 200
    assert "anomaly_signals" in det.get_json()
