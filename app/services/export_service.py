"""Export and reporting services for CSV, JSON, and Markdown intelligence briefings."""

from __future__ import annotations

import csv
import io

from app.extensions import utcnow
from app.intelligence.trend_detector import build_weekly_report
from app.services.digest_service import build_daily_digest

CSV_COLUMNS = [
    "id",
    "title",
    "primary_category",
    "priority",
    "latest_score",
    "verification_status",
    "source_count",
    "article_count",
    "first_seen_at",
    "last_seen_at",
    "tags",
    "sources",
]


def export_events_csv(events: list) -> str:
    """Serialize events into a UTF-8 CSV string."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for ev in events:
        sources = sorted({a.source.name for a in ev.articles if a.source})
        writer.writerow(
            {
                "id": ev.id,
                "title": ev.title,
                "primary_category": ev.primary_category,
                "priority": ev.priority,
                "latest_score": round(ev.latest_score, 1),
                "verification_status": ev.verification_status,
                "source_count": ev.source_count,
                "article_count": ev.article_count,
                "first_seen_at": ev.first_seen_at.isoformat() if ev.first_seen_at else "",
                "last_seen_at": ev.last_seen_at.isoformat() if ev.last_seen_at else "",
                "tags": ";".join(ev.secondary_tags),
                "sources": ";".join(sources),
            }
        )
    return buf.getvalue()


def export_events_json(events: list) -> dict:
    """Serialize events into a structured JSON archive payload."""
    return {
        "exported_at": utcnow().isoformat(),
        "count": len(events),
        "events": [ev.to_dict(include_details=False) for ev in events],
    }


def export_daily_digest_markdown(
    tz_name: str = "Asia/Kolkata",
    dashboard_base_url: str = "http://127.0.0.1:5000",
) -> str:
    """Render a clean GitHub-flavored Markdown daily intelligence briefing."""
    digest = build_daily_digest(
        tz_name=tz_name,
        dashboard_base_url=dashboard_base_url,
    )
    lines = [
        f"# TechPulse — Daily Intelligence Briefing ({digest['date']})",
        "",
        f"*Timezone: `{digest['timezone']}` · Dashboard: {digest['dashboard_link']}*",
        "",
    ]
    if digest["category_counts"]:
        summary_pills = " · ".join(
            f"**{cat}**: {cnt}" for cat, cnt in sorted(digest["category_counts"].items())
        )
        lines.extend([summary_pills, ""])

    lines.append("## Today's Top Developments")
    lines.append("")
    if not digest["top_developments"]:
        lines.append("_No high-signal developments recorded in this window._")
        lines.append("")
    else:
        for idx, ev in enumerate(digest["top_developments"], start=1):
            summary = ev.latest_summary
            link = f"{dashboard_base_url.rstrip('/')}/events/{ev.id}"
            lines.append(
                f"### {idx}. [{ev.title}]({link})"
            )
            lines.append(
                f"- **Category:** `{ev.primary_category}` | **Priority:** `{ev.priority.upper()}` | "
                f"**Score:** `{ev.latest_score:.1f}/100` | **Verification:** `{ev.verification_status}`"
            )
            if summary:
                lines.append(f"- **What happened:** {summary.what_happened}")
                lines.append(f"- **Technically new:** {summary.what_is_new}")
                lines.append(f"- **Why it matters:** {summary.significance}")
                if summary.limitations:
                    lines.append(f"- **Limitations:** {summary.limitations}")
            else:
                lines.append(f"- **Summary:** {ev.description or ev.title}")
            src_links = [
                f"[{a.source.name if a.source else 'Source'}]({a.url})"
                for a in ev.articles[:5]
            ]
            if src_links:
                lines.append(f"- **Sources:** {' | '.join(src_links)}")
            lines.append("")

    lines.append("## Today's Research Pick")
    lines.append("")
    rp = digest.get("research_pick")
    if rp:
        rp_link = f"{dashboard_base_url.rstrip('/')}/events/{rp.id}"
        lines.append(f"- **[{rp.title}]({rp_link})** (`{rp.primary_category}`, `{rp.latest_score:.1f}/100`)")
        rp_desc = rp.latest_summary.what_happened if rp.latest_summary else (rp.description or "")
        if rp_desc:
            lines.append(f"  {rp_desc[:300]}")
    else:
        lines.append("_No research pick available in this window._")
    lines.append("")

    lines.append("## Watchlist")
    lines.append("")
    watch = digest.get("watchlist") or []
    if watch:
        for w in watch:
            w_link = f"{dashboard_base_url.rstrip('/')}/events/{w.id}"
            lines.append(f"- **[{w.primary_category}]** [{w.title}]({w_link}) (`{w.latest_score:.1f}`)")
    else:
        lines.append("_No additional watchlist items._")
    lines.append("")
    return "\n".join(lines)


def export_weekly_report_markdown() -> str:
    """Render a Markdown weekly technology intelligence report."""
    report = build_weekly_report()
    lines = [
        f"# TechPulse — Weekly Intelligence Report ({report['window_start']} to {report['window_end']})",
        "",
        f"- **Active Events:** {report['total_events']}",
        f"- **Articles Collected:** {report['total_articles']}",
        "",
        "## Events by Category",
        "",
        "| Category | Events |",
        "|---|---|",
    ]
    for cat, cnt in sorted(report["by_category"].items()):
        lines.append(f"| `{cat}` | {cnt} |")
    if not report["by_category"]:
        lines.append("| _None_ | 0 |")

    lines.extend(["", "## Trending Topics", "", "| Topic | Recent | Baseline | Change | Score |", "|---|---|---|---|---|"])
    for t in report["trending_topics"]:
        lines.append(
            f"| `{t['topic']}` | {t['recent_count']} | {t['baseline_count']} | "
            f"{t['pct_change']:+.1f}% | {t['trend_score']} |"
        )
    if not report["trending_topics"]:
        lines.append("| _None_ | 0 | 0 | 0% | 0 |")

    lines.extend(["", "## Top Events of the Week", ""])
    for idx, ev in enumerate(report["top_events"], start=1):
        lines.append(
            f"{idx}. **{ev['title']}** — `{ev['primary_category']}` | `{ev['priority'].upper()}` | "
            f"`{ev['latest_score']}/100` ({ev['source_count']} src)"
        )
    lines.append("")
    return "\n".join(lines)
