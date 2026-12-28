"""V2 Research-Paper Citation & Impact Analyzer (opt-in OpenAlex / Semantic Scholar)."""

from __future__ import annotations

import json
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import requests

from app.extensions import db, ensure_utc, utcnow
from app.models import Event, ResearchPaper

logger = logging.getLogger("techpulse.intelligence.citations")

ARXIV_URL_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5}(?:v\d+)?)", re.I)
ARXIV_ID_RE = re.compile(r"\barXiv[:\s]+(\d{4}\.\d{4,5}(?:v\d+)?)\b", re.I)
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Z0-9]+)\b", re.I)
GITHUB_RE = re.compile(r"https?://github\.com/[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+", re.I)
CVE_RE = re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.I)

STUDY_CONCEPT_MAP = [
    ("KV-Cache Quantization", re.compile(r"\bkv[- ]cache|quantization\b", re.I)),
    ("Transformer Architecture", re.compile(r"\btransformers?|attention\b", re.I)),
    ("Sparse Mixture-of-Experts", re.compile(r"\bmixture[- ]of[- ]experts|\bmoe\b", re.I)),
    ("Quantum Error Correction", re.compile(r"\bquantum error correction|surface code|ldpc\b", re.I)),
    ("Logical Qubit Scaling", re.compile(r"\blogical qubits?|below[- ]threshold\b", re.I)),
    ("Formal Verification", re.compile(r"\bformal verification|capability tokens?\b", re.I)),
    ("Agent Security & Sandboxing", re.compile(r"\bprompt injection|sandbox|ai agents?\b", re.I)),
    ("Distributed Consensus", re.compile(r"\braft|paxos|consensus|fault[- ]injection\b", re.I)),
    ("Post-Quantum Cryptography", re.compile(r"\bml-?kem|ml-?dsa|lattice[- ]based|post[- ]quantum\b", re.I)),
    ("Kernel & eBPF Systems", re.compile(r"\bebpf|linux kernel|zero[- ]copy\b", re.I)),
    ("Silicon Photonics", re.compile(r"\boptical chiplet|silicon photonics|2nm\b", re.I)),
    ("Speculative Decoding", re.compile(r"\bspeculative decoding\b", re.I)),
    ("Low-Rank Adaptation (LoRA)", re.compile(r"\blow[- ]rank adaptation|\blora\b", re.I)),
]


@dataclass
class CitationSnapshot:
    citation_count: int = 0
    influential_citation_count: int = 0
    authors: list[str] = field(default_factory=list)
    venue: str = ""
    doi: str | None = None
    references: list[str] = field(default_factory=list)


class CitationMetadataProvider(ABC):
    """Abstract provider for opt-in academic citation enrichment."""

    @abstractmethod
    def lookup(self, arxiv_id: str | None, doi: str | None, title: str) -> CitationSnapshot | None:
        raise NotImplementedError


class OpenAlexCitationProvider(CitationMetadataProvider):
    """Free OpenAlex API adapter (no API key required)."""

    BASE_URL = "https://api.openalex.org/works"

    def __init__(self, timeout: int = 12, session: requests.Session | None = None) -> None:
        self.timeout = timeout
        self.session = session or requests.Session()

    def lookup(self, arxiv_id: str | None, doi: str | None, title: str) -> CitationSnapshot | None:
        if doi:
            url = f"{self.BASE_URL}/https://doi.org/{doi}"
            resp = self.session.get(url, timeout=self.timeout)
        else:
            resp = self.session.get(
                self.BASE_URL,
                params={"search": title[:160], "per-page": "1"},
                timeout=self.timeout,
            )
        if resp.status_code != 200:
            return None
        data = resp.json()
        work = data if doi else ((data.get("results") or [None])[0])
        if not work:
            return None

        authors = [
            (a.get("author") or {}).get("display_name", "")
            for a in (work.get("authorships") or [])[:8]
            if (a.get("author") or {}).get("display_name")
        ]
        primary_loc = work.get("primary_location") or {}
        venue = ((primary_loc.get("source") or {}).get("display_name")) or ""
        found_doi = (work.get("doi") or "").replace("https://doi.org/", "") or doi
        refs = [str(r) for r in (work.get("referenced_works") or [])[:10]]
        return CitationSnapshot(
            citation_count=int(work.get("cited_by_count") or 0),
            influential_citation_count=0,
            authors=authors,
            venue=venue,
            doi=found_doi,
            references=refs,
        )


class SemanticScholarCitationProvider(CitationMetadataProvider):
    """Semantic Scholar Graph API adapter."""

    BASE_URL = "https://api.semanticscholar.org/graph/v1/paper"
    FIELDS = "title,authors,venue,citationCount,influentialCitationCount,externalIds,references"

    def __init__(self, timeout: int = 12, session: requests.Session | None = None) -> None:
        self.timeout = timeout
        self.session = session or requests.Session()

    def lookup(self, arxiv_id: str | None, doi: str | None, title: str) -> CitationSnapshot | None:
        if arxiv_id:
            clean_id = re.sub(r"v\d+$", "", arxiv_id)
            resp = self.session.get(
                f"{self.BASE_URL}/ARXIV:{clean_id}",
                params={"fields": self.FIELDS},
                timeout=self.timeout,
            )
        elif doi:
            resp = self.session.get(
                f"{self.BASE_URL}/DOI:{doi}",
                params={"fields": self.FIELDS},
                timeout=self.timeout,
            )
        else:
            return None

        if resp.status_code != 200:
            return None
        data = resp.json()
        authors = [a.get("name", "") for a in (data.get("authors") or [])[:8] if a.get("name")]
        ext = data.get("externalIds") or {}
        refs = [
            r.get("title", "") for r in (data.get("references") or [])[:10] if r.get("title")
        ]
        return CitationSnapshot(
            citation_count=int(data.get("citationCount") or 0),
            influential_citation_count=int(data.get("influentialCitationCount") or 0),
            authors=authors,
            venue=data.get("venue") or "",
            doi=ext.get("DOI") or doi,
            references=refs,
        )


def build_citation_provider(config) -> CitationMetadataProvider | None:
    if not config.get("CITATION_ENRICHMENT_ENABLED"):
        return None
    name = (config.get("CITATION_PROVIDER") or "openalex").strip().lower()
    if name == "semantic_scholar":
        return SemanticScholarCitationProvider()
    return OpenAlexCitationProvider()


def is_research_event(event: Event) -> bool:
    if "RESEARCH_PAPER" in event.secondary_tags:
        return True
    for art in event.articles:
        if art.metadata_dict.get("is_research_paper"):
            return True
        if "arxiv.org" in (art.url or "").lower():
            return True
        if art.source and ("arxiv" in art.source.name.lower() or "research" in art.source.name.lower() or "acm" in art.source.name.lower()):
            return True
    return False


def extract_concepts(text: str) -> list[str]:
    concepts = [label for label, pat in STUDY_CONCEPT_MAP if pat.search(text or "")]
    return concepts[:6]


def compute_paper_impact_score(
    event: Event,
    citation_count: int | None = 0,
    influential_count: int | None = 0,
    has_github: bool = False,
) -> float:
    score_rec = event.latest_score_record
    tech = score_rec.technical_significance if score_rec else 55.0
    nov = score_rec.novelty if score_rec else 55.0
    cites = int(citation_count or 0)
    infl = int(influential_count or 0)
    base = 0.45 * tech + 0.30 * nov + (8.0 if has_github else 0.0)
    cite_boost = min(22.0, (cites ** 0.5) * 2.2 + infl * 1.5)
    return round(min(100.0, base + cite_boost), 1)


def analyze_event_paper(event: Event) -> ResearchPaper | None:
    """Create or update a ResearchPaper record for research-oriented events."""
    if not is_research_event(event):
        return None

    primary_art = event.articles[0] if event.articles else None
    text = f"{event.title} {event.description or ''}"
    for art in event.articles[:3]:
        text += f" {art.url} {art.content or ''} {art.description or ''}"

    arxiv_match = ARXIV_URL_RE.search(text) or ARXIV_ID_RE.search(text)
    arxiv_id = arxiv_match.group(1) if arxiv_match else None
    doi_match = DOI_RE.search(text)
    doi = doi_match.group(1) if doi_match else None
    gh_match = GITHUB_RE.search(text)
    github_url = gh_match.group(0).rstrip(".,)") if gh_match else None
    concepts = extract_concepts(text)
    refs = sorted(set(CVE_RE.findall(text)))

    authors: list[str] = []
    if primary_art:
        author_raw = primary_art.metadata_dict.get("author")
        if author_raw:
            authors = [a.strip() for a in str(author_raw).split(",") if a.strip()][:8]

    venue = primary_art.source.name if (primary_art and primary_art.source) else "Research"

    paper = ResearchPaper.query.filter_by(event_id=event.id).first()
    if not paper:
        paper = ResearchPaper(
            event_id=event.id,
            article_id=primary_art.id if primary_art else None,
            arxiv_id=arxiv_id,
            doi=doi,
            title=event.title[:500],
            authors_json=json.dumps(authors),
            venue=venue[:200],
            github_url=github_url,
            citation_count=0,
            influential_citation_count=0,
            citation_velocity=0.0,
            references_json=json.dumps(refs),
            concepts_json=json.dumps(concepts),
        )
        db.session.add(paper)
    else:
        paper.arxiv_id = paper.arxiv_id or arxiv_id
        paper.doi = paper.doi or doi
        paper.github_url = paper.github_url or github_url
        if not paper.concepts and concepts:
            paper.concepts_json = json.dumps(concepts)
        if not paper.authors and authors:
            paper.authors_json = json.dumps(authors)

    paper.impact_score = compute_paper_impact_score(
        event,
        citation_count=paper.citation_count,
        influential_count=paper.influential_citation_count,
        has_github=bool(paper.github_url),
    )
    db.session.commit()
    return paper


def enrich_paper_citations(
    paper: ResearchPaper,
    provider: CitationMetadataProvider,
) -> tuple[bool, str]:
    """Fetch external citation counts & compute citation velocity (citations/month)."""
    try:
        snap = provider.lookup(paper.arxiv_id, paper.doi, paper.title)
        if not snap:
            return False, "No matching publication found in citation provider"

        paper.citation_count = max(paper.citation_count, snap.citation_count)
        paper.influential_citation_count = max(
            paper.influential_citation_count, snap.influential_citation_count
        )
        if snap.authors:
            paper.authors_json = json.dumps(snap.authors)
        if snap.venue:
            paper.venue = snap.venue[:200]
        if snap.doi:
            paper.doi = snap.doi
        if snap.references:
            paper.references_json = json.dumps(snap.references)

        # Calculate citation velocity (citations per 30 days since first_seen_at)
        now = utcnow()
        pub_dt = ensure_utc(paper.event.first_seen_at) if paper.event else now
        age_months = max(0.25, (now - pub_dt).total_seconds() / (86400.0 * 30.0))
        paper.citation_velocity = round(paper.citation_count / age_months, 2)
        paper.last_enriched_at = now
        if paper.event:
            paper.impact_score = compute_paper_impact_score(
                paper.event,
                citation_count=paper.citation_count,
                influential_count=paper.influential_citation_count,
                has_github=bool(paper.github_url),
            )
        db.session.commit()
        return True, f"Updated: {paper.citation_count} citations ({paper.citation_velocity}/mo)"
    except Exception as exc:
        db.session.rollback()
        logger.warning("Citation enrichment failed for paper id=%s: %s", paper.id, exc)
        return False, str(exc)[:300]


def analyze_all_research_events() -> dict[str, int]:
    events = Event.query.filter_by(status="active").all()
    count = 0
    for ev in events:
        if analyze_event_paper(ev) is not None:
            count += 1
    return {"papers_indexed": count}
