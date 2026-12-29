"""Collector manager orchestrating per-source fetches with fault isolation and audit logs."""

from __future__ import annotations

import json
import logging

from app.collectors.api_collector import APIAdapter
from app.collectors.base import PoliteHttpClient, RawArticle, SourceAdapter
from app.collectors.rss_collector import RSSAdapter
from app.extensions import db, utcnow
from app.intelligence.deduplicator import (
    compute_content_hash,
    compute_title_hash,
    is_duplicate_article,
)
from app.intelligence.filters import evaluate_article_filters
from app.models import Article, AuditLog, CollectionRun, Source

logger = logging.getLogger("techpulse.collectors.manager")


class CollectorManager:
    """Runs enabled source adapters independently, deduplicates, and records CollectionRuns."""

    def __init__(
        self,
        http_client: PoliteHttpClient | None = None,
        adapters: dict[str, SourceAdapter] | None = None,
        max_article_age_days: int = 14,
        max_consecutive_failures: int = 5,
    ) -> None:
        self.http_client = http_client or PoliteHttpClient()
        self.adapters: dict[str, SourceAdapter] = adapters or {
            "rss": RSSAdapter(http_client=self.http_client),
            "api": APIAdapter(http_client=self.http_client),
        }
        self.max_article_age_days = max_article_age_days
        self.max_consecutive_failures = max_consecutive_failures

    def get_adapter(self, adapter_type: str) -> SourceAdapter:
        adapter = self.adapters.get((adapter_type or "rss").lower())
        if not adapter:
            raise ValueError(f"Unsupported adapter type: {adapter_type}")
        return adapter

    def collect_source(self, source: Source) -> tuple[list[Article], CollectionRun]:
        """Fetch one source safely; failures are captured in CollectionRun and Source.last_error."""
        run = CollectionRun(source_id=source.id, started_at=utcnow(), status="running")
        db.session.add(run)
        db.session.flush()

        new_articles: list[Article] = []
        try:
            adapter = self.get_adapter(source.adapter_type)
            raw_items = adapter.fetch(source)
            run.articles_found = len(raw_items)

            for raw in raw_items:
                saved = self.ingest_raw_article(raw, source)
                if saved is not None:
                    new_articles.append(saved)

            run.articles_new = len(new_articles)
            run.status = "success"
            run.finished_at = utcnow()
            source.last_fetched_at = run.finished_at
            source.last_error = None
            source.consecutive_failures = 0
            db.session.commit()
            logger.info(
                "Collected source=%s found=%d new=%d",
                source.name,
                run.articles_found,
                run.articles_new,
            )
        except Exception as exc:
            db.session.rollback()
            failed_run = CollectionRun(
                source_id=source.id,
                started_at=run.started_at,
                finished_at=utcnow(),
                status="failed",
                articles_found=0,
                articles_new=0,
                error=str(exc)[:1000],
            )
            db.session.add(failed_run)
            src_obj = db.session.get(Source, source.id)
            if src_obj:
                src_obj.last_error = str(exc)[:1000]
                src_obj.consecutive_failures = int(src_obj.consecutive_failures or 0) + 1
                if (
                    self.max_consecutive_failures > 0
                    and src_obj.consecutive_failures >= self.max_consecutive_failures
                    and src_obj.enabled
                ):
                    src_obj.enabled = False
                    db.session.add(
                        AuditLog(
                            action="source_auto_quarantined",
                            entity_type="source",
                            entity_id=src_obj.id,
                            details=(
                                f"Auto-disabled '{src_obj.name}' after "
                                f"{src_obj.consecutive_failures} consecutive failures: {str(exc)[:200]}"
                            ),
                        )
                    )
            db.session.commit()
            logger.warning(
                "Source collection failed source=%s error=%s", source.name, exc
            )
            return [], failed_run

        return new_articles, run

    def ingest_raw_article(self, raw: RawArticle, source: Source) -> Article | None:
        """Apply Layer 1 filters and deduplication, persisting new articles without overwriting."""
        filter_result = evaluate_article_filters(
            raw, max_age_days=self.max_article_age_days
        )
        if filter_result.reject_completely:
            return None

        if is_duplicate_article(db.session, raw):
            return None

        title_hash = compute_title_hash(raw.title)
        content_hash = compute_content_hash(raw.content or raw.description)

        metadata = dict(raw.metadata or {})
        if filter_result.high_priority_signals:
            metadata["high_priority_signals"] = filter_result.high_priority_signals

        article = Article(
            source_id=source.id,
            title=raw.title[:500],
            url=raw.url[:1000],
            canonical_url=raw.canonical_url[:1000],
            normalized_title_hash=title_hash,
            description=raw.description,
            content=raw.content,
            published_at=raw.published_at or utcnow(),
            fetched_at=utcnow(),
            content_hash=content_hash,
            metadata_json=json.dumps(metadata),
            is_filtered=filter_result.is_filtered,
            filter_reason=filter_result.reason,
        )
        db.session.add(article)
        db.session.flush()
        return article

    def collect_all(
        self,
        source_ids: list[int] | None = None,
        category: str | None = None,
    ) -> dict:
        """Collect all matching enabled sources with full error isolation."""
        query = Source.query.filter_by(enabled=True)
        if source_ids:
            query = query.filter(Source.id.in_(source_ids))
        if category:
            query = query.filter_by(category=category.upper())

        sources = query.order_by(Source.id.asc()).all()
        all_new: list[Article] = []
        succeeded = 0
        failed = 0

        for source in sources:
            new_articles, run = self.collect_source(source)
            all_new.extend(new_articles)
            if run.status == "success":
                succeeded += 1
            else:
                failed += 1

        return {
            "sources_attempted": len(sources),
            "sources_succeeded": succeeded,
            "sources_failed": failed,
            "new_articles": all_new,
            "new_article_count": len(all_new),
        }
