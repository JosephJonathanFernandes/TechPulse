"""Application configuration classes for TechPulse."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Base configuration shared across environments."""

    BASE_DIR = BASE_DIR
    INSTANCE_DIR = BASE_DIR / "instance"
    LOG_DIR = INSTANCE_DIR / "logs"

    APP_ENV = os.getenv("APP_ENV", "development")
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-local-techpulse-secret-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{(INSTANCE_DIR / 'techpulse.db').as_posix()}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    TIMEZONE = os.getenv("TIMEZONE", "Asia/Kolkata")
    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = int(os.getenv("PORT", "5000"))

    # Ingestion & Intelligence
    COLLECTION_INTERVAL_MINUTES = int(os.getenv("COLLECTION_INTERVAL_MINUTES", "30"))
    SECURITY_COLLECTION_INTERVAL_MINUTES = int(
        os.getenv("SECURITY_COLLECTION_INTERVAL_MINUTES", "15")
    )
    RESEARCH_COLLECTION_INTERVAL_MINUTES = int(
        os.getenv("RESEARCH_COLLECTION_INTERVAL_MINUTES", "120")
    )
    REQUEST_TIMEOUT_SECONDS = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "15"))
    USER_AGENT = os.getenv(
        "USER_AGENT",
        "TechPulse/1.0 (Personal Technology Intelligence System; respectful feed reader)",
    )
    RESPECT_ROBOTS_TXT = _as_bool(os.getenv("RESPECT_ROBOTS_TXT"), True)
    MAX_ARTICLE_AGE_DAYS = int(os.getenv("MAX_ARTICLE_AGE_DAYS", "14"))
    EVENT_CLUSTER_WINDOW_HOURS = int(os.getenv("EVENT_CLUSTER_WINDOW_HOURS", "72"))
    EVENT_CLUSTER_THRESHOLD = float(os.getenv("EVENT_CLUSTER_THRESHOLD", "0.40"))

    # Digest & Alerting
    DIGEST_HOUR = int(os.getenv("DIGEST_HOUR", "20"))
    DIGEST_MINUTE = int(os.getenv("DIGEST_MINUTE", "0"))
    MIN_ALERT_SCORE = float(os.getenv("MIN_ALERT_SCORE", "85"))
    MIN_ALERT_CREDIBILITY = float(os.getenv("MIN_ALERT_CREDIBILITY", "75"))
    ALERT_COOLDOWN_MINUTES = int(os.getenv("ALERT_COOLDOWN_MINUTES", "30"))
    MAX_DAILY_ALERTS = int(os.getenv("MAX_DAILY_ALERTS", "5"))

    # Optional LLM technical explanation adapter
    AI_ENABLED = _as_bool(os.getenv("AI_ENABLED"), False)
    AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini").strip().lower()
    AI_API_KEY = os.getenv("AI_API_KEY", "").strip()
    AI_MODEL = os.getenv("AI_MODEL", "gemini-2.5-flash").strip()
    AI_BASE_URL = os.getenv("AI_BASE_URL", "").strip()

    # V2 Connected Intelligence options (CPU-only defaults)
    SEMANTIC_BACKEND = os.getenv("SEMANTIC_BACKEND", "tfidf").strip().lower()  # tfidf | lsa
    CITATION_ENRICHMENT_ENABLED = _as_bool(
        os.getenv("CITATION_ENRICHMENT_ENABLED"), False
    )
    CITATION_PROVIDER = os.getenv("CITATION_PROVIDER", "openalex").strip().lower()
    V2_AUTO_RELATE_ON_INGEST = _as_bool(os.getenv("V2_AUTO_RELATE_ON_INGEST"), False)

    # WhatsApp Business Cloud API
    WHATSAPP_ENABLED = _as_bool(os.getenv("WHATSAPP_ENABLED"), False)
    WHATSAPP_TEST_MODE = _as_bool(os.getenv("WHATSAPP_TEST_MODE"), True)
    WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    WHATSAPP_BUSINESS_ACCOUNT_ID = os.getenv("WHATSAPP_BUSINESS_ACCOUNT_ID", "").strip()
    WHATSAPP_API_VERSION = os.getenv("WHATSAPP_API_VERSION", "v21.0").strip()
    WHATSAPP_RECIPIENT = os.getenv("WHATSAPP_RECIPIENT", "").strip()
    WHATSAPP_WEBHOOK_VERIFY_TOKEN = os.getenv(
        "WHATSAPP_WEBHOOK_VERIFY_TOKEN", ""
    ).strip()
    META_APP_SECRET = os.getenv("META_APP_SECRET", "").strip()
    DASHBOARD_BASE_URL = os.getenv("DASHBOARD_BASE_URL", "http://127.0.0.1:5000")

    # Security defaults
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    MAX_CONTENT_LENGTH = 4 * 1024 * 1024


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    AI_ENABLED = False
    WHATSAPP_ENABLED = False
    WHATSAPP_TEST_MODE = True
    RESPECT_ROBOTS_TXT = False
    WTF_CSRF_ENABLED = False


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(config_name: str | None = None) -> type[Config]:
    name = (config_name or os.getenv("APP_ENV") or "development").strip().lower()
    return CONFIG_MAP.get(name, DevelopmentConfig)
