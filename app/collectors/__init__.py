"""Collectors package exports."""

from app.collectors.api_collector import APIAdapter
from app.collectors.base import PoliteHttpClient, RawArticle, SourceAdapter, canonicalize_url
from app.collectors.collector_manager import CollectorManager
from app.collectors.rss_collector import RSSAdapter

__all__ = [
    "APIAdapter",
    "CollectorManager",
    "PoliteHttpClient",
    "RSSAdapter",
    "RawArticle",
    "SourceAdapter",
    "canonicalize_url",
]
