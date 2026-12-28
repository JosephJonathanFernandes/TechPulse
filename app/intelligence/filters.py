"""Layer 1 rule-based filtering: validation, promo detection, age gate, and signal markers."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import timedelta

from app.extensions import ensure_utc, utcnow

PROMO_PATTERNS = [
    re.compile(r"\b(sponsored post|paid partnership|press release|advertorial)\b", re.I),
    re.compile(r"\b(limited[- ]time offer|buy now|sign up for our free webinar)\b", re.I),
    re.compile(r"\b(promo code|discount code|% off today|register now for our booth)\b", re.I),
    re.compile(r"\b(partner content|brand voice|special promotional)\b", re.I),
]

HIGH_PRIORITY_PATTERNS = [
    ("cve_mention", re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.I)),
    ("zero_day", re.compile(r"\b(zero[- ]day|0[- ]day)\b", re.I)),
    ("actively_exploited", re.compile(r"\b(actively exploited|in the wild|cisa kev)\b", re.I)),
    ("critical_rce", re.compile(r"\b(remote code execution|unauthenticated rce|cvss\s*(?:9|10)\.\d)\b", re.I)),
    ("major_model_release", re.compile(r"\b(releases?|launches?|announces?|introduces?)\s+(?:gpt|claude|gemini|llama|deepseek|qwen|mistral|alphafold)\b", re.I)),
    ("quantum_milestone", re.compile(r"\b(below[- ]threshold|fault[- ]tolerant|logical qubit|quantum error correction)\b", re.I)),
]


@dataclass
class FilterResult:
    reject_completely: bool = False
    is_filtered: bool = False
    reason: str | None = None
    high_priority_signals: list[str] = field(default_factory=list)


def detect_high_priority_signals(text: str, metadata: dict | None = None) -> list[str]:
    """Detect deterministic security/breakthrough signals for downstream scoring."""
    signals: list[str] = []
    for label, pattern in HIGH_PRIORITY_PATTERNS:
        if pattern.search(text):
            signals.append(label)
    if metadata:
        if metadata.get("is_kev"):
            signals.append("cisa_kev")
        if metadata.get("actively_exploited") and "actively_exploited" not in signals:
            signals.append("actively_exploited")
        cvss = metadata.get("cvss_score")
        if isinstance(cvss, (int, float)) and cvss >= 9.0:
            signals.append("cvss_critical")
    return sorted(set(signals))


def evaluate_article_filters(raw_article, max_age_days: int = 14) -> FilterResult:
    """Validate completeness, flag promotional noise, enforce age window, and tag signals."""
    title = (raw_article.title or "").strip()
    url = (raw_article.canonical_url or raw_article.url or "").strip()
    if len(title) < 8 or not url.startswith(("http://", "https://")):
        return FilterResult(
            reject_completely=True,
            is_filtered=True,
            reason="malformed_missing_title_or_url",
        )

    combined = f"{title} {raw_article.description or ''}"
    signals = detect_high_priority_signals(combined, getattr(raw_article, "metadata", None))

    for pattern in PROMO_PATTERNS:
        if pattern.search(combined):
            return FilterResult(
                reject_completely=False,
                is_filtered=True,
                reason="promotional_content",
                high_priority_signals=signals,
            )

    pub_dt = ensure_utc(getattr(raw_article, "published_at", None))
    if pub_dt is not None and max_age_days > 0:
        cutoff = utcnow() - timedelta(days=max_age_days)
        if pub_dt < cutoff:
            return FilterResult(
                reject_completely=False,
                is_filtered=True,
                reason="outside_age_window",
                high_priority_signals=signals,
            )

    return FilterResult(
        reject_completely=False,
        is_filtered=False,
        reason=None,
        high_priority_signals=signals,
    )
