"""V2 Advanced Anomaly Detection & Weak Signal discovery (CPU-only statistics)."""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from datetime import timedelta

from app.extensions import db, ensure_utc, utcnow
from app.models import AnomalySignal, Article, Event, EventEntity, EventRelation, Source


def _upsert_signal(
    signal_type: str,
    topic_or_entity: str,
    domain: str,
    z_score: float,
    baseline_rate: float,
    current_rate: float,
    severity: str,
    explanation: str,
    linked_event_ids: list[int],
    reference_now,
) -> tuple[AnomalySignal, bool]:
    # Deduplicate active signals of same type + topic within 72h
    cutoff = reference_now - timedelta(hours=72)
    existing = AnomalySignal.query.filter(
        AnomalySignal.signal_type == signal_type,
        AnomalySignal.topic_or_entity == topic_or_entity,
        AnomalySignal.detected_at >= cutoff,
    ).first()
    if existing:
        existing.z_score = round(z_score, 2)
        existing.baseline_rate = round(baseline_rate, 2)
        existing.current_rate = round(current_rate, 2)
        existing.severity = severity
        existing.explanation = explanation
        existing.linked_event_ids_json = json.dumps(linked_event_ids[:8])
        return existing, False

    sig = AnomalySignal(
        signal_type=signal_type,
        topic_or_entity=topic_or_entity[:160],
        domain=domain,
        z_score=round(z_score, 2),
        baseline_rate=round(baseline_rate, 2),
        current_rate=round(current_rate, 2),
        severity=severity,
        explanation=explanation,
        linked_event_ids_json=json.dumps(linked_event_ids[:8]),
        status="active",
        detected_at=reference_now,
    )
    db.session.add(sig)
    return sig, True


def _detect_topic_bursts(events: list[Event], now) -> list[tuple[AnomalySignal, bool]]:
    """Detect sudden bursts in tag/category daily mention counts using z-score."""
    recent_cutoff = now - timedelta(hours=48)
    baseline_days = 12
    baseline_start = recent_cutoff - timedelta(days=baseline_days)

    recent_counts: Counter[str] = Counter()
    daily_baseline: dict[str, Counter[str]] = defaultdict(Counter)
    tag_events: dict[str, list[int]] = defaultdict(list)
    tag_domain: dict[str, str] = {}

    for ev in events:
        ev_time = ensure_utc(ev.last_seen_at) or now
        labels = set(ev.secondary_tags) | {ev.primary_category}
        for lbl in labels:
            tag_domain.setdefault(lbl, ev.primary_category)
            if ev_time >= recent_cutoff:
                recent_counts[lbl] += 1
                tag_events[lbl].append(ev.id)
            elif ev_time >= baseline_start:
                day_key = ev_time.strftime("%Y-%m-%d")
                daily_baseline[lbl][day_key] += 1

    results = []
    for lbl, rec_total in recent_counts.items():
        if rec_total < 2:
            continue
        rec_daily_rate = rec_total / 2.0
        # Build 12-day baseline series (including zero days)
        day_vals = [daily_baseline[lbl].get(((recent_cutoff - timedelta(days=d)).strftime("%Y-%m-%d")), 0) for d in range(1, baseline_days + 1)]
        mean = sum(day_vals) / len(day_vals)
        variance = sum((v - mean) ** 2 for v in day_vals) / len(day_vals)
        std = math.sqrt(variance) if variance > 0 else 0.35
        z_score = (rec_daily_rate - mean) / std
        ratio = (rec_daily_rate / mean) if mean > 0 else rec_daily_rate * 2.0

        if z_score >= 1.8 or (mean > 0 and ratio >= 2.5):
            sev = "high" if z_score >= 3.0 else ("medium" if z_score >= 2.2 else "watch")
            expl = (
                f"'{lbl}' appeared {rec_total}x in the last 48h ({rec_daily_rate:.1f}/day vs "
                f"baseline {mean:.2f}/day, z={z_score:.2f})."
            )
            results.append(
                _upsert_signal(
                    signal_type="topic_burst",
                    topic_or_entity=lbl,
                    domain=tag_domain.get(lbl, "MULTI"),
                    z_score=z_score,
                    baseline_rate=mean,
                    current_rate=rec_daily_rate,
                    severity=sev,
                    explanation=expl,
                    linked_event_ids=tag_events[lbl],
                    reference_now=now,
                )
            )
    return results


def _detect_weak_signals(events: list[Event], now) -> list[tuple[AnomalySignal, bool]]:
    """Surface early, low-coverage but high-technical-depth & credible developments."""
    results = []
    for ev in events:
        if ev.article_count > 2:
            continue
        score_rec = ev.latest_score_record
        if not score_rec:
            continue
        if (
            score_rec.technical_significance >= 60.0
            and score_rec.credibility >= 82.0
            and (score_rec.novelty >= 60.0 or ev.verification_status == "confirmed")
            and ev.priority != "critical"
        ):
            ent_links = EventEntity.query.filter_by(event_id=ev.id).all()
            rare_new = [
                el.entity.name
                for el in ent_links
                if el.entity and el.entity.mention_count <= 1
            ]
            strength = (score_rec.technical_significance + score_rec.novelty + score_rec.credibility) / 3.0
            z_proxy = max(1.2, (strength - 55.0) / 10.0)
            sev = "medium" if strength >= 76 else "watch"
            rare_note = f" Emerging entities: {', '.join(rare_new[:3])}." if rare_new else ""
            expl = (
                f"Early high-signal development ({ev.article_count} article(s)) with "
                f"T={score_rec.technical_significance:.0f}, N={score_rec.novelty:.0f}, "
                f"C={score_rec.credibility:.0f}.{rare_note}"
            )
            results.append(
                _upsert_signal(
                    signal_type="weak_signal",
                    topic_or_entity=ev.title[:120],
                    domain=ev.primary_category,
                    z_score=z_proxy,
                    baseline_rate=1.0,
                    current_rate=float(ev.article_count),
                    severity=sev,
                    explanation=expl,
                    linked_event_ids=[ev.id],
                    reference_now=now,
                )
            )
    return results


def _detect_cross_domain_convergence(now) -> list[tuple[AnomalySignal, bool]]:
    """Detect active cross-domain bridge relations signaling converging technologies."""
    bridges = (
        EventRelation.query.filter_by(is_cross_domain=True)
        .order_by(EventRelation.strength.desc())
        .limit(8)
        .all()
    )
    results = []
    for rel in bridges:
        if not rel.source_event or not rel.target_event:
            continue
        pair = f"{rel.source_event.primary_category} ↔ {rel.target_event.primary_category}"
        topic = f"{pair}: #{rel.source_event_id}↔#{rel.target_event_id}"
        sev = "high" if rel.strength >= 0.78 else "medium"
        results.append(
            _upsert_signal(
                signal_type="cross_domain_convergence",
                topic_or_entity=topic,
                domain="MULTI",
                z_score=rel.strength * 3.5,
                baseline_rate=0.2,
                current_rate=rel.strength,
                severity=sev,
                explanation=rel.explanation,
                linked_event_ids=[rel.source_event_id, rel.target_event_id],
                reference_now=now,
            )
        )
    return results


def _detect_source_spikes(now) -> list[tuple[AnomalySignal, bool]]:
    """Flag unusual 24h publication surges from high-reliability advisory sources."""
    cutoff_24h = now - timedelta(hours=24)
    cutoff_14d = now - timedelta(days=14)
    sources = Source.query.filter(Source.enabled.is_(True), Source.reliability_score >= 90.0).all()

    results = []
    for src in sources:
        recent_n = Article.query.filter(
            Article.source_id == src.id,
            Article.published_at >= cutoff_24h,
            Article.is_filtered.is_(False),
        ).count()
        if recent_n < 3:
            continue
        hist_n = Article.query.filter(
            Article.source_id == src.id,
            Article.published_at >= cutoff_14d,
            Article.published_at < cutoff_24h,
            Article.is_filtered.is_(False),
        ).count()
        baseline_daily = hist_n / 13.0
        if recent_n >= max(3, baseline_daily * 2.5):
            z_proxy = (recent_n - baseline_daily) / max(0.5, math.sqrt(max(0.25, baseline_daily)))
            event_ids = list(
                {
                    a.primary_event.id
                    for a in Article.query.filter(
                        Article.source_id == src.id,
                        Article.published_at >= cutoff_24h,
                    ).all()
                    if a.primary_event
                }
            )
            results.append(
                _upsert_signal(
                    signal_type="source_spike",
                    topic_or_entity=src.name,
                    domain=src.category,
                    z_score=z_proxy,
                    baseline_rate=baseline_daily,
                    current_rate=float(recent_n),
                    severity="high" if recent_n >= 5 else "medium",
                    explanation=(
                        f"{src.name} published {recent_n} items in the last 24h "
                        f"(baseline {baseline_daily:.2f}/day)."
                    ),
                    linked_event_ids=event_ids,
                    reference_now=now,
                )
            )
    return results


def detect_all_anomalies(reference_now=None) -> dict[str, int]:
    """Run all 4 statistical anomaly & weak-signal detectors and persist results."""
    now = ensure_utc(reference_now) or utcnow()
    events = (
        Event.query.filter_by(status="active")
        .order_by(Event.latest_score.desc())
        .all()
    )

    all_res = []
    all_res.extend(_detect_topic_bursts(events, now))
    all_res.extend(_detect_weak_signals(events, now))
    all_res.extend(_detect_cross_domain_convergence(now))
    all_res.extend(_detect_source_spikes(now))
    db.session.commit()

    created = sum(1 for _, is_new in all_res if is_new)
    return {
        "signals_evaluated": len(all_res),
        "signals_created": created,
        "total_active_signals": AnomalySignal.query.filter_by(status="active").count(),
    }


def acknowledge_signal(signal_id: int) -> AnomalySignal | None:
    sig = db.session.get(AnomalySignal, signal_id)
    if not sig:
        return None
    sig.status = "acknowledged"
    db.session.commit()
    return sig


def dismiss_signal(signal_id: int) -> AnomalySignal | None:
    sig = db.session.get(AnomalySignal, signal_id)
    if not sig:
        return None
    sig.status = "dismissed"
    db.session.commit()
    return sig
