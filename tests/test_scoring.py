"""Tests for deterministic importance scoring, security overrides, verification, and history."""

from __future__ import annotations

from app.collectors.base import RawArticle
from app.extensions import utcnow
from app.intelligence.importance import calculate_importance, score_event_data
from app.models import Event, EventScore, Tag, UserInterest
from app.services.news_service import ingest_raw_articles_batch, score_and_persist_event


def test_formula_exactness():
    assert calculate_importance(80, 90, 60, 100, 50) == (
        0.25 * 80 + 0.25 * 90 + 0.20 * 60 + 0.15 * 100 + 0.15 * 50
    )


def test_scoring_is_deterministic():
    now = utcnow()
    args = dict(
        title="Below-threshold surface code quantum error correction milestone",
        description="Logical qubit error rates suppressed exponentially on cryogenic chip.",
        primary_category="QUANTUM",
        all_tags=["QUANTUM_ERROR_CORRECTION", "QUANTUM_HARDWARE"],
        source_reliabilities=[93.0, 91.0],
        metadata_list=[{"is_research_paper": True}, {}],
        published_at=now,
        interest_weights={"QUANTUM": 85.0, "QUANTUM_ERROR_CORRECTION": 90.0},
        reference_now=now,
    )
    s1 = score_event_data(**args)
    s2 = score_event_data(**args)
    assert s1.total_score == s2.total_score
    assert s1.novelty == s2.novelty
    assert s1.technical_significance == s2.technical_significance
    assert s1.impact == s2.impact
    assert s1.credibility == s2.credibility
    assert s1.relevance == s2.relevance


def test_confirmed_kev_security_override():
    now = utcnow()
    bd = score_event_data(
        title="CISA KEV: CVE-2026-44001 actively exploited zero-day",
        description="Remote code execution in Cisco IOS XE.",
        primary_category="CYBERSECURITY",
        all_tags=["CVE", "ZERO_DAY"],
        source_reliabilities=[99.0],
        metadata_list=[{"is_kev": True, "actively_exploited": True, "cvss_score": 9.8}],
        published_at=now,
        reference_now=now,
    )
    assert bd.priority_override is True
    assert bd.priority == "critical"
    assert bd.verification_status == "confirmed"
    assert bd.total_score >= 88.0


def test_reputable_source_with_unverified_rumor_is_not_confirmed():
    now = utcnow()
    bd = score_event_data(
        title="Rumor: Unconfirmed reports allege breakthrough quantum processor",
        description="Anonymous tip claims allegedly leaked benchmark, no official confirmation.",
        primary_category="QUANTUM",
        all_tags=["QUANTUM_HARDWARE"],
        source_reliabilities=[92.0],  # High credibility source!
        metadata_list=[{}],
        published_at=now,
        reference_now=now,
    )
    assert bd.credibility >= 90.0
    assert bd.verification_status == "unverified"
    assert bd.priority != "critical"


def test_score_history_and_interest_weight_effect(app, sources_by_name, owner_user):
    src = sources_by_name["IBM Quantum Blog"]
    now = utcnow()
    ingest_raw_articles_batch(
        [
            (
                src,
                RawArticle(
                    title="IBM Quantum Tests Modular Cryogenic Coupler for Logical Qubits",
                    url="https://ibm.com/quantum/blog/modular-coupler",
                    canonical_url="https://ibm.com/quantum/blog/modular-coupler",
                    description="Experimental superconducting qubit coupler improving gate fidelity.",
                    published_at=now,
                    source_id=src.id,
                ),
            )
        ],
        user=owner_user,
        reference_now=now,
    )
    ev = Event.query.first()
    first_score = ev.latest_score

    # Lower user interest in QUANTUM and re-score
    q_tag = Tag.query.filter_by(name="QUANTUM").first()
    ui = UserInterest.query.filter_by(user_id=owner_user.id, tag_id=q_tag.id).first()
    ui.weight = 10.0
    score_and_persist_event(ev, user=owner_user, reference_now=now)

    assert EventScore.query.filter_by(event_id=ev.id).count() == 2
    assert ev.latest_score < first_score
