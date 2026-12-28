"""V4 SQLite FTS5 BM25 full-text search engine with safe query sanitization and fallback."""

from __future__ import annotations

import logging
import re

from sqlalchemy import or_, text

from app.extensions import db
from app.models import Entity, Event, EventEntity

logger = logging.getLogger("techpulse.intelligence.search")

FTS_TABLE_SQL = """
CREATE VIRTUAL TABLE IF NOT EXISTS events_fts USING fts5(
    event_id UNINDEXED,
    title,
    description,
    summary_text,
    entities_text,
    tags_text,
    tokenize='porter unicode61'
);
"""


def ensure_fts_table() -> bool:
    """Create the FTS5 virtual table if it does not exist."""
    try:
        db.session.execute(text(FTS_TABLE_SQL))
        db.session.commit()
        return True
    except Exception as exc:
        db.session.rollback()
        logger.warning("FTS5 table creation failed: %s", exc)
        return False


def _sanitize_fts_query(raw_query: str) -> str:
    """Convert arbitrary user input (e.g., CVE-2026-41102, C++, quoted phrases) into safe FTS5 MATCH syntax."""
    q = (raw_query or "").strip()
    if not q:
        return ""

    # Preserve quoted phrases verbatim (stripping stray internal operators)
    tokens: list[str] = []
    for part in re.findall(r'"([^"]+)"|(\S+)', q):
        phrase, word = part
        if phrase:
            clean_phrase = re.sub(r'[^\w\s.\-]', " ", phrase).strip()
            if clean_phrase:
                tokens.append(f'"{clean_phrase}"')
        elif word:
            # Quote tokens containing hyphens/dots/plus so FTS5 treats CVE-2026-41102 as a literal phrase
            clean = re.sub(r'[^\w.\-+]', "", word).strip()
            if not clean:
                continue
            if any(ch in clean for ch in "-.+"):
                tokens.append(f'"{clean}"')
            elif clean.upper() in {"AND", "OR", "NOT"}:
                continue
            else:
                tokens.append(f"{clean}*")

    return " ".join(tokens)


def _event_document_fields(event: Event) -> dict[str, str]:
    summary = event.latest_summary
    summary_text = ""
    if summary:
        summary_text = " ".join(
            [
                summary.what_happened or "",
                summary.what_is_new or "",
                summary.significance or "",
            ]
        )

    ent_rows = (
        db.session.query(Entity.name)
        .join(EventEntity, EventEntity.entity_id == Entity.id)
        .filter(EventEntity.event_id == event.id)
        .all()
    )
    entities_text = " ".join(r[0] for r in ent_rows)
    tags_text = " ".join(list(event.categories) + list(event.secondary_tags))
    return {
        "event_id": str(event.id),
        "title": event.title or "",
        "description": event.description or "",
        "summary_text": summary_text,
        "entities_text": entities_text,
        "tags_text": tags_text,
    }


def index_event(event: Event) -> bool:
    """Upsert a single event into the SQLite FTS5 index."""
    if not ensure_fts_table():
        return False
    try:
        db.session.execute(
            text("DELETE FROM events_fts WHERE event_id = :eid"),
            {"eid": str(event.id)},
        )
        if event.status == "active":
            doc = _event_document_fields(event)
            db.session.execute(
                text(
                    "INSERT INTO events_fts (event_id, title, description, summary_text, entities_text, tags_text) "
                    "VALUES (:event_id, :title, :description, :summary_text, :entities_text, :tags_text)"
                ),
                doc,
            )
        db.session.commit()
        return True
    except Exception as exc:
        db.session.rollback()
        logger.warning("FTS5 indexing failed for event #%s: %s", event.id, exc)
        return False


def rebuild_fts_index() -> dict[str, int]:
    """Rebuild the entire events_fts virtual table from active Event records."""
    if not ensure_fts_table():
        return {"indexed": 0, "ok": 0}
    try:
        db.session.execute(text("DELETE FROM events_fts"))
        events = Event.query.filter_by(status="active").all()
        for ev in events:
            doc = _event_document_fields(ev)
            db.session.execute(
                text(
                    "INSERT INTO events_fts (event_id, title, description, summary_text, entities_text, tags_text) "
                    "VALUES (:event_id, :title, :description, :summary_text, :entities_text, :tags_text)"
                ),
                doc,
            )
        db.session.commit()
        return {"indexed": len(events), "ok": 1}
    except Exception as exc:
        db.session.rollback()
        logger.warning("FTS5 rebuild failed: %s", exc)
        return {"indexed": 0, "ok": 0}


def search_events_fts(
    query: str,
    category: str | None = None,
    priority: str | None = None,
    limit: int = 30,
) -> dict:
    """Search active events using FTS5 BM25 ranking with highlighted snippets and safe SQL fallback."""
    raw_query = (query or "").strip()
    if not raw_query:
        return {"query": "", "engine": "fts5", "count": 0, "results": []}

    sanitized = _sanitize_fts_query(raw_query)
    if sanitized and ensure_fts_table():
        try:
            # Ensure index is populated if events exist
            fts_count = db.session.execute(text("SELECT COUNT(*) FROM events_fts")).scalar() or 0
            if fts_count == 0 and Event.query.filter_by(status="active").count() > 0:
                rebuild_fts_index()

            sql = text(
                """
                SELECT
                    event_id,
                    bm25(events_fts, 0.0, 4.0, 1.8, 1.4, 2.2, 1.2) AS rank_score,
                    snippet(events_fts, 2, '[HL]', '[/HL]', '…', 20) AS desc_snippet,
                    snippet(events_fts, 1, '[HL]', '[/HL]', '…', 16) AS title_snippet
                FROM events_fts
                WHERE events_fts MATCH :q
                ORDER BY rank_score ASC
                LIMIT :lim
                """
            )
            rows = db.session.execute(sql, {"q": sanitized, "lim": limit * 2}).fetchall()
            event_ids = [int(r[0]) for r in rows]
            if event_ids:
                ev_map = {
                    e.id: e
                    for e in Event.query.filter(
                        Event.id.in_(event_ids), Event.status == "active"
                    ).all()
                }
                results = []
                for row in rows:
                    eid = int(row[0])
                    ev = ev_map.get(eid)
                    if not ev:
                        continue
                    if category and category.upper() != "ALL" and category.upper() not in {c.upper() for c in ev.categories}:
                        continue
                    if priority and priority.lower() != "all" and ev.priority != priority.lower():
                        continue
                    # bm25() in SQLite is negative (lower = better match); convert to positive score
                    bm25_display = round(abs(float(row[1] or 0.0)), 2)
                    results.append(
                        {
                            "event": ev,
                            "event_dict": ev.to_dict(),
                            "bm25_score": bm25_display,
                            "title_snippet": row[3] or ev.title,
                            "snippet": row[2] or (ev.description or "")[:200],
                        }
                    )
                    if len(results) >= limit:
                        break
                return {
                    "query": raw_query,
                    "sanitized_query": sanitized,
                    "engine": "fts5",
                    "count": len(results),
                    "results": results,
                }
        except Exception as exc:
            db.session.rollback()
            logger.warning("FTS5 query '%s' failed, falling back to LIKE: %s", raw_query, exc)

    # Safe SQL LIKE fallback
    like_term = f"%{raw_query}%"
    q = Event.query.filter(
        Event.status == "active",
        or_(Event.title.ilike(like_term), Event.description.ilike(like_term)),
    )
    if category and category.upper() != "ALL":
        q = q.filter(Event.primary_category == category.upper())
    if priority and priority.lower() != "all":
        q = q.filter(Event.priority == priority.lower())
    events = q.order_by(Event.latest_score.desc()).limit(limit).all()
    return {
        "query": raw_query,
        "sanitized_query": sanitized,
        "engine": "sql_like_fallback",
        "count": len(events),
        "results": [
            {
                "event": ev,
                "event_dict": ev.to_dict(),
                "bm25_score": 0.0,
                "title_snippet": ev.title,
                "snippet": (ev.description or "")[:200],
            }
            for ev in events
        ],
    }
