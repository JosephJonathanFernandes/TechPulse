"""Idempotent database seeder for initial sources, taxonomy tags, and local user."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import Source, Tag, User, UserInterest, UserPreference

PRIMARY_CATEGORIES = [
    "AI",
    "CYBERSECURITY",
    "QUANTUM",
    "COMPUTER_SCIENCE",
    "EMERGING_TECH",
    "INDUSTRY",
]

SECONDARY_TAGS = [
    ("LLM", "AI"),
    ("AGENTS", "AI"),
    ("MACHINE_LEARNING", "AI"),
    ("DEEP_LEARNING", "AI"),
    ("OPEN_SOURCE", "COMPUTER_SCIENCE"),
    ("CVE", "CYBERSECURITY"),
    ("ZERO_DAY", "CYBERSECURITY"),
    ("NETWORK_SECURITY", "CYBERSECURITY"),
    ("CRYPTOGRAPHY", "CYBERSECURITY"),
    ("QUANTUM_ERROR_CORRECTION", "QUANTUM"),
    ("QUANTUM_HARDWARE", "QUANTUM"),
    ("DISTRIBUTED_SYSTEMS", "COMPUTER_SCIENCE"),
    ("COMPILER", "COMPUTER_SCIENCE"),
    ("SEMICONDUCTOR", "EMERGING_TECH"),
    ("ROBOTICS", "EMERGING_TECH"),
    ("INFRASTRUCTURE", "INDUSTRY"),
    ("RESEARCH_PAPER", "COMPUTER_SCIENCE"),
]

INITIAL_SOURCES = [
    # AI (4)
    {
        "name": "OpenAI News",
        "url": "https://openai.com/news",
        "feed_url": "https://openai.com/news/rss.xml",
        "adapter_type": "rss",
        "domain": "openai.com",
        "category": "AI",
        "collection_frequency_minutes": 30,
        "reliability_score": 92.0,
    },
    {
        "name": "Google DeepMind Blog",
        "url": "https://deepmind.google/discover/blog/",
        "feed_url": "https://deepmind.google/blog/rss.xml",
        "adapter_type": "rss",
        "domain": "deepmind.google",
        "category": "AI",
        "collection_frequency_minutes": 30,
        "reliability_score": 94.0,
    },
    {
        "name": "Hugging Face Blog",
        "url": "https://huggingface.co/blog",
        "feed_url": "https://huggingface.co/blog/feed.xml",
        "adapter_type": "rss",
        "domain": "huggingface.co",
        "category": "AI",
        "collection_frequency_minutes": 30,
        "reliability_score": 88.0,
    },
    {
        "name": "MIT News AI",
        "url": "https://news.mit.edu/topic/artificial-intelligence2",
        "feed_url": "https://news.mit.edu/topic/mitartificial-intelligence2-rss.xml",
        "adapter_type": "rss",
        "domain": "news.mit.edu",
        "category": "AI",
        "collection_frequency_minutes": 60,
        "reliability_score": 90.0,
    },
    # AI Research (3)
    {
        "name": "arXiv cs.AI",
        "url": "https://arxiv.org/list/cs.AI/recent",
        "feed_url": "https://rss.arxiv.org/rss/cs.AI",
        "adapter_type": "rss",
        "domain": "arxiv.org",
        "category": "AI",
        "collection_frequency_minutes": 120,
        "reliability_score": 85.0,
    },
    {
        "name": "arXiv cs.CL",
        "url": "https://arxiv.org/list/cs.CL/recent",
        "feed_url": "https://rss.arxiv.org/rss/cs.CL",
        "adapter_type": "rss",
        "domain": "arxiv.org",
        "category": "AI",
        "collection_frequency_minutes": 120,
        "reliability_score": 85.0,
    },
    {
        "name": "arXiv cs.LG",
        "url": "https://arxiv.org/list/cs.LG/recent",
        "feed_url": "https://rss.arxiv.org/rss/cs.LG",
        "adapter_type": "rss",
        "domain": "arxiv.org",
        "category": "AI",
        "collection_frequency_minutes": 120,
        "reliability_score": 85.0,
    },
    # Cybersecurity (5)
    {
        "name": "CISA Cybersecurity Advisories",
        "url": "https://www.cisa.gov/news-events/cybersecurity-advisories",
        "feed_url": "https://www.cisa.gov/cybersecurity-advisories/all.xml",
        "adapter_type": "rss",
        "domain": "cisa.gov",
        "category": "CYBERSECURITY",
        "collection_frequency_minutes": 15,
        "reliability_score": 98.0,
    },
    {
        "name": "CISA Known Exploited Vulnerabilities (KEV)",
        "url": "https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
        "feed_url": "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
        "adapter_type": "api",
        "api_format": "cisa_kev",
        "domain": "cisa.gov",
        "category": "CYBERSECURITY",
        "collection_frequency_minutes": 15,
        "reliability_score": 99.0,
    },
    {
        "name": "NIST NVD CVE Feed",
        "url": "https://nvd.nist.gov/",
        "feed_url": "https://services.nvd.nist.gov/rest/json/cves/2.0",
        "adapter_type": "api",
        "api_format": "nvd_v2",
        "domain": "nvd.nist.gov",
        "category": "CYBERSECURITY",
        "collection_frequency_minutes": 15,
        "reliability_score": 97.0,
    },
    {
        "name": "Krebs on Security",
        "url": "https://krebsonsecurity.com/",
        "feed_url": "https://krebsonsecurity.com/feed/",
        "adapter_type": "rss",
        "domain": "krebsonsecurity.com",
        "category": "CYBERSECURITY",
        "collection_frequency_minutes": 30,
        "reliability_score": 86.0,
    },
    {
        "name": "Schneier on Security",
        "url": "https://www.schneier.com/",
        "feed_url": "https://www.schneier.com/feed/atom/",
        "adapter_type": "rss",
        "domain": "schneier.com",
        "category": "CYBERSECURITY",
        "collection_frequency_minutes": 60,
        "reliability_score": 88.0,
    },
    # Quantum (4)
    {
        "name": "IBM Quantum Blog",
        "url": "https://www.ibm.com/quantum/blog",
        "feed_url": "https://www.ibm.com/quantum/blog/rss.xml",
        "adapter_type": "rss",
        "domain": "ibm.com",
        "category": "QUANTUM",
        "collection_frequency_minutes": 60,
        "reliability_score": 91.0,
    },
    {
        "name": "Google Research & Quantum AI Blog",
        "url": "https://research.google/blog/",
        "feed_url": "https://research.google/blog/rss/",
        "adapter_type": "rss",
        "domain": "research.google",
        "category": "QUANTUM",
        "collection_frequency_minutes": 60,
        "reliability_score": 93.0,
    },
    {
        "name": "arXiv quant-ph",
        "url": "https://arxiv.org/list/quant-ph/recent",
        "feed_url": "https://rss.arxiv.org/rss/quant-ph",
        "adapter_type": "rss",
        "domain": "arxiv.org",
        "category": "QUANTUM",
        "collection_frequency_minutes": 120,
        "reliability_score": 85.0,
    },
    {
        "name": "NIST Information Technology & Quantum News",
        "url": "https://www.nist.gov/news-events/news",
        "feed_url": "https://www.nist.gov/news-events/news/rss.xml",
        "adapter_type": "rss",
        "domain": "nist.gov",
        "category": "QUANTUM",
        "collection_frequency_minutes": 60,
        "reliability_score": 96.0,
    },
    # Computer Science (3)
    {
        "name": "Communications of the ACM",
        "url": "https://cacm.acm.org/",
        "feed_url": "https://cacm.acm.org/feed/",
        "adapter_type": "rss",
        "domain": "cacm.acm.org",
        "category": "COMPUTER_SCIENCE",
        "collection_frequency_minutes": 120,
        "reliability_score": 92.0,
    },
    {
        "name": "IEEE Spectrum Computing",
        "url": "https://spectrum.ieee.org/topic/computing/",
        "feed_url": "https://spectrum.ieee.org/feeds/topic/computing.rss",
        "adapter_type": "rss",
        "domain": "spectrum.ieee.org",
        "category": "COMPUTER_SCIENCE",
        "collection_frequency_minutes": 60,
        "reliability_score": 89.0,
    },
    {
        "name": "Cloudflare Engineering Blog",
        "url": "https://blog.cloudflare.com/",
        "feed_url": "https://blog.cloudflare.com/rss/",
        "adapter_type": "rss",
        "domain": "blog.cloudflare.com",
        "category": "COMPUTER_SCIENCE",
        "collection_frequency_minutes": 30,
        "reliability_score": 88.0,
    },
    # Emerging Tech & Industry (3)
    {
        "name": "NVIDIA Technical Blog",
        "url": "https://developer.nvidia.com/blog/",
        "feed_url": "https://developer.nvidia.com/blog/feed/",
        "adapter_type": "rss",
        "domain": "developer.nvidia.com",
        "category": "EMERGING_TECH",
        "collection_frequency_minutes": 60,
        "reliability_score": 87.0,
    },
    {
        "name": "Microsoft Research Blog",
        "url": "https://www.microsoft.com/en-us/research/blog/",
        "feed_url": "https://www.microsoft.com/en-us/research/feed/",
        "adapter_type": "rss",
        "domain": "microsoft.com",
        "category": "INDUSTRY",
        "collection_frequency_minutes": 60,
        "reliability_score": 91.0,
    },
    {
        "name": "MIT Technology Review",
        "url": "https://www.technologyreview.com/",
        "feed_url": "https://www.technologyreview.com/feed/",
        "adapter_type": "rss",
        "domain": "technologyreview.com",
        "category": "EMERGING_TECH",
        "collection_frequency_minutes": 60,
        "reliability_score": 86.0,
    },
]

DEFAULT_INTEREST_WEIGHTS = {
    "AI": 90.0,
    "CYBERSECURITY": 90.0,
    "QUANTUM": 80.0,
    "COMPUTER_SCIENCE": 80.0,
    "EMERGING_TECH": 70.0,
    "INDUSTRY": 60.0,
    "LLM": 90.0,
    "AGENTS": 85.0,
    "CVE": 95.0,
    "ZERO_DAY": 95.0,
    "QUANTUM_ERROR_CORRECTION": 85.0,
    "DISTRIBUTED_SYSTEMS": 75.0,
}


def seed_all() -> dict[str, int]:
    """Idempotently seed tags, sources, default user, preferences, and interests."""
    created_tags = 0
    category_tags: dict[str, Tag] = {}

    for cat in PRIMARY_CATEGORIES:
        tag = Tag.query.filter_by(name=cat).first()
        if not tag:
            tag = Tag(name=cat, tag_type="category")
            db.session.add(tag)
            created_tags += 1
        category_tags[cat] = tag
    db.session.flush()

    for tag_name, parent_cat in SECONDARY_TAGS:
        tag = Tag.query.filter_by(name=tag_name).first()
        if not tag:
            parent = category_tags.get(parent_cat)
            tag = Tag(
                name=tag_name,
                tag_type="secondary",
                parent_id=parent.id if parent else None,
            )
            db.session.add(tag)
            created_tags += 1
    db.session.flush()

    created_sources = 0
    for src_data in INITIAL_SOURCES:
        existing = Source.query.filter_by(name=src_data["name"]).first()
        if not existing:
            db.session.add(Source(**src_data))
            created_sources += 1

    user = User.query.filter_by(username="owner").first()
    created_user = 0
    if not user:
        user = User(
            username="owner",
            password_hash=generate_password_hash("local-personal-mode"),
            active=True,
        )
        db.session.add(user)
        db.session.flush()
        created_user = 1

    if not user.preferences:
        db.session.add(
            UserPreference(
                user_id=user.id,
                timezone="Asia/Kolkata",
                digest_time="20:00",
                digest_enabled=True,
                alerts_enabled=True,
                whatsapp_opt_in=False,
                whatsapp_recipient="",
                min_alert_score=85.0,
                cooldown_minutes=30,
                max_daily_alerts=5,
            )
        )

    for tag_name, weight in DEFAULT_INTEREST_WEIGHTS.items():
        tag = Tag.query.filter_by(name=tag_name).first()
        if tag:
            existing_interest = UserInterest.query.filter_by(
                user_id=user.id, tag_id=tag.id
            ).first()
            if not existing_interest:
                db.session.add(
                    UserInterest(user_id=user.id, tag_id=tag.id, weight=weight)
                )

    import json
    from app.models import WatchRule

    default_watchlists = [
        {
            "name": "Perimeter Zero-Days & KEV",
            "keywords": ["CVE-", "CISA KEV", "zero-day", "actively exploited", "RCE"],
            "match_mode": "any",
            "domains": ["CYBERSECURITY"],
            "min_score": 70.0,
            "notify_on_match": False,
        },
        {
            "name": "Quantum Error Correction & PQC",
            "keywords": ["error correction", "logical qubit", "surface code", "ML-KEM", "ML-DSA", "post-quantum"],
            "match_mode": "any",
            "domains": ["QUANTUM", "CYBERSECURITY"],
            "min_score": 60.0,
            "notify_on_match": False,
        },
        {
            "name": "Frontier Reasoning & Agents",
            "keywords": ["mixture-of-experts", "reasoning", "ai agent", "capability token", "kv-cache"],
            "match_mode": "any",
            "domains": ["AI", "COMPUTER_SCIENCE"],
            "min_score": 60.0,
            "notify_on_match": False,
        },
    ]
    created_watchlists = 0
    for wl in default_watchlists:
        if not WatchRule.query.filter_by(name=wl["name"]).first():
            db.session.add(
                WatchRule(
                    name=wl["name"],
                    keywords_json=json.dumps(wl["keywords"]),
                    match_mode=wl["match_mode"],
                    domains_json=json.dumps(wl["domains"]),
                    min_score=wl["min_score"],
                    notify_on_match=wl["notify_on_match"],
                    enabled=True,
                )
            )
            created_watchlists += 1

    db.session.commit()
    return {
        "created_tags": created_tags,
        "created_sources": created_sources,
        "created_user": created_user,
        "created_watchlists": created_watchlists,
        "total_sources": Source.query.count(),
        "total_tags": Tag.query.count(),
    }


if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        db.create_all()
        stats = seed_all()
        print(
            f"Seed complete: +{stats['created_sources']} sources (total {stats['total_sources']}), "
            f"+{stats['created_tags']} tags (total {stats['total_tags']})."
        )
