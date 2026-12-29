"""V6 CVE & Security Advisory Radar aggregator."""

from __future__ import annotations

import re
from collections import defaultdict

from app.models import Event

CVE_RE = re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.I)


def build_cve_radar(limit: int = 100) -> list[dict]:
    """Aggregate all CVEs mentioned across active events and their articles."""
    events = (
        Event.query.filter_by(status="active")
        .order_by(Event.latest_score.desc(), Event.last_seen_at.desc())
        .all()
    )

    cve_map: dict[str, dict] = {}
    event_links: dict[str, list[dict]] = defaultdict(list)

    for ev in events:
        found_cves: set[str] = set()
        found_cves.update(m.upper() for m in CVE_RE.findall(ev.title or ""))
        found_cves.update(m.upper() for m in CVE_RE.findall(ev.description or ""))

        is_kev = False
        actively_exploited = False
        max_cvss: float | None = None

        for art in ev.articles:
            found_cves.update(m.upper() for m in CVE_RE.findall(art.title or ""))
            found_cves.update(m.upper() for m in CVE_RE.findall(art.description or ""))
            meta = art.metadata_dict
            if meta.get("cve_id"):
                found_cves.add(str(meta["cve_id"]).upper())
            if meta.get("is_kev"):
                is_kev = True
            if meta.get("actively_exploited"):
                actively_exploited = True
            cvss = meta.get("cvss_score")
            if isinstance(cvss, (int, float)):
                max_cvss = max(max_cvss, float(cvss)) if max_cvss is not None else float(cvss)

        for cve_id in found_cves:
            entry = cve_map.setdefault(
                cve_id,
                {
                    "cve_id": cve_id,
                    "nvd_url": f"https://nvd.nist.gov/vuln/detail/{cve_id}",
                    "is_kev": False,
                    "actively_exploited": False,
                    "max_cvss": None,
                    "highest_score": 0.0,
                    "priority": "moderate",
                    "verification_status": "reported",
                    "source_count": 0,
                    "last_seen_at": ev.last_seen_at.isoformat() if ev.last_seen_at else None,
                },
            )
            entry["is_kev"] = entry["is_kev"] or is_kev
            entry["actively_exploited"] = entry["actively_exploited"] or actively_exploited
            if max_cvss is not None:
                entry["max_cvss"] = (
                    max(entry["max_cvss"], max_cvss)
                    if entry["max_cvss"] is not None
                    else max_cvss
                )
            if ev.latest_score >= entry["highest_score"]:
                entry["highest_score"] = round(ev.latest_score, 1)
                entry["priority"] = ev.priority
                entry["verification_status"] = ev.verification_status
            entry["source_count"] = max(entry["source_count"], ev.source_count)
            event_links[cve_id].append(
                {
                    "id": ev.id,
                    "title": ev.title,
                    "priority": ev.priority,
                    "score": round(ev.latest_score, 1),
                }
            )

    rows = []
    for cve_id, item in cve_map.items():
        item["events"] = event_links[cve_id]
        item["event_count"] = len(event_links[cve_id])
        rows.append(item)

    rows.sort(
        key=lambda r: (
            1 if r["is_kev"] else 0,
            1 if r["actively_exploited"] else 0,
            r["max_cvss"] or 0.0,
            r["highest_score"],
        ),
        reverse=True,
    )
    return rows[:limit]
