"""Intelligence engine exports."""

from app.intelligence.classifier import ClassificationResult, MLClassifier, classify_text
from app.intelligence.deduplicator import (
    compute_content_hash,
    compute_title_hash,
    is_duplicate_article,
    normalize_title,
)
from app.intelligence.event_clusterer import (
    EmbeddingSimilarityBackend,
    EventClusterer,
    SimilarityBackend,
    TfidfSimilarityBackend,
)
from app.intelligence.filters import evaluate_article_filters
from app.intelligence.importance import calculate_importance, score_event_data, score_to_priority

__all__ = [
    "ClassificationResult",
    "EmbeddingSimilarityBackend",
    "EventClusterer",
    "MLClassifier",
    "SimilarityBackend",
    "TfidfSimilarityBackend",
    "calculate_importance",
    "classify_text",
    "compute_content_hash",
    "compute_title_hash",
    "evaluate_article_filters",
    "is_duplicate_article",
    "normalize_title",
    "score_event_data",
    "score_to_priority",
]
