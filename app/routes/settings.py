"""Sources registry and Settings / Personalization pages."""

from __future__ import annotations

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from app.extensions import db
from app.models import CollectionRun, DeliveryLog, Notification, Source, Tag, UserInterest
from app.services.event_service import get_default_user

settings_bp = Blueprint("settings", __name__)


@settings_bp.route("/sources", methods=["GET", "POST"])
def sources_page():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        url = (request.form.get("url") or "").strip()
        feed_url = (request.form.get("feed_url") or "").strip()
        category = (request.form.get("category") or "INDUSTRY").strip().upper()
        adapter_type = (request.form.get("adapter_type") or "rss").strip().lower()
        api_format = (request.form.get("api_format") or "").strip() or None
        domain = (request.form.get("domain") or "").strip()
        freq = request.form.get("collection_frequency_minutes", type=int) or 30
        reliability = request.form.get("reliability_score", type=float) or 80.0

        if not name or not feed_url:
            flash("Source name and feed/API URL are required.", "danger")
        elif Source.query.filter_by(name=name).first():
            flash(f"Source '{name}' already exists.", "warning")
        else:
            src = Source(
                name=name,
                url=url or feed_url,
                feed_url=feed_url,
                adapter_type=adapter_type,
                api_format=api_format,
                domain=domain,
                category=category,
                collection_frequency_minutes=max(5, freq),
                reliability_score=max(0.0, min(100.0, reliability)),
                enabled=True,
            )
            db.session.add(src)
            db.session.commit()
            flash(f"Added source '{name}'.", "success")
        return redirect(url_for("settings.sources_page"))

    sources = Source.query.order_by(Source.category.asc(), Source.name.asc()).all()
    recent_runs = (
        CollectionRun.query.order_by(CollectionRun.started_at.desc()).limit(25).all()
    )
    return render_template(
        "sources.html",
        active_page="sources",
        sources=sources,
        recent_runs=recent_runs,
    )


@settings_bp.route("/settings", methods=["GET", "POST"])
def settings_page():
    user = get_default_user()
    prefs = user.preferences if user else None
    all_tags = Tag.query.order_by(Tag.tag_type.asc(), Tag.name.asc()).all()

    if request.method == "POST" and user and prefs:
        prefs.timezone = (request.form.get("timezone") or "Asia/Kolkata").strip()
        prefs.digest_time = (request.form.get("digest_time") or "20:00").strip()
        prefs.digest_enabled = request.form.get("digest_enabled") == "on"
        prefs.alerts_enabled = request.form.get("alerts_enabled") == "on"
        prefs.whatsapp_opt_in = request.form.get("whatsapp_opt_in") == "on"
        prefs.whatsapp_recipient = (
            request.form.get("whatsapp_recipient") or ""
        ).strip()
        prefs.min_alert_score = max(
            0.0, min(100.0, request.form.get("min_alert_score", type=float) or 85.0)
        )
        prefs.cooldown_minutes = max(
            1, request.form.get("cooldown_minutes", type=int) or 30
        )
        prefs.max_daily_alerts = max(
            1, request.form.get("max_daily_alerts", type=int) or 5
        )

        # Save interest weight sliders
        for tag in all_tags:
            field_name = f"interest_{tag.id}"
            if field_name in request.form:
                weight = request.form.get(field_name, type=float)
                if weight is not None:
                    weight = max(0.0, min(100.0, weight))
                    ui = UserInterest.query.filter_by(
                        user_id=user.id, tag_id=tag.id
                    ).first()
                    if ui:
                        ui.weight = weight
                    else:
                        db.session.add(
                            UserInterest(user_id=user.id, tag_id=tag.id, weight=weight)
                        )

        db.session.commit()
        flash("Preferences and topic interest weights saved.", "success")
        return redirect(url_for("settings.settings_page"))

    interest_map = {
        ui.tag_id: ui.weight for ui in (user.interests if user else [])
    }
    recent_notifications = (
        Notification.query.order_by(Notification.scheduled_at.desc()).limit(15).all()
    )
    recent_delivery_logs = (
        DeliveryLog.query.order_by(DeliveryLog.sent_at.desc()).limit(20).all()
    )
    return render_template(
        "settings.html",
        active_page="settings",
        prefs=prefs,
        all_tags=all_tags,
        interest_map=interest_map,
        recent_notifications=recent_notifications,
        recent_delivery_logs=recent_delivery_logs,
        config_summary={
            "ai_enabled": current_app.config.get("AI_ENABLED"),
            "ai_provider": current_app.config.get("AI_PROVIDER"),
            "ai_model": current_app.config.get("AI_MODEL"),
            "whatsapp_enabled": current_app.config.get("WHATSAPP_ENABLED"),
            "whatsapp_test_mode": current_app.config.get("WHATSAPP_TEST_MODE"),
            "whatsapp_api_version": current_app.config.get("WHATSAPP_API_VERSION"),
        },
    )
