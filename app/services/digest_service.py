"""Consolidated daily intelligence digest generator."""

from __future__ import annotations

from collections import Counter
from datetime import timedelta

from app.extensions import to_local_tz, utcnow
from app.models import Event, Tag, EventTag
from app.notifications.templates import DAILY_DIGEST_TEMPLATE


def build_daily_digest(
    tz_name: str = "Asia/Kolkata",
    max_items: int = 8,
    window_hours: int = 48,
    dashboard_base_url: str = "http://127.0.0.1:5000",
) -> dict:
    """Assemble structured daily briefing data (5–10 top developments, research pick, watchlist)."""
    now = utcnow()
    cutoff = now - timedelta(hours=window_hours)

    events = (
        Event.query.filter(Event.status == "active", Event.last_seen_at >= cutoff)
        .order_by(Event.latest_score.desc(), Event.last_seen_at.desc())
        .all()
    )
    # Fallback to all active events if window is sparse (e.g. fresh offline demo DB)
    if not events:
        events = (
            Event.query.filter(Event.status == "active")
            .order_by(Event.latest_score.desc(), Event.last_seen_at.desc())
            .all()
        )

    top_developments = [
        e for e in events if e.priority in {"critical", "important"}
    ][:max_items]
    if len(top_developments) < 5:
        seen_ids = {e.id for e in top_developments}
        for e in events:
            if e.id not in seen_ids and e.priority == "moderate":
                top_developments.append(e)
                seen_ids.add(e.id)
                if len(top_developments) >= 5:
                    break

    # Today's Research Pick: highest-scoring event with RESEARCH_PAPER or OPEN_SOURCE tag
    research_candidates = (
        Event.query.filter(Event.status == "active")
        .join(EventTag, EventTag.event_id == Event.id)
        .join(Tag, Tag.id == EventTag.tag_id)
        .filter(Tag.name.in_(["RESEARCH_PAPER", "OPEN_SOURCE"]))
        .order_by(Event.latest_score.desc())
        .limit(5)
        .all()
    )
    top_ids = {e.id for e in top_developments}
    research_pick = next(
        (e for e in research_candidates if e.id not in top_ids),
        research_candidates[0] if research_candidates else None,
    )

    # Watchlist: moderate events not in top_developments
    watchlist = [
        e for e in events if e.id not in top_ids and e.priority == "moderate"
    ][:4]

    cat_counts = Counter(e.primary_category for e in top_developments)
    local_now = to_local_tz(now, tz_name)
    date_label = local_now.strftime("%Y-%m-%d") if local_now else now.strftime("%Y-%m-%d")

    return {
        "date": date_label,
        "timezone": tz_name,
        "category_counts": dict(cat_counts),
        "top_developments": top_developments,
        "research_pick": research_pick,
        "watchlist": watchlist,
        "dashboard_link": f"{dashboard_base_url.rstrip('/')}/",
    }


def format_daily_digest_text(digest: dict) -> str:
    """Format a structured digest dict into Section F08 / 6.1 plain-text briefing."""
    cat_lines = [
        f"{cat}: {count} development{'s' if count != 1 else ''}"
        for cat, count in sorted(digest["category_counts"].items())
    ]
    category_counts_text = "\n".join(cat_lines) if cat_lines else "No new developments."

    dev_blocks: list[str] = []
    for idx, ev in enumerate(digest["top_developments"], start=1):
        summary = ev.latest_summary
        sources = sorted({a.source.name for a in ev.articles if a.source})
        source_str = " | ".join(sources[:3]) if sources else "Unknown"
        if summary:
            what = summary.what_happened[:240]
            tech = summary.what_is_new[:220]
            why = summary.significance[:220]
        else:
            what = (ev.description or ev.title)[:240]
            tech = f"Classified under {', '.join(ev.categories)} ({ev.source_count} source(s))."
            why = f"Deterministic importance score: {ev.latest_score:.1f}/100 ({ev.priority.upper()})."
        dev_blocks.append(
            f"{idx}. {ev.title}\n"
            f"   Category: {ev.primary_category} | Priority: {ev.priority.title()} | Score: {ev.latest_score:.1f}\n"
            f"   What happened: {what}\n"
            f"   Technical significance: {tech}\n"
            f"   Why it matters: {why}\n"
            f"   Sources: {source_str}"
        )

    developments_block = (
        "\n--------------------------------\n".join(dev_blocks)
        if dev_blocks
        else "No high-signal developments recorded in this window."
    )

    rp = digest.get("research_pick")
    if rp:
        rp_summary = rp.latest_summary
        rp_note = rp_summary.what_happened[:220] if rp_summary else (rp.description or "")[:220]
        research_pick_text = f"{rp.title} ({rp.primary_category}, {rp.latest_score:.1f}/100)\n{rp_note}"
    else:
        research_pick_text = "No new research pick in this window."

    watch_items = digest.get("watchlist") or []
    watchlist_block = (
        "\n".join(f"- [{w.primary_category}] {w.title} ({w.latest_score:.1f})" for w in watch_items)
        if watch_items
        else "- No additional watchlist items."
    )

    return DAILY_DIGEST_TEMPLATE.format(
        date=digest["date"],
        category_counts=category_counts_text,
        developments_block=developments_block,
        research_pick=research_pick_text,
        watchlist_block=watchlist_block,
        dashboard_link=digest["dashboard_link"],
    )
