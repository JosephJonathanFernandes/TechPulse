"""Layer 4: Provider-abstracted AI technical explanation engine with strict validation."""

from __future__ import annotations

import json
import logging
import re
from abc import ABC, abstractmethod

import requests

from app.extensions import db
from app.models import AuditLog, Summary

logger = logging.getLogger("techpulse.intelligence.summarizer")

REQUIRED_STRING_FIELDS = [
    "what_happened",
    "what_is_new",
    "how_it_works",
    "why_it_matters",
    "limitations",
    "what_to_learn",
    "what_next",
    "missing_information",
]

REQUIRED_LIST_FIELDS = [
    "facts_from_sources",
    "interpretation_notes",
    "citations",
]

SUMMARY_PROMPT_TEMPLATE = """You are a technical research analyst. Analyze the supplied technology event and its sources.
Produce a JSON object with EXACTLY these keys:
- "what_happened": string (factual description)
- "what_is_new": string (actual engineering or research contribution)
- "how_it_works": string (underlying technical concept)
- "why_it_matters": string (practical implications)
- "limitations": string (unresolved problems and caveats)
- "what_to_learn": string (relevant CS concepts or technologies to study)
- "what_next": string (developments to monitor, clearly framed as analysis)
- "facts_from_sources": list of concise factual statements strictly supported by the supplied text
- "interpretation_notes": list of analytical interpretation points clearly labeled as analysis
- "missing_information": string (explicitly note what the supplied sources do not disclose)
- "citations": non-empty list of EXACT source URLs copied verbatim from the supplied sources

Rules:
- Use ONLY evidence from supplied sources.
- Never invent benchmarks, dates, CVSS scores, or claims.
- Distinguish established facts from interpretation.
- Every URL in "citations" MUST appear verbatim in the Allowed URLs list below.
- Avoid marketing language. Return ONLY valid JSON.

Event Title: {event_title}
Category: {category}
Verification Status: {verification_status}
Allowed URLs:
{allowed_urls}

Supplied Source Excerpts:
{source_excerpts}
"""


class LLMProvider(ABC):
    """Provider-independent interface for structured technical analysis."""

    model_name: str = "abstract"

    @abstractmethod
    def generate_structured_analysis(self, prompt: str, context: dict) -> str:
        """Return a JSON string matching the required summary schema."""
        raise NotImplementedError


class GeminiLLMProvider(LLMProvider):
    """Google Gemini REST API adapter."""

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash", timeout: int = 30) -> None:
        self.api_key = api_key
        self.model = model
        self.model_name = f"gemini:{model}"
        self.timeout = timeout

    def generate_structured_analysis(self, prompt: str, context: dict) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2,
            },
        }
        resp = requests.post(
            url,
            params={"key": self.api_key},
            json=payload,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini returned empty candidates list")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if not text:
            raise ValueError("Gemini returned empty content text")
        return text


class OpenAICompatibleProvider(LLMProvider):
    """OpenAI-compatible /v1/chat/completions JSON-mode adapter."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
        timeout: int = 30,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.model_name = f"openai:{model}"
        self.timeout = timeout

    def generate_structured_analysis(self, prompt: str, context: dict) -> str:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": "You are a rigorous technical research analyst returning strict JSON only.",
                },
                {"role": "user", "content": prompt},
            ],
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ValueError("OpenAI-compatible endpoint returned no choices")
        return (choices[0].get("message") or {}).get("content", "").strip()


class MockLLMProvider(LLMProvider):
    """Deterministic mock provider for automated tests."""

    def __init__(self, responses: list[str | Exception], model_name: str = "mock-analyst") -> None:
        self.responses = list(responses)
        self.call_count = 0
        self.model_name = model_name

    def generate_structured_analysis(self, prompt: str, context: dict) -> str:
        idx = min(self.call_count, len(self.responses) - 1)
        self.call_count += 1
        item = self.responses[idx]
        if isinstance(item, Exception):
            raise item
        return item


def build_llm_provider(config) -> LLMProvider | None:
    """Instantiate configured LLMProvider when AI_ENABLED is true and key is set."""
    if not config.get("AI_ENABLED"):
        return None
    api_key = (config.get("AI_API_KEY") or "").strip()
    if not api_key:
        return None
    provider = (config.get("AI_PROVIDER") or "gemini").strip().lower()
    model = (config.get("AI_MODEL") or "gemini-2.5-flash").strip()
    if provider == "gemini":
        return GeminiLLMProvider(api_key=api_key, model=model)
    if provider in {"openai", "openai_compatible"}:
        base_url = (config.get("AI_BASE_URL") or "https://api.openai.com/v1").strip()
        return OpenAICompatibleProvider(
            api_key=api_key, model=model, base_url=base_url
        )
    logger.warning("Unknown AI_PROVIDER=%s", provider)
    return None


def _extract_json_object(raw_text: str) -> dict:
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("LLM output must be a JSON object")
    return parsed


def validate_summary_payload(data: dict, allowed_urls: set[str]) -> tuple[bool, list[str]]:
    """Strictly validate summary schema and guarantee all citation URLs belong to supplied sources."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return False, ["Payload is not a JSON object"]

    for field_name in REQUIRED_STRING_FIELDS:
        val = data.get(field_name)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"Missing or empty string field: {field_name}")

    for field_name in REQUIRED_LIST_FIELDS:
        val = data.get(field_name)
        if not isinstance(val, list) or not all(isinstance(x, str) and x.strip() for x in val):
            errors.append(f"Field must be a list of non-empty strings: {field_name}")

    citations = data.get("citations")
    if isinstance(citations, list):
        if len(citations) == 0:
            errors.append("citations must contain at least one source URL")
        for cite in citations:
            if isinstance(cite, str) and cite.strip() not in allowed_urls:
                errors.append(f"Invalid or hallucinated citation URL not in sources: {cite}")

    return len(errors) == 0, errors


def build_summary_prompt(event) -> tuple[str, set[str]]:
    """Assemble grounded analysis prompt and exact allowed citation URL set."""
    articles = event.articles
    allowed_urls: set[str] = set()
    excerpts: list[str] = []

    for idx, art in enumerate(articles, start=1):
        src_url = art.url
        allowed_urls.add(src_url)
        if art.canonical_url:
            allowed_urls.add(art.canonical_url)
        source_name = art.source.name if art.source else "Unknown"
        pub = art.published_at.isoformat() if art.published_at else "Unknown date"
        excerpts.append(
            f"[Source {idx}] {source_name} ({pub})\n"
            f"Title: {art.title}\n"
            f"URL: {src_url}\n"
            f"Excerpt: {(art.content or art.description or '')[:1500]}"
        )

    allowed_list_text = "\n".join(f"- {u}" for u in sorted({a.url for a in articles}))
    prompt = SUMMARY_PROMPT_TEMPLATE.format(
        event_title=event.title,
        category=event.primary_category,
        verification_status=event.verification_status,
        allowed_urls=allowed_list_text,
        source_excerpts="\n\n".join(excerpts),
    )
    return prompt, allowed_urls


def generate_and_store_summary(
    event,
    provider: LLMProvider,
    max_attempts: int = 2,
) -> Summary | None:
    """Generate a validated, versioned Summary with retry-once and zero fabrication on failure."""
    articles = event.articles
    if not articles:
        return None

    prompt, allowed_urls = build_summary_prompt(event)
    context = {"event_id": event.id, "allowed_urls": sorted(allowed_urls)}

    last_error = ""
    for attempt in range(1, max_attempts + 1):
        try:
            raw_output = provider.generate_structured_analysis(prompt, context)
            parsed = _extract_json_object(raw_output)
            ok, errors = validate_summary_payload(parsed, allowed_urls)
            if not ok:
                raise ValueError("; ".join(errors))

            # Versioned persistence: never overwrite earlier versions
            latest = (
                Summary.query.filter_by(event_id=event.id)
                .order_by(Summary.version.desc())
                .first()
            )
            next_version = (latest.version + 1) if latest else 1

            summary = Summary(
                event_id=event.id,
                version=next_version,
                what_happened=parsed["what_happened"].strip(),
                what_is_new=parsed["what_is_new"].strip(),
                how_it_works=parsed["how_it_works"].strip(),
                technical_details=(
                    f"What is technically new: {parsed['what_is_new'].strip()}\n\n"
                    f"How it works: {parsed['how_it_works'].strip()}"
                ),
                significance=parsed["why_it_matters"].strip(),
                limitations=parsed["limitations"].strip(),
                what_to_learn=parsed["what_to_learn"].strip(),
                implications=parsed["what_next"].strip(),
                facts_json=json.dumps(parsed["facts_from_sources"]),
                interpretation_json=json.dumps(parsed["interpretation_notes"]),
                citations_json=json.dumps(parsed["citations"]),
                missing_info=parsed["missing_information"].strip(),
                model_name=provider.model_name,
            )
            db.session.add(summary)
            db.session.add(
                AuditLog(
                    action="summary_generated",
                    entity_type="event",
                    entity_id=event.id,
                    details=f"v{next_version} via {provider.model_name} (attempt {attempt})",
                )
            )
            db.session.commit()
            return summary
        except Exception as exc:
            db.session.rollback()
            last_error = str(exc)
            logger.warning(
                "Summary generation failed event_id=%s attempt=%d/%d error=%s",
                event.id,
                attempt,
                max_attempts,
                last_error,
            )

    # Record failure cleanly without fabricating any content
    db.session.add(
        AuditLog(
            action="summary_failed",
            entity_type="event",
            entity_id=event.id,
            details=f"Failed after {max_attempts} attempts via {provider.model_name}: {last_error[:500]}",
        )
    )
    db.session.commit()
    return None
