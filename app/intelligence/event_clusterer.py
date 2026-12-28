"""Layer 2: Event clustering via TF-IDF cosine similarity, time window, and false-merge guards."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from datetime import timedelta

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.extensions import ensure_utc, utcnow

CVE_PATTERN = re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.I)

# High-frequency generic tech words that MUST NOT justify merging two distinct stories
GENERIC_STOP_TOKENS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "into", "over", "after", "about", "more",
    "new", "news", "report", "reports", "today", "says", "said", "will", "can",
    "could", "may", "also", "its", "their", "our", "your", "out", "now", "how",
    "why", "what", "when", "who", "all", "one", "two", "first", "major", "using",
    "used", "use", "based", "data", "system", "systems", "model", "models",
    "technology", "tech", "company", "companies", "research", "researchers",
    "security", "cyber", "cybersecurity", "attack", "attacks", "vulnerability",
    "vulnerabilities", "quantum", "computing", "computer", "computers", "chip",
    "chips", "software", "platform", "service", "update", "updates", "release",
    "releases", "released", "announces", "announced", "launches", "launched",
    "introduces", "introduced", "unveils", "unveiled", "ai", "ml", "llm", "llms",
    "open", "source", "blog", "paper", "study", "google", "microsoft", "openai",
    "ibm", "nvidia", "meta", "amazon", "apple", "deepmind", "arxiv", "cisa",
    "nist", "critical", "high", "severity", "issue", "issues", "flaw", "flaws",
    "bug", "bugs", "patch", "patches", "fix", "fixes", "industry", "enterprise",
    "cloud", "network", "users", "developers", "team", "work", "performance",
    "results", "next", "generation", "latest", "global", "market", "million",
    "billion", "percent", "show", "shows", "found", "make", "makes", "makes",
}


def extract_cves(text: str) -> set[str]:
    return {m.upper() for m in CVE_PATTERN.findall(text or "")}


def extract_distinguishing_tokens(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9][a-z0-9.\-]{1,}", (text or "").lower())
    return {
        t.strip(".-")
        for t in tokens
        if len(t.strip(".-")) >= 3 and t.strip(".-") not in GENERIC_STOP_TOKENS
    }


def _weighted_text(title: str, description: str) -> str:
    # Weight title 2x so event headlines dominate similarity rather than boilerplate descriptions
    return f"{title} {title} {description or ''}".strip()


class SimilarityBackend(ABC):
    """Abstract interface allowing drop-in swap from TF-IDF to sentence embeddings later."""

    @abstractmethod
    def score_one_to_many(self, query_text: str, candidate_texts: list[str]) -> list[float]:
        raise NotImplementedError


class TfidfSimilarityBackend(SimilarityBackend):
    """CPU-friendly TF-IDF (unigrams + bigrams) cosine similarity backend."""

    def score_one_to_many(self, query_text: str, candidate_texts: list[str]) -> list[float]:
        if not candidate_texts:
            return []
        corpus = [query_text] + candidate_texts
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            stop_words="english",
            sublinear_tf=True,
            min_df=1,
            token_pattern=r"(?u)\b[a-zA-Z0-9][a-zA-Z0-9.\-]+\b",
        )
        try:
            matrix = vectorizer.fit_transform(corpus)
        except ValueError:
            return [0.0] * len(candidate_texts)
        sims = cosine_similarity(matrix[0:1], matrix[1:])[0]
        return [float(s) for s in sims]


class LsaSimilarityBackend(SimilarityBackend):
    """CPU-only Latent Semantic Analysis (TF-IDF + TruncatedSVD) similarity backend."""

    def __init__(self, n_components: int = 32) -> None:
        self.n_components = n_components

    def score_one_to_many(self, query_text: str, candidate_texts: list[str]) -> list[float]:
        if not candidate_texts:
            return []
        corpus = [query_text] + candidate_texts
        if len(corpus) < 6:
            return TfidfSimilarityBackend().score_one_to_many(query_text, candidate_texts)

        from sklearn.decomposition import TruncatedSVD
        from sklearn.preprocessing import normalize

        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            stop_words="english",
            sublinear_tf=True,
            min_df=1,
            token_pattern=r"(?u)\b[a-zA-Z0-9][a-zA-Z0-9.\-]+\b",
        )
        try:
            tfidf = vectorizer.fit_transform(corpus)
            max_comp = min(self.n_components, tfidf.shape[0] - 1, tfidf.shape[1] - 1)
            if max_comp < 2:
                return TfidfSimilarityBackend().score_one_to_many(
                    query_text, candidate_texts
                )
            svd = TruncatedSVD(n_components=max_comp, random_state=42)
            reduced = normalize(svd.fit_transform(tfidf))
            sims = cosine_similarity(reduced[0:1], reduced[1:])[0]
            # Clamp negative SVD projections into [0, 1]
            return [float(max(0.0, s)) for s in sims]
        except ValueError:
            return TfidfSimilarityBackend().score_one_to_many(query_text, candidate_texts)


class EmbeddingSimilarityBackend(SimilarityBackend):
    """Optional interface for Sentence Transformers embeddings (requires optional dependency)."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "sentence-transformers is not installed. Use TfidfSimilarityBackend or LsaSimilarityBackend for CPU-only operation."
            ) from exc
        self._model = SentenceTransformer(model_name)

    def score_one_to_many(self, query_text: str, candidate_texts: list[str]) -> list[float]:
        if not candidate_texts:
            return []
        vecs = self._model.encode([query_text] + candidate_texts, normalize_embeddings=True)
        sims = cosine_similarity(vecs[0:1], vecs[1:])[0]
        return [float(max(0.0, s)) for s in sims]


class EventClusterer:
    """Matches incoming articles to active events or signals creation of a new event."""

    def __init__(
        self,
        backend: SimilarityBackend | None = None,
        similarity_threshold: float = 0.38,
        time_window_hours: int = 72,
    ) -> None:
        self.backend = backend or TfidfSimilarityBackend()
        self.similarity_threshold = similarity_threshold
        self.time_window_hours = time_window_hours

    def find_matching_event(
        self,
        article_title: str,
        article_description: str,
        article_published_at,
        article_categories: list[str],
        candidate_events: list,
    ) -> tuple[object | None, float]:
        """Return (best_matching_event, similarity_score) or (None, 0.0)."""
        if not candidate_events:
            return None, 0.0

        pub_dt = ensure_utc(article_published_at) or utcnow()
        window = timedelta(hours=self.time_window_hours)

        eligible_events = []
        for ev in candidate_events:
            if getattr(ev, "status", "active") != "active":
                continue
            ev_dt = ensure_utc(getattr(ev, "last_seen_at", None)) or pub_dt
            if abs((pub_dt - ev_dt).total_seconds()) > window.total_seconds():
                continue
            eligible_events.append(ev)

        if not eligible_events:
            return None, 0.0

        article_full = f"{article_title} {article_description}"
        article_cves = extract_cves(article_full)
        article_tokens = extract_distinguishing_tokens(article_title)
        article_all_tokens = extract_distinguishing_tokens(article_full)
        article_cat_set = {c.upper() for c in article_categories}

        # 1. Exact CVE identifier match inside the time window is high-confidence same event
        if article_cves:
            best_cve_event = None
            best_cve_overlap = 0
            for ev in eligible_events:
                ev_text = f"{ev.title} {ev.description or ''}"
                for linked in getattr(ev, "articles", []):
                    ev_text += f" {linked.title}"
                ev_cves = extract_cves(ev_text)
                overlap = len(article_cves & ev_cves)
                if overlap > best_cve_overlap:
                    best_cve_overlap = overlap
                    best_cve_event = ev
            if best_cve_event is not None:
                return best_cve_event, 0.96

        # 2. TF-IDF cosine similarity + category compatibility + distinguishing-token guard
        query_text = _weighted_text(article_title, article_description)
        candidate_texts = [
            _weighted_text(ev.title, ev.description or "") for ev in eligible_events
        ]
        scores = self.backend.score_one_to_many(query_text, candidate_texts)

        best_event = None
        best_score = 0.0

        for ev, sim_score in zip(eligible_events, scores):
            if sim_score < self.similarity_threshold:
                continue

            # Prevent merging two completely different CVE advisories!
            ev_text_full = f"{ev.title} {ev.description or ''}"
            ev_cves = extract_cves(ev_text_full)
            if article_cves and ev_cves and not (article_cves & ev_cves):
                continue

            # Category compatibility check
            ev_cats = {c.upper() for c in getattr(ev, "categories", [ev.primary_category])}
            if article_cat_set and ev_cats and not (article_cat_set & ev_cats):
                continue

            # Distinguishing-token overlap safeguard against generic buzzword merges
            ev_title_tokens = extract_distinguishing_tokens(ev.title)
            ev_all_tokens = extract_distinguishing_tokens(ev_text_full)
            shared_title = article_tokens & ev_title_tokens
            shared_all = article_all_tokens & ev_all_tokens

            if len(shared_title) < 2 and len(shared_all) < 3:
                continue

            if sim_score > best_score:
                best_score = sim_score
                best_event = ev

        if best_event is not None:
            return best_event, round(best_score, 4)
        return None, 0.0
