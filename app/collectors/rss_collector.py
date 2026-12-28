"""RSS/Atom feed source adapter using feedparser and BeautifulSoup."""

from __future__ import annotations

import logging

import feedparser

from app.collectors.base import (
    RawArticle,
    SourceAdapter,
    canonicalize_url,
    parse_timestamp_utc,
    strip_html,
)

logger = logging.getLogger("techpulse.collectors.rss")


class RSSAdapter(SourceAdapter):
    """Collects articles from RSS and Atom feeds."""

    def fetch(self, source) -> list[RawArticle]:
        headers: dict[str, str] = {}
        if getattr(source, "etag", None):
            headers["If-None-Match"] = source.etag
        if getattr(source, "last_modified", None):
            headers["If-Modified-Since"] = source.last_modified

        response = self.http_client.get(source.feed_url, headers=headers)
        if response.status_code == 304:
            logger.info("Feed not modified (304) for source=%s", source.name)
            return []
        response.raise_for_status()

        if hasattr(source, "etag") and response.headers.get("ETag"):
            source.etag = response.headers.get("ETag")
        if hasattr(source, "last_modified") and response.headers.get("Last-Modified"):
            source.last_modified = response.headers.get("Last-Modified")

        return self.parse_feed_content(response.content, source)

    def parse_feed_content(self, raw_bytes: bytes | str, source) -> list[RawArticle]:
        """Parse raw RSS/Atom bytes or XML string into normalized RawArticle objects."""
        parsed = feedparser.parse(raw_bytes)
        if parsed.bozo and not parsed.entries:
            raise ValueError(
                f"Malformed feed for {source.name}: {parsed.bozo_exception}"
            )

        articles: list[RawArticle] = []
        for entry in parsed.entries:
            title = strip_html(entry.get("title", "")).strip()
            link = (entry.get("link") or "").strip()
            if not title or not link:
                continue

            canonical = canonicalize_url(link)
            summary_raw = entry.get("summary") or entry.get("description") or ""
            description = strip_html(summary_raw)

            content_blocks = entry.get("content") or []
            content_parts = [
                strip_html(c.get("value", ""))
                for c in content_blocks
                if isinstance(c, dict)
            ]
            content = "\n".join(p for p in content_parts if p) or description

            published_at = (
                parse_timestamp_utc(entry.get("published_parsed"))
                or parse_timestamp_utc(entry.get("updated_parsed"))
                or parse_timestamp_utc(entry.get("published"))
                or parse_timestamp_utc(entry.get("updated"))
            )

            tags = [
                t.get("term", "")
                for t in (entry.get("tags") or [])
                if isinstance(t, dict) and t.get("term")
            ]
            metadata = {
                "feed_tags": tags[:10],
                "author": entry.get("author", ""),
                "adapter": "rss",
            }
            if "arxiv.org" in (source.domain or "").lower():
                metadata["is_research_paper"] = True

            articles.append(
                RawArticle(
                    title=title,
                    url=link,
                    canonical_url=canonical,
                    description=description[:2000],
                    content=content[:8000],
                    published_at=published_at,
                    source_id=getattr(source, "id", None),
                    metadata=metadata,
                )
            )
        return articles
