"""V2 Knowledge Graph & Cross-Domain Discovery engine (deterministic, CPU-only)."""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from app.extensions import db, ensure_utc, utcnow
from app.intelligence.event_clusterer import LsaSimilarityBackend, TfidfSimilarityBackend
from app.models import Entity, Event, EventEntity, EventRelation

# Regex entity extractors: (pattern, entity_type, domain, normalize_upper)
REGEX_ENTITIES: list[tuple[re.Pattern, str, str, bool]] = [
    (re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.I), "vulnerability", "CYBERSECURITY", True),
    (re.compile(r"\b(?:2\d{3}\.\d{4,5})(?:v\d+)?\b"), "standard", "COMPUTER_SCIENCE", False),
    (re.compile(r"\b(?:ML-KEM|ML-DSA|SLH-DSA|FIPS\s*\d{3}|RFC\s*\d{4})\b", re.I), "standard", "CRYPTOGRAPHY", True),
    (re.compile(r"\bLinux\s+[Kk]ernel\s+\d+\.\d+\b"), "technology", "COMPUTER_SCIENCE", False),
    (re.compile(r"\b(?:Reasoner-\d+|AlphaFold(?:-[A-Za-z]+)?|Whisper-[A-Za-z]+|SmolVLM-\d+|FlashKV-Quant|Heron-\d+|GPT-\d[a-z]?|Claude\s+\d+(?:\.\d+)?|Gemini\s+\d+(?:\.\d+)?|Llama\s+\d+(?:\.\d+)?)\b", re.I), "model", "AI", False),
]

# Curated technology lexicon: (display_name, regex, entity_type, domain)
LEXICON_ENTITIES: list[tuple[str, re.Pattern, str, str]] = [
    # Organizations
    ("OpenAI", re.compile(r"\bOpenAI\b", re.I), "organization", "AI"),
    ("Google DeepMind", re.compile(r"\bDeepMind\b", re.I), "organization", "AI"),
    ("Google Quantum AI", re.compile(r"\bGoogle Quantum AI\b", re.I), "organization", "QUANTUM"),
    ("IBM Quantum", re.compile(r"\bIBM Quantum\b", re.I), "organization", "QUANTUM"),
    ("Hugging Face", re.compile(r"\bHugging Face\b", re.I), "organization", "AI"),
    ("CISA", re.compile(r"\bCISA\b", re.I), "organization", "CYBERSECURITY"),
    ("NIST", re.compile(r"\bNIST\b", re.I), "organization", "CYBERSECURITY"),
    ("Cisco", re.compile(r"\bCisco(?:\s+IOS\s+XE)?\b", re.I), "organization", "CYBERSECURITY"),
    ("Fortinet", re.compile(r"\bFortinet(?:\s+FortiOS)?\b", re.I), "organization", "CYBERSECURITY"),
    ("Ivanti", re.compile(r"\bIvanti(?:\s+Connect\s+Secure)?\b", re.I), "organization", "CYBERSECURITY"),
    ("Cloudflare", re.compile(r"\bCloudflare\b", re.I), "organization", "COMPUTER_SCIENCE"),
    ("Microsoft Research", re.compile(r"\bMicrosoft Research\b", re.I), "organization", "COMPUTER_SCIENCE"),
    ("NVIDIA", re.compile(r"\bNVIDIA\b", re.I), "organization", "EMERGING_TECH"),
    ("Anthropic", re.compile(r"\bAnthropic\b", re.I), "organization", "AI"),
    # Concepts & Technologies
    ("Post-Quantum Cryptography", re.compile(r"\bpost[- ]quantum(?:\s+cryptography)?|\bpqc\b", re.I), "concept", "QUANTUM"),
    ("Surface Code", re.compile(r"\bsurface code\b", re.I), "concept", "QUANTUM"),
    ("Logical Qubits", re.compile(r"\blogical qubits?\b", re.I), "concept", "QUANTUM"),
    ("Quantum Error Correction", re.compile(r"\bquantum error correction|\bqec\b", re.I), "concept", "QUANTUM"),
    ("Sparse MoE", re.compile(r"\bsparse mixture[- ]of[- ]experts|\bmixture[- ]of[- ]experts|\bmoe\b", re.I), "concept", "AI"),
    ("KV-Cache Quantization", re.compile(r"\bkv[- ]cache\s+(?:quantization|compression)\b", re.I), "concept", "AI"),
    ("Prompt Injection", re.compile(r"\bprompt injection\b", re.I), "concept", "CYBERSECURITY"),
    ("Capability Tokens", re.compile(r"\bcapability tokens?\b", re.I), "concept", "COMPUTER_SCIENCE"),
    ("AI Agents", re.compile(r"\b(?:autonomous\s+)?ai agents?|llm agents?\b", re.I), "technology", "AI"),
    ("eBPF", re.compile(r"\bebpf(?:\s+arenas)?\b", re.I), "technology", "COMPUTER_SCIENCE"),
    ("Formal Verification", re.compile(r"\bformal verification\b", re.I), "concept", "COMPUTER_SCIENCE"),
    ("Raft Consensus", re.compile(r"\braft\s+consensus|\bpaxos\b", re.I), "concept", "COMPUTER_SCIENCE"),
    ("Optical Chiplets", re.compile(r"\boptical chiplet(?:s|\s+interconnects?)?\b", re.I), "hardware", "EMERGING_TECH"),
    ("Silicon Photonics", re.compile(r"\bsilicon photonics\b", re.I), "hardware", "EMERGING_TECH"),
    ("Neuromorphic NPU", re.compile(r"\bneuromorphic\b", re.I), "hardware", "EMERGING_TECH"),
    ("EU AI Act", re.compile(r"\beu ai act\b", re.I), "standard", "INDUSTRY"),
    ("Remote Code Execution", re.compile(r"\bremote code execution|\brce\b", re.I), "vulnerability", "CYBERSECURITY"),
    ("Authentication Bypass", re.compile(r"\bauthentication bypass\b", re.I), "vulnerability", "CYBERSECURITY"),
    ("Supply-Chain Security", re.compile(r"\bsupply[- ]chain\s+(?:attack|malware|security)\b", re.I), "concept", "CYBERSECURITY"),
    ("Zero-Day", re.compile(r"\bzero[- ]day|0[- ]day\b", re.I), "vulnerability", "CYBERSECURITY"),
    ("DDoS Mitigation", re.compile(r"\bddos(?:\s+mitigation|\s+botnet)?\b", re.I), "concept", "CYBERSECURITY"),
    ("Compilers & LLVM", re.compile(r"\bcompilers?|llvm\b", re.I), "technology", "COMPUTER_SCIENCE"),
    ("Rust Memory Safety", re.compile(r"\bmemory[- ]safe(?:ty)?\b", re.I), "concept", "COMPUTER_SCIENCE"),
    ("Lattice Cryptography", re.compile(r"\blattice[- ]based\b", re.I), "concept", "QUANTUM"),
    ("Reasoning Models", re.compile(r"\breasoning models?\b", re.I), "concept", "AI"),
    ("Transformer Inference", re.compile(r"\b(?:llm|transformer)\s+inference\b", re.I), "concept", "AI"),
    ("Cryptographic Keys", re.compile(r"\brsa\b|\becc\b", re.I), "concept", "CYBERSECURITY"),
    ("HBM4", re.compile(r"\bhbm4\b", re.I), "hardware", "EMERGING_TECH"),
    ("2nm Wafer", re.compile(r"\b2nm\b", re.I), "hardware", "EMERGING_TECH"),
]

# Explicit cross-domain bridge rules highlighting meaningful intersections
CROSS_DOMAIN_BRIDGE_PAIRS: dict[frozenset[str], str] = {
    frozenset({"QUANTUM", "CYBERSECURITY"}): "Quantum ↔ Cybersecurity intersection (cryptography & threat readiness)",
    frozenset({"AI", "CYBERSECURITY"}): "AI ↔ Cybersecurity intersection (agent safety, offensive/defensive AI)",
    frozenset({"EMERGING_TECH", "AI"}): "Emerging Hardware ↔ AI intersection (silicon & compute bottlenecks)",
    frozenset({"COMPUTER_SCIENCE", "AI"}): "CS Systems ↔ AI intersection (inference efficiency, verification, compilers)",
    frozenset({"COMPUTER_SCIENCE", "CYBERSECURITY"}): "CS Systems ↔ Cybersecurity intersection (kernel safety, memory & edge defense)",
    frozenset({"INDUSTRY", "AI"}): "Industry/Policy ↔ AI intersection (regulation & infrastructure)",
}


def _norm_entity_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def extract_entities_from_text(text: str) -> list[dict]:
    """Deterministically extract structured entities from event text."""
    if not text:
        return []
    found: dict[str, dict] = {}

    for pat, etype, domain, to_upper in REGEX_ENTITIES:
        for match in pat.finditer(text):
            raw = match.group(0).strip()
            name = raw.upper() if to_upper else re.sub(r"\s+", " ", raw)
            # Ignore stray 4-digit year numbers masquerading as arxiv IDs
            if etype == "standard" and "." in name and len(name) < 9:
                continue
            norm = _norm_entity_name(name)
            if norm not in found:
                found[norm] = {
                    "name": name,
                    "normalized_name": norm,
                    "entity_type": etype,
                    "domain": domain,
                    "confidence": 0.94,
                }

    for display_name, pat, etype, domain in LEXICON_ENTITIES:
        if pat.search(text):
            norm = _norm_entity_name(display_name)
            if norm not in found:
                found[norm] = {
                    "name": display_name,
                    "normalized_name": norm,
                    "entity_type": etype,
                    "domain": domain,
                    "confidence": 0.88,
                }

    return list(found.values())


def extract_and_link_entities(event: Event) -> list[Entity]:
    """Extract entities from an Event and its articles, persisting Entity & EventEntity rows."""
    parts = [event.title, event.description or ""]
    for art in event.articles[:6]:
        parts.append(art.title)
        parts.append((art.description or "")[:500])
    combined = " ".join(parts)

    extracted = extract_entities_from_text(combined)
    ev_time = ensure_utc(event.last_seen_at) or utcnow()
    linked_entities: list[Entity] = []

    for item in extracted:
        ent = Entity.query.filter_by(normalized_name=item["normalized_name"]).first()
        if not ent:
            ent = Entity(
                name=item["name"],
                normalized_name=item["normalized_name"],
                entity_type=item["entity_type"],
                domain=item["domain"],
                first_seen_at=ev_time,
                last_seen_at=ev_time,
                mention_count=1,
            )
            db.session.add(ent)
            db.session.flush()
        else:
            ent_last = ensure_utc(ent.last_seen_at) or ev_time
            if ev_time > ent_last:
                ent.last_seen_at = ev_time

        existing_link = EventEntity.query.filter_by(
            event_id=event.id, entity_id=ent.id
        ).first()
        if not existing_link:
            db.session.add(
                EventEntity(
                    event_id=event.id,
                    entity_id=ent.id,
                    confidence=item["confidence"],
                    role="primary" if item["entity_type"] in {"vulnerability", "model"} else "mentioned",
                )
            )
            ent.mention_count = EventEntity.query.filter_by(entity_id=ent.id).count() + 1
        linked_entities.append(ent)

    db.session.commit()
    return linked_entities


def _upsert_relation(
    ev_a: Event,
    ev_b: Event,
    relation_type: str,
    strength: float,
    is_cross_domain: bool,
    explanation: str,
) -> EventRelation:
    src_id, tgt_id = sorted((ev_a.id, ev_b.id))
    rel = EventRelation.query.filter_by(
        source_event_id=src_id,
        target_event_id=tgt_id,
        relation_type=relation_type,
    ).first()
    if rel:
        rel.strength = max(rel.strength, round(strength, 4))
        rel.is_cross_domain = is_cross_domain
        rel.explanation = explanation
    else:
        rel = EventRelation(
            source_event_id=src_id,
            target_event_id=tgt_id,
            relation_type=relation_type,
            strength=round(strength, 4),
            is_cross_domain=is_cross_domain,
            explanation=explanation,
        )
        db.session.add(rel)
    return rel


def discover_event_relations(
    event: Event,
    candidate_events: list[Event] | None = None,
    use_lsa: bool = True,
    max_relations_per_event: int = 8,
) -> list[EventRelation]:
    """Discover entity-based, semantic (LSA/TF-IDF), and cross-domain bridge relations."""
    if candidate_events is None:
        candidate_events = (
            Event.query.filter(Event.status == "active", Event.id != event.id)
            .order_by(Event.last_seen_at.desc())
            .limit(80)
            .all()
        )
    else:
        candidate_events = [c for c in candidate_events if c.id != event.id and c.status == "active"]

    if not candidate_events:
        return []

    ev_ent_map = {el.entity_id: el.entity for el in EventEntity.query.filter_by(event_id=event.id).all()}
    ev_tags = set(event.secondary_tags)
    ev_cats = {c.upper() for c in event.categories}

    backend = LsaSimilarityBackend() if use_lsa else TfidfSimilarityBackend()
    query_text = f"{event.title} {event.description or ''}"
    cand_texts = [f"{c.title} {c.description or ''}" for c in candidate_events]
    sims = backend.score_one_to_many(query_text, cand_texts)

    created: list[EventRelation] = []
    scored_candidates = []

    for cand, sim in zip(candidate_events, sims):
        cand_ent_map = {
            el.entity_id: el.entity for el in EventEntity.query.filter_by(event_id=cand.id).all()
        }
        shared_ent_ids = set(ev_ent_map.keys()) & set(cand_ent_map.keys())
        shared_ents = [ev_ent_map[eid] for eid in shared_ent_ids]
        shared_names = sorted({e.name for e in shared_ents})

        cand_tags = set(cand.secondary_tags)
        shared_tags = sorted(ev_tags & cand_tags)
        cand_cats = {c.upper() for c in cand.categories}

        is_cross_domain = event.primary_category != cand.primary_category
        pair_key = frozenset({event.primary_category, cand.primary_category})
        bridge_label = CROSS_DOMAIN_BRIDGE_PAIRS.get(pair_key)

        has_cve_match = any(e.entity_type == "vulnerability" and e.name.startswith("CVE-") for e in shared_ents)
        cross_cat_overlap = bool(ev_cats & cand_cats) and is_cross_domain

        strength = 0.0
        rel_type = None
        explanation = ""

        if has_cve_match:
            rel_type = "same_cve_family"
            strength = 0.95
            explanation = f"Shares vulnerability identifier(s): {', '.join(shared_names[:4])}"
        elif is_cross_domain and (shared_ents or cross_cat_overlap or (shared_tags and sim >= 0.14)):
            # Cross-domain bridge!
            raw_strength = min(0.95, 0.35 + 0.22 * len(shared_ents) + 0.14 * len(shared_tags) + 0.35 * sim)
            if raw_strength >= 0.45:
                rel_type = "cross_domain_bridge"
                strength = raw_strength
                reason_bits = []
                if shared_names:
                    reason_bits.append(f"shared entities [{', '.join(shared_names[:4])}]")
                if shared_tags:
                    reason_bits.append(f"shared tags [{', '.join(shared_tags[:4])}]")
                if not reason_bits and cross_cat_overlap:
                    reason_bits.append(f"overlapping domain tags {sorted(ev_cats & cand_cats)}")
                prefix = bridge_label or f"Cross-domain bridge ({event.primary_category} ↔ {cand.primary_category})"
                explanation = f"{prefix}: {'; '.join(reason_bits)}"
        elif shared_ents and (len(shared_ents) >= 1):
            raw_strength = min(0.92, 0.28 + 0.22 * len(shared_ents) + 0.35 * sim)
            if raw_strength >= 0.42:
                rel_type = "shared_entity"
                strength = raw_strength
                explanation = f"Connected via shared entities: {', '.join(shared_names[:5])}"
        elif sim >= 0.30 or (shared_tags and sim >= 0.20):
            rel_type = "semantic_link"
            strength = min(0.88, sim + 0.08 * len(shared_tags))
            tag_note = f" and tags [{', '.join(shared_tags[:3])}]" if shared_tags else ""
            explanation = f"Semantic similarity ({sim:.2f}){tag_note}"

        if rel_type:
            scored_candidates.append((strength, cand, rel_type, is_cross_domain, explanation))

    scored_candidates.sort(key=lambda x: x[0], reverse=True)
    for strength, cand, rel_type, is_cross, expl in scored_candidates[:max_relations_per_event]:
        rel = _upsert_relation(event, cand, rel_type, strength, is_cross, expl)
        created.append(rel)

    db.session.commit()
    return created


def rebuild_knowledge_graph(use_lsa: bool = True) -> dict[str, int]:
    """Extract entities and discover relations across all active events."""
    events = Event.query.filter_by(status="active").order_by(Event.latest_score.desc()).all()
    for ev in events:
        extract_and_link_entities(ev)
    for ev in events:
        discover_event_relations(ev, candidate_events=events, use_lsa=use_lsa)

    # Refresh exact mention counts
    for ent in Entity.query.all():
        ent.mention_count = EventEntity.query.filter_by(entity_id=ent.id).count()
    db.session.commit()

    return {
        "events_processed": len(events),
        "total_entities": Entity.query.count(),
        "total_relations": EventRelation.query.count(),
        "cross_domain_bridges": EventRelation.query.filter_by(is_cross_domain=True).count(),
    }


def get_event_connections(event_id: int) -> dict:
    """Return entities and graph relations connected to a single event."""
    ent_links = (
        EventEntity.query.filter_by(event_id=event_id)
        .join(Entity, Entity.id == EventEntity.entity_id)
        .order_by(Entity.mention_count.desc())
        .all()
    )
    rels = (
        EventRelation.query.filter(
            (EventRelation.source_event_id == event_id)
            | (EventRelation.target_event_id == event_id)
        )
        .order_by(EventRelation.is_cross_domain.desc(), EventRelation.strength.desc())
        .all()
    )
    connections = []
    for r in rels:
        other = r.target_event if r.source_event_id == event_id else r.source_event
        if not other:
            continue
        connections.append(
            {
                "relation_id": r.id,
                "relation_type": r.relation_type,
                "strength": round(r.strength, 2),
                "is_cross_domain": r.is_cross_domain,
                "explanation": r.explanation,
                "other_event": other,
                "other_event_dict": other.to_dict(),
            }
        )
    return {
        "entities": [el.entity for el in ent_links],
        "connections": connections,
    }


def export_graph_payload(
    domain: str | None = None,
    cross_domain_only: bool = False,
    limit: int = 60,
) -> dict:
    """Export JSON graph payload for interactive visualization + hub entities & bridges."""
    events_q = Event.query.filter_by(status="active").order_by(Event.latest_score.desc())
    if domain and domain.upper() != "ALL":
        events_q = events_q.filter_by(primary_category=domain.upper())
    events = events_q.limit(limit).all()
    event_ids = {e.id for e in events}

    rels_q = EventRelation.query.order_by(EventRelation.strength.desc())
    if cross_domain_only:
        rels_q = rels_q.filter_by(is_cross_domain=True)
    all_rels = rels_q.all()

    filtered_rels = [
        r for r in all_rels if r.source_event_id in event_ids and r.target_event_id in event_ids
    ]

    # When cross_domain_only is active, include endpoints cleanly even if domain filtered
    if cross_domain_only:
        endpoint_ids = set()
        for r in filtered_rels:
            endpoint_ids.add(r.source_event_id)
            endpoint_ids.add(r.target_event_id)
        if endpoint_ids:
            events = [e for e in events if e.id in endpoint_ids]

    degree_counter: Counter[int] = Counter()
    for r in filtered_rels:
        degree_counter[r.source_event_id] += 1
        degree_counter[r.target_event_id] += 1

    nodes = [
        {
            "id": e.id,
            "title": e.title,
            "short_title": e.title[:38] + ("…" if len(e.title) > 38 else ""),
            "category": e.primary_category,
            "priority": e.priority,
            "score": round(e.latest_score, 1),
            "degree": degree_counter.get(e.id, 0),
        }
        for e in events
    ]
    edges = [
        {
            "id": r.id,
            "source": r.source_event_id,
            "target": r.target_event_id,
            "type": r.relation_type,
            "strength": round(r.strength, 3),
            "is_cross_domain": r.is_cross_domain,
            "explanation": r.explanation,
        }
        for r in filtered_rels
    ]

    cross_bridges = [
        r.to_dict() for r in EventRelation.query.filter_by(is_cross_domain=True)
        .order_by(EventRelation.strength.desc())
        .limit(12)
        .all()
    ]
    hub_entities = [
        ent.to_dict()
        for ent in Entity.query.order_by(Entity.mention_count.desc(), Entity.name.asc())
        .limit(15)
        .all()
    ]

    return {
        "nodes": nodes,
        "edges": edges,
        "cross_domain_bridges": cross_bridges,
        "hub_entities": hub_entities,
        "stats": {
            "node_count": len(nodes),
            "edge_count": len(edges),
            "bridge_count": EventRelation.query.filter_by(is_cross_domain=True).count(),
            "entity_count": Entity.query.count(),
        },
    }
