"""Base source adapter contract, canonicalization, HTML cleanup, and polite HTTP client."""

from __future__ import annotations

import logging
import re
import time
from abc import ABC, abstractmethod
from calendar import timegm
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger("techpulse.collectors")

TRACKING_QUERY_PARAMS = {
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
    "source",
    "spm",
    "igshid",
    "mkt_tok",
}


@dataclass
class RawArticle:
    """Normalized article DTO produced by any SourceAdapter."""

    title: str
    url: str
    canonical_url: str
    description: str = ""
    content: str = ""
    published_at: datetime | None = None
    source_id: int | None = None
    metadata: dict = field(default_factory=dict)


def canonicalize_url(url: str) -> str:
    """Normalize a URL by removing fragments, tracking query parameters, and trailing slash."""
    if not url:
        return ""
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    if netloc.endswith(":80") and scheme == "http":
        netloc = netloc[:-3]
    elif netloc.endswith(":443") and scheme == "https":
        netloc = netloc[:-4]

    filtered_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_QUERY_PARAMS
    ]
    filtered_params.sort(key=lambda item: (item[0], item[1]))
    query = urlencode(filtered_params)

    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if path != "/" and path.endswith("/"):
        path = path[:-1]

    return urlunparse((scheme, netloc, path, "", query, ""))


def strip_html(raw_html: str | None) -> str:
    """Clean HTML markup into normalized plain text."""
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator=" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def parse_timestamp_utc(value) -> datetime | None:
    """Parse common RSS, ISO-8601, RFC-2822, or struct_time dates into UTC datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    if isinstance(value, time.struct_time):
        return datetime.fromtimestamp(timegm(value), tz=timezone.utc)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            iso_text = text.replace("Z", "+00:00")
            dt = datetime.fromisoformat(iso_text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except ValueError:
            pass
        try:
            dt = parsedate_to_datetime(text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            pass
        try:
            return datetime.strptime(text[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


class PoliteHttpClient:
    """HTTP client enforcing timeouts, transparent User-Agent, rate limits, and robots.txt."""

    def __init__(
        self,
        user_agent: str = "TechPulse/1.0",
        timeout: int = 15,
        respect_robots: bool = True,
        min_interval_seconds: float = 0.5,
        session: requests.Session | None = None,
    ) -> None:
        self.user_agent = user_agent
        self.timeout = timeout
        self.respect_robots = respect_robots
        self.min_interval_seconds = min_interval_seconds
        self.session = session or requests.Session()
        self._robots_cache: dict[str, RobotFileParser | None] = {}
        self._last_host_hit: dict[str, float] = {}

    def _allowed_by_robots(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in self._robots_cache:
            rp = RobotFileParser()
            robots_url = f"{base}/robots.txt"
            try:
                resp = self.session.get(
                    robots_url,
                    headers={"User-Agent": self.user_agent},
                    timeout=min(self.timeout, 5),
                )
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                    self._robots_cache[base] = rp
                else:
                    self._robots_cache[base] = None
            except Exception:
                self._robots_cache[base] = None
        rp = self._robots_cache.get(base)
        if rp is None:
            return True
        return rp.can_fetch(self.user_agent, url)

    def _throttle(self, url: str) -> None:
        host = urlparse(url).netloc.lower()
        now = time.monotonic()
        last = self._last_host_hit.get(host)
        if last is not None:
            delta = now - last
            if delta < self.min_interval_seconds:
                time.sleep(self.min_interval_seconds - delta)
        self._last_host_hit[host] = time.monotonic()

    def get(
        self, url: str, headers: dict | None = None, params: dict | None = None
    ) -> requests.Response:
        if not self._allowed_by_robots(url):
            raise PermissionError(f"Blocked by robots.txt policy: {url}")
        self._throttle(url)
        req_headers = {"User-Agent": self.user_agent}
        if headers:
            req_headers.update(headers)
        return self.session.get(
            url, headers=req_headers, params=params, timeout=self.timeout
        )


class SourceAdapter(ABC):
    """Abstract adapter interface implemented by RSS and API collectors."""

    def __init__(self, http_client: PoliteHttpClient | None = None) -> None:
        self.http_client = http_client or PoliteHttpClient()

    @abstractmethod
    def fetch(self, source) -> list[RawArticle]:
        """Retrieve and normalize articles from a configured Source record."""
        raise NotImplementedError


FEED_MIME_TYPES = {
    "application/rss+xml",
    "application/atom+xml",
    "application/feed+json",
    "application/xml",
    "text/xml",
}


def discover_feeds_from_html(html_text: str, base_url: str) -> list[dict]:
    """Extract RSS/Atom/JSON feed <link rel='alternate'> candidates from an HTML page."""
    from urllib.parse import urljoin

    soup = BeautifulSoup(html_text or "", "html.parser")
    candidates: list[dict] = []
    seen: set[str] = set()
    for link in soup.find_all("link"):
        rels = [r.lower() for r in (link.get("rel") or [])]
        mime = (link.get("type") or "").split(";")[0].strip().lower()
        href = (link.get("href") or "").strip()
        if "alternate" in rels and mime in FEED_MIME_TYPES and href:
            full_url = urljoin(base_url, href)
            if full_url not in seen:
                seen.add(full_url)
                adapter_type = "api" if "json" in mime else "rss"
                candidates.append(
                    {
                        "feed_url": full_url,
                        "title": (link.get("title") or mime).strip(),
                        "type": mime,
                        "adapter_type": adapter_type,
                    }
                )
    return candidates


def discover_feed_url(
    homepage_url: str, http_client: PoliteHttpClient | None = None
) -> list[dict]:
    """Fetch a site's homepage politely and return discovered RSS/Atom/JSON feed candidates."""
    client = http_client or PoliteHttpClient(timeout=10)
    resp = client.get(homepage_url)
    resp.raise_for_status()
    return discover_feeds_from_html(resp.text, resp.url or homepage_url)
