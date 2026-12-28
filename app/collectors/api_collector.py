"""Structured JSON API source adapter (CISA KEV, NIST NVD CVE v2, generic JSON)."""

from __future__ import annotations

import logging
from datetime import timedelta

from app.collectors.base import (
    RawArticle,
    SourceAdapter,
    canonicalize_url,
    parse_timestamp_utc,
    strip_html,
)
from app.extensions import utcnow

logger = logging.getLogger("techpulse.collectors.api")


class APIAdapter(SourceAdapter):
    """Collects intelligence items from structured official JSON APIs."""

    def fetch(self, source) -> list[RawArticle]:
        api_format = (getattr(source, "api_format", None) or "").lower()
        params: dict[str, str] = {}

        if api_format == "nvd_v2":
            now = utcnow()
            start = now - timedelta(days=3)
            params = {
                "pubStartDate": start.strftime("%Y-%m-%dT%H:%M:%S.000"),
                "pubEndDate": now.strftime("%Y-%m-%dT%H:%M:%S.000"),
                "resultsPerPage": "40",
            }

        response = self.http_client.get(source.feed_url, params=params or None)
        response.raise_for_status()
        payload = response.json()
        return self.parse_payload(payload, source)

    def parse_payload(self, payload: dict | list, source) -> list[RawArticle]:
        api_format = (getattr(source, "api_format", None) or "generic_json").lower()
        if api_format == "cisa_kev":
            return self._parse_cisa_kev(payload, source)
        if api_format == "nvd_v2":
            return self._parse_nvd_v2(payload, source)
        return self._parse_generic_json(payload, source)

    def _parse_cisa_kev(self, payload: dict, source) -> list[RawArticle]:
        vulns = payload.get("vulnerabilities") or []
        sorted_vulns = sorted(
            vulns, key=lambda v: v.get("dateAdded", ""), reverse=True
        )[:40]
        articles: list[RawArticle] = []
        for item in sorted_vulns:
            cve_id = (item.get("cveID") or "").strip()
            vendor = (item.get("vendorProject") or "").strip()
            product = (item.get("product") or "").strip()
            vuln_name = (item.get("vulnerabilityName") or "").strip()
            if not cve_id:
                continue

            title = f"CISA KEV: {cve_id} — {vendor} {product} {vuln_name}".strip()
            url = f"https://nvd.nist.gov/vuln/detail/{cve_id}"
            description = (
                f"{item.get('shortDescription', '')} "
                f"Required action: {item.get('requiredAction', '')} "
                f"Due date: {item.get('dueDate', 'N/A')}."
            ).strip()
            published_at = parse_timestamp_utc(item.get("dateAdded"))
            articles.append(
                RawArticle(
                    title=title,
                    url=url,
                    canonical_url=canonicalize_url(url),
                    description=description,
                    content=description,
                    published_at=published_at,
                    source_id=getattr(source, "id", None),
                    metadata={
                        "adapter": "api",
                        "api_format": "cisa_kev",
                        "cve_id": cve_id,
                        "is_kev": True,
                        "actively_exploited": True,
                        "known_ransomware": item.get(
                            "knownRansomwareCampaignUse", "Unknown"
                        ),
                    },
                )
            )
        return articles

    def _parse_nvd_v2(self, payload: dict, source) -> list[RawArticle]:
        vulns = payload.get("vulnerabilities") or []
        articles: list[RawArticle] = []
        for wrapper in vulns:
            cve = wrapper.get("cve") if isinstance(wrapper, dict) else None
            if not isinstance(cve, dict):
                continue
            cve_id = (cve.get("id") or "").strip()
            if not cve_id:
                continue

            descriptions = cve.get("descriptions") or []
            en_desc = next(
                (d.get("value", "") for d in descriptions if d.get("lang") == "en"),
                descriptions[0].get("value", "") if descriptions else "",
            )

            cvss_score = None
            severity = None
            metrics = cve.get("metrics") or {}
            for key in ("cvssMetricV31", "cvssMetricV40", "cvssMetricV30", "cvssMetricV2"):
                metric_list = metrics.get(key) or []
                if metric_list:
                    cvss_data = metric_list[0].get("cvssData") or {}
                    cvss_score = cvss_data.get("baseScore")
                    severity = cvss_data.get("baseSeverity") or metric_list[0].get(
                        "baseSeverity"
                    )
                    break

            sev_label = f" (CVSS {cvss_score} {severity})" if cvss_score else ""
            title = f"{cve_id}{sev_label}: {en_desc[:110].strip()}"
            url = f"https://nvd.nist.gov/vuln/detail/{cve_id}"
            published_at = parse_timestamp_utc(cve.get("published"))
            articles.append(
                RawArticle(
                    title=title,
                    url=url,
                    canonical_url=canonicalize_url(url),
                    description=strip_html(en_desc)[:2000],
                    content=strip_html(en_desc)[:4000],
                    published_at=published_at,
                    source_id=getattr(source, "id", None),
                    metadata={
                        "adapter": "api",
                        "api_format": "nvd_v2",
                        "cve_id": cve_id,
                        "cvss_score": cvss_score,
                        "cvss_severity": severity,
                    },
                )
            )
        return articles

    def _parse_generic_json(self, payload: dict | list, source) -> list[RawArticle]:
        items = (
            payload
            if isinstance(payload, list)
            else payload.get("items") or payload.get("articles") or []
        )
        articles: list[RawArticle] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            title = strip_html(str(item.get("title", ""))).strip()
            url = str(item.get("url") or item.get("link") or "").strip()
            if not title or not url:
                continue
            desc = strip_html(str(item.get("description") or item.get("summary") or ""))
            content = strip_html(str(item.get("content") or desc))
            published_at = parse_timestamp_utc(
                item.get("published_at") or item.get("published") or item.get("date")
            )
            articles.append(
                RawArticle(
                    title=title,
                    url=url,
                    canonical_url=canonicalize_url(url),
                    description=desc[:2000],
                    content=content[:8000],
                    published_at=published_at,
                    source_id=getattr(source, "id", None),
                    metadata={"adapter": "api", "api_format": "generic_json"},
                )
            )
        return articles
