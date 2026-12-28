"""News feed route displaying all collected articles with filtering."""

from __future__ import annotations

from datetime import timedelta

from flask import Blueprint, render_template, request
from sqlalchemy import or_

from app.extensions import utcnow
from app.models import Article, Source

news_bp = Blueprint("news", __name__)


@news_bp.route("/news")
def news_feed():
    search = request.args.get("q", "").strip()
    source_id = request.args.get("source_id", type=int)
    category = request.args.get("category", "").strip().upper()
    hours = request.args.get("hours", type=int)
    show_filtered = request.args.get("filtered", "0") == "1"

    q = Article.query.join(Source, Source.id == Article.source_id)
    if not show_filtered:
        q = q.filter(Article.is_filtered.is_(False))
    if source_id:
        q = q.filter(Article.source_id == source_id)
    if category and category != "ALL":
        q = q.filter(Source.category == category)
    if hours and hours > 0:
        q = q.filter(Article.published_at >= utcnow() - timedelta(hours=hours))
    if search:
        like_term = f"%{search}%"
        q = q.filter(
            or_(
                Article.title.ilike(like_term),
                Article.description.ilike(like_term),
            )
        )

    articles = q.order_by(Article.published_at.desc(), Article.id.desc()).limit(150).all()
    sources = Source.query.order_by(Source.name.asc()).all()

    return render_template(
        "news.html",
        active_page="news",
        articles=articles,
        sources=sources,
        search=search,
        selected_source_id=source_id,
        selected_category=category,
        hours=hours,
        show_filtered=show_filtered,
    )
