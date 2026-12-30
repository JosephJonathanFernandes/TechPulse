"""OPML 2.0 import and export for TechPulse RSS/Atom source registries."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from urllib.parse import urlparse

from app.extensions import db, utcnow
from app.models import Source

VALID_CATEGORIES = {
    "AI",
    "CYBERSECURITY",
    "QUANTUM",
    "COMPUTER_SCIENCE",
    "EMERGING_TECH",
    "INDUSTRY",
}


def export_sources_opml(sources: list[Source] | None = None) -> str:
    """Serialize configured sources into a standard OPML 2.0 XML document."""
    if sources is None:
        sources = Source.query.order_by(Source.category.asc(), Source.name.asc()).all()

    opml = ET.Element("opml", version="2.0")
    head = ET.SubElement(opml, "head")
    ET.SubElement(head, "title").text = "TechPulse Source Subscriptions"
    ET.SubElement(head, "dateCreated").text = utcnow().strftime("%a, %d %b %Y %H:%M:%S GMT")

    body = ET.SubElement(opml, "body")
    by_cat: dict[str, list[Source]] = {}
    for src in sources:
        by_cat.setdefault(src.category or "INDUSTRY", []).append(src)

    for cat in sorted(by_cat.keys()):
        cat_outline = ET.SubElement(body, "outline", text=cat, title=cat)
        for src in by_cat[cat]:
            ET.SubElement(
                cat_outline,
                "outline",
                type=src.adapter_type or "rss",
                text=src.name,
                title=src.name,
                xmlUrl=src.feed_url,
                htmlUrl=src.url or src.feed_url,
                category=src.category,
            )

    ET.indent(opml, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(opml, encoding="unicode")


def import_sources_opml(xml_text: str) -> dict[str, int]:
    """Parse an OPML XML string and idempotently register new RSS/Atom sources."""
    root = ET.fromstring((xml_text or "").strip())
    body = root.find("body")
    if body is None:
        raise ValueError("Invalid OPML: missing <body> element")

    created = 0
    skipped = 0

    def _walk(node: ET.Element, parent_cat: str | None = None) -> None:
        nonlocal created, skipped
        for outline in node.findall("outline"):
            xml_url = (outline.attrib.get("xmlUrl") or outline.attrib.get("xmlurl") or "").strip()
            text_attr = (outline.attrib.get("text") or outline.attrib.get("title") or "").strip()
            cat_attr = (outline.attrib.get("category") or parent_cat or "INDUSTRY").strip().upper()
            category = cat_attr if cat_attr in VALID_CATEGORIES else "INDUSTRY"

            if xml_url:
                name = text_attr or urlparse(xml_url).netloc or xml_url[:80]
                exists = Source.query.filter(
                    (Source.feed_url == xml_url) | (Source.name == name)
                ).first()
                if exists:
                    skipped += 1
                else:
                    html_url = (outline.attrib.get("htmlUrl") or outline.attrib.get("htmlurl") or xml_url).strip()
                    domain = urlparse(html_url).netloc.lower()
                    db.session.add(
                        Source(
                            name=name[:160],
                            url=html_url[:500],
                            feed_url=xml_url[:500],
                            adapter_type="rss",
                            domain=domain[:160],
                            category=category,
                            collection_frequency_minutes=60,
                            reliability_score=78.0,
                            enabled=True,
                        )
                    )
                    created += 1
            else:
                next_cat = text_attr.upper() if text_attr.upper() in VALID_CATEGORIES else parent_cat
                _walk(outline, next_cat)

    _walk(body)
    db.session.commit()
    return {"created": created, "skipped": skipped, "total_sources": Source.query.count()}
