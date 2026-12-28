"""V4 Deterministic Multi-Event Executive Intelligence Synthesizer (zero hallucination)."""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from app.extensions import utcnow
from app.models import (
    AnomalySignal,
    Event,
    EventRelation,
    ResearchPaper,
    WatchMatch,
)

DOMAINS = [
    "AI",
    "CYBERSECURITY",
    "QUANTUM",
    "COMPUTER_SCIENCE",
    "EMERGING_TECH",
    "INDUSTRY",
]


def build_strategic_synthesis(
    window_hours: int = 168,
    dashboard_base_url: str = "http://127.0.0.1:5000",
) -> dict:
    """Synthesize active intelligence deterministically across all domains with full source traceability."""
    now = utcnow()
    cutoff = now - timedelta(hours=window_hours)

    events = (
        Event.query.filter(Event.status == "active", Event.last_seen_at >= cutoff)
        .order_by(Event.latest_score.desc(), Event.last_seen_at.desc())
        .all()
    )
    if not events:
        events = (
            Event.query.filter_by(status="active")
            .order_by(Event.latest_score.desc())
            .all()
        )

    # 1. Immediate Action Items (confirmed critical / priority override)
    immediate_actions = [
        ev for ev in events if ev.priority == "critical" and ev.verification_status != "unverified"
    ][:6]

    # 2. Cross-Domain Convergences
    bridges = (
        EventRelation.query.filter_by(is_cross_domain=True)
        .order_by(EventRelation.strength.desc())
        .limit(8)
        .all()
    )

    # 3. Domain Thematic Posture
    by_domain: dict[str, list[Event]] = defaultdict(list)
    for ev in events:
        by_domain[ev.primary_category].append(ev)

    domain_summaries = []
    for dom in DOMAINS:
        dom_events = by_domain.get(dom, [])
        if not dom_events:
            continue
        crit_cnt = sum(1 for e in dom_events if e.priority == "critical")
        imp_cnt = sum(1 for e in dom_events if e.priority == "important")
        avg_score = round(sum(e.latest_score for e in dom_events) / len(dom_events), 1)
        lead = dom_events[0]
        domain_summaries.append(
            {
                "domain": dom,
                "event_count": len(dom_events),
                "critical_count": crit_cnt,
                "important_count": imp_cnt,
                "avg_score": avg_score,
                "lead_event": lead.to_dict(),
                "top_tags": list(
                    dict.fromkeys(t for e in dom_events[:5] for t in e.secondary_tags)
                )[:6],
            }
        )

    # 4. Research Frontier
    papers = (
        ResearchPaper.query.order_by(ResearchPaper.impact_score.desc())
        .limit(5)
        .all()
    )

    # 5. Active Watchlist Triggers & Weak Signals
    watch_hits = (
        WatchMatch.query.order_by(WatchMatch.matched_at.desc()).limit(6).all()
    )
    signals = (
        AnomalySignal.query.filter_by(status="active")
        .order_by(AnomalySignal.z_score.desc())
        .limit(6)
        .all()
    )

    # 6. Complete Evidence Trail (deduplicated original source URLs)
    evidence_urls: dict[str, dict] = {}
    for ev in events[:20]:
        for art in ev.articles:
            if art.url not in evidence_urls:
                evidence_urls[art.url] = {
                    "url": art.url,
                    "title": art.title,
                    "source": art.source.name if art.source else "Source",
                    "event_id": ev.id,
                }

    posture = "ELEVATED" if immediate_actions else ("ACTIVE" if len(events) >= 5 else "QUIET")
    headline = (
        f"{len(immediate_actions)} critical action item(s), {len(bridges)} cross-domain bridge(s), "
        f"and {len(events)} active events across {len(domain_summaries)} domain(s)."
    )

    return {
        "generated_at": now.isoformat(),
        "window_hours": window_hours,
        "posture": posture,
        "headline": headline,
        "total_events": len(events),
        "immediate_actions": [e.to_dict(include_details=False) for e in immediate_actions],
        "immediate_action_events": immediate_actions,
        "cross_domain_bridges": [b.to_dict() for b in bridges],
        "domain_summaries": domain_summaries,
        "research_frontier": [p.to_dict() for p in papers],
        "watchlist_hits": [w.to_dict() for w in watch_hits],
        "active_signals": [s.to_dict() for s in signals],
        "evidence_trail": list(evidence_urls.values())[:30],
        "dashboard_base_url": dashboard_base_url.rstrip("/"),
    }


def format_synthesis_markdown(synth: dict) -> str:
    """Format a deterministic strategic synthesis dict as traceable Markdown."""
    base = synth["dashboard_base_url"]
    lines = [
        f"# TechPulse — Strategic Intelligence Synthesis",
        "",
        f"- **Generated:** `{synth['generated_at']}`",
        f"- **Posture:** **`{synth['posture']}`**",
        f"- **Summary:** {synth['headline']}",
        "",
        "## 1. Immediate Action Items",
        "",
    ]
    if synth["immediate_actions"]:
        for ev in synth["immediate_actions"]:
            lines.append(
                f"- **[{ev['title']}]({base}/events/{ev['id']})** — `{ev['primary_category']}` | "
                f"Score `{ev['latest_score']}` | `{ev['verification_status']}`"
            )
    else:
        lines.append("_No confirmed critical action items in this window._")

    lines.extend(["", "## 2. Cross-Domain Convergences", ""])
    if synth["cross_domain_bridges"]:
        for b in synth["cross_domain_bridges"]:
            lines.append(
                f"- **{b['source_category']} ↔ {b['target_category']}** (`{b['strength']}`): "
                f"{b['explanation']} ([#{b['source_event_id']}]({base}/events/{b['source_event_id']}) ↔ "
                f"[#{b['target_event_id']}]({base}/events/{b['target_event_id']}))"
            )
    else:
        lines.append("_No cross-domain bridges detected yet._")

    lines.extend(["", "## 3. Domain Thematic Posture", ""])
    for ds in synth["domain_summaries"]:
        lead = ds["lead_event"]
        lines.append(
            f"### {ds['domain']} ({ds['event_count']} events · avg `{ds['avg_score']}` · "
            f"{ds['critical_count']} critical / {ds['important_count']} important)"
        )
        lines.append(f"- Lead: [{lead['title']}]({base}/events/{lead['id']})")
        if ds["top_tags"]:
            lines.append(f"- Tags: {', '.join(f'`{t}`' for t in ds['top_tags'])}")
        lines.append("")

    lines.extend(["## 4. Research Frontier", ""])
    if synth["research_frontier"]:
        for p in synth["research_frontier"]:
            lines.append(
                f"- **[{p['title']}]({base}/events/{p['event_id']})** — Impact `{p['impact_score']}`, "
                f"Citations `{p['citation_count']}`"
            )
    else:
        lines.append("_No indexed research papers in this window._")

    lines.extend(["", "## 5. Evidence Trail (Primary Sources)", ""])
    for ref in synth["evidence_trail"]:
        lines.append(f"- [{ref['title']}]({ref['url']}) — *{ref['source']}* (Event `#{ref['event_id']}`)")
    lines.append("")
    return "\n".join(lines)
