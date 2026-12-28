"""Evaluate TechPulse ingestion, classification, clustering, and scoring on 100 labeled articles."""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.collectors.base import RawArticle, canonicalize_url, parse_timestamp_utc
from app.extensions import db, utcnow
from app.intelligence.classifier import classify_text
from app.models import Alert, Article, Event, Source
from app.services.event_service import get_default_user
from app.services.news_service import ingest_raw_articles_batch
from scripts.seed_sources import seed_all

DATASET_PATH = ROOT_DIR / "tests" / "data" / "labeled_articles_100.json"


def _compute_pairwise_clustering_metrics(gold_to_pred: list[tuple[str, int]]) -> tuple[float, float]:
    """Compute pairwise precision and recall for event clustering."""
    tp = fp = fn = 0
    for (g1, p1), (g2, p2) in combinations(gold_to_pred, 2):
        same_gold = g1 == g2
        same_pred = p1 == p2
        if same_gold and same_pred:
            tp += 1
        elif not same_gold and same_pred:
            fp += 1
        elif same_gold and not same_pred:
            fn += 1
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    return precision, recall


def _compute_multilabel_f1(y_true: list[set[str]], y_pred: list[set[str]]) -> tuple[float, float]:
    labels = sorted(set().union(*y_true, *y_pred))
    tp_total = fp_total = fn_total = 0
    per_label_f1 = []
    for lbl in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if lbl in t and lbl in p)
        fp = sum(1 for t, p in zip(y_true, y_pred) if lbl not in t and lbl in p)
        fn = sum(1 for t, p in zip(y_true, y_pred) if lbl in t and lbl not in p)
        tp_total += tp
        fp_total += fp
        fn_total += fn
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        per_label_f1.append(f1)
    micro_prec = tp_total / (tp_total + fp_total) if (tp_total + fp_total) else 0.0
    micro_rec = tp_total / (tp_total + fn_total) if (tp_total + fn_total) else 0.0
    micro_f1 = (2 * micro_prec * micro_rec / (micro_prec + micro_rec)) if (micro_prec + micro_rec) else 0.0
    macro_f1 = sum(per_label_f1) / len(per_label_f1) if per_label_f1 else 0.0
    return micro_f1, macro_f1


def run_evaluation(dataset_path: Path = DATASET_PATH, verbose: bool = True) -> dict:
    records = json.loads(dataset_path.read_text(encoding="utf-8"))
    app = create_app("testing")

    with app.app_context():
        db.create_all()
        seed_all()
        user = get_default_user()
        if user and user.preferences:
            user.preferences.max_daily_alerts = 50
            user.preferences.cooldown_minutes = 0
            db.session.commit()

        sources_by_name = {s.name: s for s in Source.query.all()}
        default_src = next(iter(sources_by_name.values()))
        now = utcnow()

        items: list[tuple[Source, RawArticle]] = []
        y_true_cats: list[set[str]] = []
        y_pred_cats: list[set[str]] = []
        meta_by_url: dict[str, dict] = {}

        for rec in records:
            src = sources_by_name.get(rec["source_name"], default_src)
            pub_dt = parse_timestamp_utc(rec.get("published_at")) or now
            raw = RawArticle(
                title=rec["title"],
                url=rec["url"],
                canonical_url=canonicalize_url(rec["url"]),
                description=rec["description"],
                content=rec.get("content", rec["description"]),
                published_at=pub_dt,
                source_id=src.id,
                metadata=rec.get("metadata", {}),
            )
            items.append((src, raw))
            if not rec.get("expected_is_promo"):
                cls_res = classify_text(
                    title=raw.title,
                    description=raw.description,
                    source_category=src.category,
                    metadata=raw.metadata,
                )
                y_true_cats.append(set(rec["expected_categories"]))
                y_pred_cats.append(set(cls_res.categories.keys()))
            meta_by_url[raw.canonical_url] = rec

        stats = ingest_raw_articles_batch(
            items,
            user=user,
            reference_now=now,
            max_age_days=365,
            evaluate_alerts=True,
        )

        # Pairwise clustering metrics across non-duplicate, non-promo ingested articles
        gold_to_pred: list[tuple[str, int]] = []
        cluster_expected_critical: dict[str, bool] = defaultdict(bool)
        cluster_expected_important: dict[str, bool] = defaultdict(bool)

        for art in Article.query.filter_by(is_filtered=False).all():
            rec = meta_by_url.get(art.canonical_url)
            if not rec or not art.primary_event:
                continue
            cid = rec["expected_cluster_id"]
            gold_to_pred.append((cid, art.primary_event.id))
            if rec.get("expected_is_critical"):
                cluster_expected_critical[cid] = True
            if rec.get("expected_is_important"):
                cluster_expected_important[cid] = True

        cl_prec, cl_rec = _compute_pairwise_clustering_metrics(gold_to_pred)
        micro_f1, macro_f1 = _compute_multilabel_f1(y_true_cats, y_pred_cats)

        # Critical alert precision & Important development recall
        event_gold_clusters: dict[int, set[str]] = defaultdict(set)
        for cid, eid in gold_to_pred:
            event_gold_clusters[eid].add(cid)

        alerts = Alert.query.all()
        alert_tp = sum(
            1
            for a in alerts
            if any(cluster_expected_critical.get(c, False) for c in event_gold_clusters[a.event_id])
        )
        crit_alert_prec = alert_tp / len(alerts) if alerts else 0.0

        # Duplicate alert rate
        alert_event_ids = [a.event_id for a in alerts]
        dup_alert_count = len(alert_event_ids) - len(set(alert_event_ids))
        dup_rate = dup_alert_count / len(alert_event_ids) if alert_event_ids else 0.0

        # Important development recall (clusters with expected_is_important or critical)
        target_clusters = {
            c for c, v in cluster_expected_important.items() if v
        } | {c for c, v in cluster_expected_critical.items() if v}
        recalled_clusters = set()
        for ev in Event.query.filter_by(status="active").all():
            if ev.priority in {"important", "critical"}:
                recalled_clusters.update(event_gold_clusters[ev.id] & target_clusters)
        imp_recall = len(recalled_clusters) / len(target_clusters) if target_clusters else 1.0

        # Source coverage
        sources_covered = len({a.source_id for a in Article.query.all()})

        metrics = {
            "total_input_records": len(records),
            "articles_ingested": stats["articles_ingested"],
            "duplicates_skipped": stats["duplicates_skipped"],
            "filtered_promos": stats["filtered_count"],
            "events_created": Event.query.filter_by(status="active").count(),
            "alerts_triggered": len(alerts),
            "critical_alert_precision": round(crit_alert_prec, 4),
            "important_recall": round(imp_recall, 4),
            "clustering_precision": round(cl_prec, 4),
            "clustering_recall": round(cl_rec, 4),
            "classification_micro_f1": round(micro_f1, 4),
            "classification_macro_f1": round(macro_f1, 4),
            "duplicate_notification_rate": round(dup_rate, 4),
            "sources_covered": sources_covered,
        }

        if verbose:
            print("=== TechPulse 100-Article Evaluation Benchmark ===")
            for k, v in metrics.items():
                print(f"  {k:30s}: {v}")
        return metrics


if __name__ == "__main__":
    run_evaluation(verbose=True)
