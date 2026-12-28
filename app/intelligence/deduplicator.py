"""Article-level deduplication via canonical URL, title hash, and content hash."""

from __future__ import annotations

import hashlib
import re
import string

from app.models import Article

_PUNCT_TABLE = str.maketrans("", "", string.punctuation)


def normalize_title(title: str) -> str:
    """Lowercase, strip punctuation, and collapse whitespace for title hashing."""
    cleaned = (title or "").lower().translate(_PUNCT_TABLE)
    return re.sub(r"\s+", " ", cleaned).strip()


def compute_title_hash(title: str) -> str:
    """Return SHA-256 hex digest of normalized title."""
    norm = normalize_title(title)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def compute_content_hash(content: str | None) -> str | None:
    """Return SHA-256 digest of normalized body text when substantive (>= 80 chars)."""
    if not content:
        return None
    norm = re.sub(r"\s+", " ", content.lower()).strip()
    if len(norm) < 80:
        return None
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def is_duplicate_article(db_session, raw_article) -> bool:
    """Check canonical URL, normalized title hash, and substantive content hash."""
    from app.collectors.base import canonicalize_url

    canonical = canonicalize_url(raw_article.canonical_url or raw_article.url)
    if canonical:
        exists_url = (
            db_session.query(Article.id)
            .filter(Article.canonical_url == canonical)
            .first()
        )
        if exists_url:
            return True

    title_hash = compute_title_hash(raw_article.title)
    if title_hash:
        exists_title = (
            db_session.query(Article.id)
            .filter(Article.normalized_title_hash == title_hash)
            .first()
        )
        if exists_title:
            return True

    content_hash = compute_content_hash(raw_article.content or raw_article.description)
    if content_hash:
        exists_content = (
            db_session.query(Article.id)
            .filter(Article.content_hash == content_hash)
            .first()
        )
        if exists_content:
            return True

    return False
