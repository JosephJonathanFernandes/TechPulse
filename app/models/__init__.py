"""Re-export all SQLAlchemy ORM models."""

from app.models.article import Article
from app.models.event import Alert, Event, EventArticle, EventScore, EventTag, Tag
from app.models.knowledge import (
    AnomalySignal,
    Entity,
    EventEntity,
    EventRelation,
    ResearchPaper,
    UserFeedback,
)
from app.models.notification import AuditLog, BriefingSnapshot, DeliveryLog, Notification
from app.models.source import CollectionRun, Source
from app.models.summary import Summary
from app.models.user import SavedEvent, User, UserInterest, UserPreference
from app.models.watchlist import WatchMatch, WatchRule

__all__ = [
    "Alert",
    "AnomalySignal",
    "Article",
    "AuditLog",
    "BriefingSnapshot",
    "CollectionRun",
    "DeliveryLog",
    "Entity",
    "Event",
    "EventArticle",
    "EventEntity",
    "EventRelation",
    "EventScore",
    "EventTag",
    "Notification",
    "ResearchPaper",
    "SavedEvent",
    "Source",
    "Summary",
    "Tag",
    "User",
    "UserFeedback",
    "UserInterest",
    "UserPreference",
    "WatchMatch",
    "WatchRule",
]
