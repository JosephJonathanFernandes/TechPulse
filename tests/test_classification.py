"""Tests for multi-label classification, secondary tags, and promotional filtering."""

from __future__ import annotations

from app.collectors.base import RawArticle
from app.extensions import utcnow
from app.intelligence.classifier import classify_text
from app.intelligence.filters import evaluate_article_filters


def test_multilabel_classification_cross_domain():
    res = classify_text(
        title="AI Agents Discover Zero-Day Buffer Overflow CVE-2026-77123 in Linux Kernel Compiler",
        description="LLM-assisted fuzzing found a remote code execution vulnerability in LLVM and Linux eBPF.",
    )
    assert "CYBERSECURITY" in res.categories
    assert "AI" in res.categories
    assert "COMPUTER_SCIENCE" in res.categories
    assert "CVE" in res.secondary_tags
    assert "ZERO_DAY" in res.secondary_tags
    assert "AGENTS" in res.secondary_tags
    assert "COMPILER" in res.secondary_tags


def test_all_six_domains_supported():
    samples = {
        "AI": "Large language model fine-tuning with reinforcement learning",
        "CYBERSECURITY": "Critical ransomware exploit targeting firewall VPN CVE-2026-10001",
        "QUANTUM": "Below-threshold quantum error correction on superconducting logical qubits",
        "COMPUTER_SCIENCE": "Lock-free Raft consensus algorithm for distributed systems database",
        "EMERGING_TECH": "TSMC 2nm EUV semiconductor chiplet lithography advances for robotics",
        "INDUSTRY": "EU AI Act compliance deadline drives hyperscaler cloud capex policy",
    }
    for expected_cat, text in samples.items():
        res = classify_text(title=text)
        assert expected_cat in res.categories, f"{expected_cat} missing in {res.categories}"


def test_promo_filter_flags_sponsored_content():
    raw = RawArticle(
        title="Sponsored Post: Register Now for Our Free Webinar and Save 40% With Promo Code",
        url="https://example.com/sponsored-webinar",
        canonical_url="https://example.com/sponsored-webinar",
        description="Limited-time offer for our paid partnership booth.",
        published_at=utcnow(),
    )
    res = evaluate_article_filters(raw)
    assert res.is_filtered is True
    assert res.reason == "promotional_content"
