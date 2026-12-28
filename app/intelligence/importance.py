"""Layer 3: Deterministic, explainable importance scoring engine."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from app.extensions import ensure_utc, utcnow

WEIGHT_NOVELTY = 0.25
WEIGHT_TECH_SIG = 0.25
WEIGHT_IMPACT = 0.20
WEIGHT_CREDIBILITY = 0.15
WEIGHT_RELEVANCE = 0.15

UNVERIFIED_PATTERNS = re.compile(
    r"\b(rumor|rumour|rumored|alleged|allegedly|unconfirmed|unverified|reportedly leaked|speculation|hearsay|anonymous tip|might be planning)\b",
    re.I,
)
CONFIRMED_PATTERNS = re.compile(
    r"\b(officially announced|official advisory|confirmed|published|released|added to.*kev|peer[- ]reviewed|security advisory|cve-\d{4}-\d{4,7}|patches available|general availability|ga release)\b",
    re.I,
)
NOVELTY_HIGH_PATTERNS = re.compile(
    r"\b(breakthrough|first[- ]ever|world[- ]first|zero[- ]day|0[- ]day|actively exploited|major release|launches?|introduces?|unveils?|new architecture|below[- ]threshold|fault[- ]tolerant|critical vulnerability)\b",
    re.I,
)
TECH_DEPTH_PATTERNS = re.compile(
    r"\b(cve-\d{4}-\d{4,7}|cvss|rce|remote code execution|surface code|logical qubit|error correction|benchmark|architecture|algorithm|compiler|kernel|ebpf|cryptograph|post[- ]quantum|ml-?kem|ml-?dsa|sparse|mixture[- ]of[- ]experts|moe|reasoning|formal verification|consensus|raft|chiplets?|euv|2nm|3nm|arxiv|quant-ph|cs\.ai|cs\.lg|cs\.cl|open[- ]weights?|memory safety|sandbox escape|authentication bypass|quantization|kv[- ]cache|prompt injection|capability tokens?|deterministic simulation|ldpc|supply[- ]chain malware|ddos|botnet|post[- ]mortem|ensemble diffusion|alphafold)\b",
    re.I,
)
ECOSYSTEM_IMPACT_PATTERNS = re.compile(
    r"\b(linux|windows|macos|ios|android|chrome|openssl|nginx|apache|cisco|fortinet|ivanti|vmware|veeam|kubernetes|docker|aws|azure|gcp|cloudflare|python|pypi|node\.js|react|next\.js|pytorch|tensorflow|cuda|enterprise|global|millions of|infrastructure|critical|supply[- ]chain|bgp|dns|tls|encryption|frontier|gpt|claude|gemini|llama|deepseek|cdn|outage|long[- ]context|autonomous ai agents?|cyclone|forecasting|battery|electrolyte)\b",
    re.I,
)
OPINION_PATTERNS = re.compile(
    r"\b(opinion|editorial|commentary|my thoughts|podcast|week in review|roundup|newsletter|why i think|prediction)\b",
    re.I,
)


def _clamp(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 2)


def calculate_importance(
    novelty: float,
    technical_significance: float,
    impact: float,
    credibility: float,
    relevance: float,
) -> float:
    """Exact deterministic weighted importance score in [0, 100]."""
    total = (
        WEIGHT_NOVELTY * novelty
        + WEIGHT_TECH_SIG * technical_significance
        + WEIGHT_IMPACT * impact
        + WEIGHT_CREDIBILITY * credibility
        + WEIGHT_RELEVANCE * relevance
    )
    return _clamp(total)


def score_to_priority(total_score: float) -> str:
    if total_score >= 85.0:
        return "critical"
    if total_score >= 65.0:
        return "important"
    if total_score >= 40.0:
        return "moderate"
    return "low"


@dataclass
class ScoreBreakdown:
    novelty: float
    technical_significance: float
    impact: float
    credibility: float
    relevance: float
    total_score: float
    priority: str
    verification_status: str
    priority_override: bool
    reasons: dict[str, list[str]] = field(default_factory=dict)

    def explanation_json(self) -> str:
        return json.dumps(
            {
                "formula": "I = 0.25*N + 0.25*T + 0.20*P + 0.15*C + 0.15*R",
                "verification_status": self.verification_status,
                "priority_override": self.priority_override,
                "reasons": self.reasons,
            }
        )


def evaluate_verification_status(
    text: str,
    max_source_reliability: float,
    metadata_list: list[dict],
) -> tuple[str, str]:
    """Separate event verification status from publisher credibility."""
    if UNVERIFIED_PATTERNS.search(text):
        return "unverified", "Contains rumor/alleged/unconfirmed claim markers"
    if any(m.get("is_kev") or m.get("actively_exploited") for m in metadata_list):
        return "confirmed", "Confirmed by official exploited-vulnerability catalog"
    if max_source_reliability >= 90 and CONFIRMED_PATTERNS.search(text):
        return "confirmed", "Confirmed by high-reliability primary source"
    if max_source_reliability >= 92:
        return "confirmed", "Published directly by primary official/standards source"
    if len(metadata_list) >= 2 and max_source_reliability >= 80:
        return "reported", "Reported by multiple reputable sources"
    return "reported", "Reported by source without primary official confirmation marker"


def score_event_data(
    title: str,
    description: str,
    primary_category: str,
    all_tags: list[str],
    source_reliabilities: list[float],
    metadata_list: list[dict],
    published_at,
    interest_weights: dict[str, float] | None = None,
    reference_now=None,
) -> ScoreBreakdown:
    """Compute a pure deterministic ScoreBreakdown from event inputs."""
    text = f"{title} {description or ''}"
    now = ensure_utc(reference_now) or utcnow()
    pub_dt = ensure_utc(published_at) or now
    age_hours = max(0.0, (now - pub_dt).total_seconds() / 3600.0)
    unique_sources = len(source_reliabilities)
    max_rel = max(source_reliabilities) if source_reliabilities else 60.0
    avg_rel = (
        sum(source_reliabilities) / len(source_reliabilities)
        if source_reliabilities
        else 60.0
    )

    is_kev = any(m.get("is_kev") for m in metadata_list)
    is_actively_exploited = any(m.get("actively_exploited") for m in metadata_list)
    max_cvss = max(
        (
            float(m["cvss_score"])
            for m in metadata_list
            if isinstance(m.get("cvss_score"), (int, float))
        ),
        default=0.0,
    )
    has_research = any(m.get("is_research_paper") for m in metadata_list) or (
        "RESEARCH_PAPER" in all_tags
    )
    is_opinion = bool(OPINION_PATTERNS.search(text))

    # Separate verification status from source credibility
    verification_status, verif_reason = evaluate_verification_status(
        text, max_rel, metadata_list
    )

    # 1. Novelty (N)
    novelty_reasons: list[str] = []
    n = 48.0
    if age_hours <= 12:
        n += 20
        novelty_reasons.append("Published within last 12h (+20)")
    elif age_hours <= 36:
        n += 14
        novelty_reasons.append("Published within last 36h (+14)")
    elif age_hours <= 72:
        n += 8
        novelty_reasons.append("Published within last 72h (+8)")
    elif age_hours > 168:
        n -= 10
        novelty_reasons.append("Older than 7 days (-10)")

    nov_matches = NOVELTY_HIGH_PATTERNS.findall(text)
    if nov_matches:
        boost = min(26.0, 12.0 + len(set(m.lower() for m in nov_matches)) * 5.0)
        n += boost
        novelty_reasons.append(f"Novelty markers detected: +{boost:.0f}")
    if is_kev or is_actively_exploited:
        n += 15
        novelty_reasons.append("Active exploitation / KEV addition (+15)")
    if is_opinion:
        n -= 18
        novelty_reasons.append("Opinion/roundup framing (-18)")
    if verification_status == "unverified":
        n -= 12
        novelty_reasons.append("Unverified claim novelty discount (-12)")
    n = _clamp(n)

    # 2. Technical Significance (T)
    tech_reasons: list[str] = []
    t = 40.0
    tech_hits = set(m.lower() for m in TECH_DEPTH_PATTERNS.findall(text))
    if tech_hits:
        boost = min(38.0, len(tech_hits) * 7.5)
        t += boost
        tech_reasons.append(f"Technical specificity ({len(tech_hits)} terms): +{boost:.0f}")
    if max_cvss >= 9.0 or is_kev:
        t += 22
        tech_reasons.append("Critical vulnerability severity (+22)")
    elif max_cvss >= 7.0:
        t += 12
        tech_reasons.append(f"High CVSS {max_cvss:.1f} (+12)")
    if has_research:
        t += 14
        tech_reasons.append("Primary research paper / preprint (+14)")
    if primary_category in {"QUANTUM", "CYBERSECURITY", "COMPUTER_SCIENCE"}:
        t += 6
        tech_reasons.append(f"Core technical domain {primary_category} (+6)")
    if is_opinion:
        t -= 16
        tech_reasons.append("Low technical depth / commentary (-16)")
    t = _clamp(t)

    # 3. Potential Impact (P)
    impact_reasons: list[str] = []
    p = 38.0
    if unique_sources >= 4:
        p += 30
        impact_reasons.append(f"Broad corroboration ({unique_sources} sources, +30)")
    elif unique_sources == 3:
        p += 24
        impact_reasons.append("3 independent sources covering event (+24)")
    elif unique_sources == 2:
        p += 14
        impact_reasons.append("2 independent sources covering event (+14)")
    else:
        impact_reasons.append("Single source report so far (+0)")

    eco_hits = set(m.lower() for m in ECOSYSTEM_IMPACT_PATTERNS.findall(text))
    if eco_hits:
        boost = min(28.0, len(eco_hits) * 6.5)
        p += boost
        impact_reasons.append(f"Ecosystem scope ({len(eco_hits)} indicators): +{boost:.0f}")
    if is_kev or is_actively_exploited or max_cvss >= 9.0:
        p += 20
        impact_reasons.append("Immediate operational security impact (+20)")
    if is_opinion:
        p -= 12
        impact_reasons.append("Commentary rather than operational event (-12)")
    p = _clamp(p)

    # 4. Source Credibility (C)
    cred_reasons: list[str] = []
    c = avg_rel
    cred_reasons.append(f"Average source reliability: {avg_rel:.1f}")
    if max_rel >= 95:
        c += 4
        cred_reasons.append("Official advisory/standards source bonus (+4)")
    if unique_sources >= 3:
        c += 5
        cred_reasons.append("Multi-source corroboration bonus (+5)")
    elif unique_sources == 2:
        c += 2
        cred_reasons.append("Dual-source corroboration bonus (+2)")
    c = _clamp(c)
    cred_reasons.append(f"Verification status [{verification_status}]: {verif_reason}")

    # 5. Personal Relevance (R)
    rel_reasons: list[str] = []
    if interest_weights:
        matched_weights = [
            interest_weights[tag]
            for tag in ([primary_category] + list(all_tags))
            if tag in interest_weights
        ]
        if matched_weights:
            # Blend top match with average match so strong interest in a primary topic matters clearly
            top_w = max(matched_weights)
            avg_w = sum(matched_weights) / len(matched_weights)
            r = _clamp(0.65 * top_w + 0.35 * avg_w)
            rel_reasons.append(
                f"Matched {len(matched_weights)} user interest tag(s) (top={top_w:.0f}, avg={avg_w:.0f})"
            )
        else:
            r = 50.0
            rel_reasons.append("No matching interest weights; neutral baseline (50)")
    else:
        r = 50.0
        rel_reasons.append("Default neutral personal relevance (50)")

    total = calculate_importance(n, t, p, c, r)
    priority = score_to_priority(total)

    # Dedicated override for confirmed high-severity cybersecurity advisories
    override = False
    override_reasons: list[str] = []
    if (
        primary_category == "CYBERSECURITY"
        and verification_status != "unverified"
        and max_rel >= 90.0
        and (
            is_kev
            or is_actively_exploited
            or max_cvss >= 9.0
            or ("zero-day" in text.lower() and "actively exploited" in text.lower())
        )
    ):
        override = True
        priority = "critical"
        total = max(total, 88.0)
        override_reasons.append(
            "Priority override: confirmed high-severity security advisory from high-reliability source"
        )

    # Unverified rumors cannot be escalated to critical automatically
    if verification_status == "unverified" and priority == "critical":
        priority = "moderate"
        override_reasons.append(
            "Capped at moderate: unverified claim cannot auto-escalate to critical"
        )

    reasons = {
        "novelty": novelty_reasons,
        "technical_significance": tech_reasons,
        "impact": impact_reasons,
        "credibility": cred_reasons,
        "relevance": rel_reasons,
    }
    if override_reasons:
        reasons["override"] = override_reasons

    return ScoreBreakdown(
        novelty=n,
        technical_significance=t,
        impact=p,
        credibility=c,
        relevance=r,
        total_score=_clamp(total),
        priority=priority,
        verification_status=verification_status,
        priority_override=override,
        reasons=reasons,
    )
