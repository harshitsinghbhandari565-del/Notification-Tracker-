# =============================================================================
# Polite synchronous HTTP fetcher (PROJECT_HANDOFF.md §6, §16 table, §17).
#
#  - browser-grade headers (Akamai/NTA resilience), timeouts, retries
#  - conditional GET (ETag / If-Modified-Since) for STAGE-1 change detection
#  - robots.txt courtesy check (never a hard failure)
#  - per-domain random polite delay, global concurrency cap
#  - optional HTTP_PROXY_URL / NTA_RELAY_URL relay (zero-code-change plug-in
#    for geo-fenced .gov.in portals on US GitHub Actions runners)
#  - optional curl_cffi browser impersonation when available on PyPI
#    (graceful fallback to requests when not installed)
# =============================================================================
from __future__ import annotations

import random
import time
import urllib.robotparser
from typing import Optional
from urllib.parse import urlparse

import requests

from .base import BaseFetcher, FetchResult

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36"
)

ROBOTS_TTL_SECONDS = 3600

# Official NTA JEE Main endpoints probed (in order) when the primary
# jeemain.nta.nic.in route returns HTTP 403 from a cloud runner.
NTA_FALLBACK_ENDPOINTS: list[str] = [
    "https://jeemain.nta.nic.in/",
    "https://jeemain.nta.nic.in/public-notices/",
    "https://exams.nta.ac.in/JEE/",
    "https://nta.ac.in/NoticeBoardArchive",
    "https://jeemain.nta.nic.in/wp-json/wp/v2/posts",
    "https://jeemain.nta.nic.in/feed/",
]


def _browser_headers(url: str) -> dict[str, str]:
    """Realistic browser headers (helps Akamai bot heuristics)."""
    host = (urlparse(url).hostname or "").lower()
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": ("text/html,application/xhtml+xml,application/xml;q=0.9,"
                   "image/avif,image/webp,*/*;q=0.8"),
        "Accept-Language": "en-IN,en;q=0.9,hi;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Upgrade-Insecure-Requests": "1",
        "Sec-CH-UA": '"Chromium";v="126", "Google Chrome";v="126", "Not-A.Brand";v="99"',
        "Sec-CH-UA-Mobile": "?0",
        "Sec-CH-UA-Platform": '"Windows"',
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
    }
    if "nta.nic.in" in host or "nta.ac.in" in host:
        headers["Referer"] = "https://jeemain.nta.nic.in/"
    return headers


class HTTPFetcher(BaseFetcher):
    name = "http"

    def __init__(self, timeout: float = 30.0, max_retries: int = 3,
                 backoff: float = 2.0, min_delay: float = 2.0,
                 max_delay: float = 4.5, max_concurrency: int = 3,
                 respect_robots: bool = True,
                 proxy_url: str | None = None,
                 relay_url: str | None = None) -> None:
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff
        self.min_delay = min_delay
        self.max_delay = max_delay
        self._active = 0
        self._max_concurrency = max_concurrency
        self._domain_last_hit: dict[str, float] = {}
        self._robots_cache: dict[str, tuple[float, Optional[bool]]] = {}
        self.respect_robots = respect_robots
        self.proxy_url = proxy_url or relay_url
        self.relay_url = relay_url
        self.session = requests.Session()
        self.session.headers.update(_browser_headers("https://example.invalid/"))
        if self.proxy_url:
            self.session.proxies.update({"http": self.proxy_url,
                                         "https": self.proxy_url})

    # -- politeness helpers ---------------------------------------------------
    def _domain(self, url: str) -> str:
        return (urlparse(url).hostname or "").lower()

    def _respect_robots(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        domain = self._domain(url)
        if not domain:
            return True
        cached = self._robots_cache.get(domain)
        if cached and (time.time() - cached[0]) < ROBOTS_TTL_SECONDS:
            return cached[1] if cached[1] is not None else True
        allowed: Optional[bool] = None
        try:
            rp = urllib.robotparser.RobotFileParser()
            rp.set_url(f"https://{domain}/robots.txt")
            rp.read()
            if rp.can_fetch(USER_AGENT, url):
                allowed = True
            else:
                allowed = False
        except Exception:
            allowed = True  # no/inaccessible robots → proceed politely
        self._robots_cache[domain] = (time.time(), allowed)
        return bool(allowed) if allowed is not None else True

    def _polite_delay(self, url: str) -> None:
        domain = self._domain(url)
        now = time.time()
        if domain in self._domain_last_hit:
            elapsed = now - self._domain_last_hit[domain]
            if elapsed < self.min_delay:
                delay = random.uniform(self.min_delay, self.max_delay)
                time.sleep(delay)
        else:
            time.sleep(random.uniform(0.2, 0.8))
        self._domain_last_hit[domain] = time.time()

    def _resolve_url(self, url: str) -> str:
        """Apply NTA_RELAY_URL prefix when configured (relay plug-in)."""
        if self.relay_url and ("nta.nic.in" in url or "nta.ac.in" in url):
            relay = self.relay_url.rstrip("/")
            # Relay is a prefix base (e.g. Cloudflare Worker URL).
            if relay and not relay.startswith("http://127") and "proxy" not in relay.lower():
                return f"{relay}/{url}"
        return url

    # -- fetch ----------------------------------------------------------------
    def fetch_conditional(self, url: str, etag: Optional[str] = None,
                          last_modified: Optional[str] = None, **kwargs) -> FetchResult:
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        return self._fetch(url, headers=headers, **kwargs)

    def fetch(self, url: str, **kwargs) -> FetchResult:
        return self._fetch(url, **kwargs)

    def _try_curl_cffi(self, url: str, headers: dict | None) -> FetchResult | None:
        """Browser-impersonation fetch via curl_cffi when installed."""
        try:
            from curl_cffi import requests as curl_requests  # type: ignore
        except Exception:
            return None
        try:
            merged = {**_browser_headers(url), **(headers or {})}
            resp = curl_requests.get(
                url, headers=merged, timeout=self.timeout,
                impersonate="chrome", allow_redirects=True,
                proxies=({"http": self.proxy_url, "https": self.proxy_url}
                         if self.proxy_url else None),
            )
            if resp.status_code == 200:
                return FetchResult(
                    ok=True, url=url, content=resp.content,
                    status_code=resp.status_code, final_url=str(resp.url),
                    content_type=resp.headers.get("Content-Type", ""),
                    headers=dict(resp.headers), elapsed_seconds=0.0)
            return FetchResult(ok=False, url=url, status_code=resp.status_code,
                               content=resp.content,
                               error=f"HTTP {resp.status_code} (curl_cffi)",
                               elapsed_seconds=0.0)
        except Exception as exc:
            return FetchResult(ok=False, url=url,
                               error=f"curl_cffi: {exc}", elapsed_seconds=0.0)

    def _fetch(self, url: str, headers: Optional[dict] = None,
               binary: bool = True) -> FetchResult:
        start = time.time()
        url = self._resolve_url(url)
        if not self._respect_robots(url):
            return FetchResult(ok=False, url=url, error="robots.txt disallows fetch",
                               elapsed_seconds=time.time() - start)
        self._polite_delay(url)
        merged_headers = {**_browser_headers(url), **(headers or {})}

        # Browser impersonation first for Akamai-fronted NTA hosts.
        if "nta.nic.in" in url or "nta.ac.in" in url:
            via_curl = self._try_curl_cffi(url, merged_headers)
            if via_curl is not None and via_curl.ok:
                return via_curl

        attempt = 0
        while True:
            attempt += 1
            try:
                resp = self.session.get(
                    url, headers=merged_headers, timeout=self.timeout,
                    allow_redirects=True,
                )
                elapsed = time.time() - start
                if resp.status_code == 304:
                    return FetchResult(ok=True, url=url, status_code=304,
                                       not_modified=True, elapsed_seconds=elapsed)
                if resp.status_code == 200:
                    return FetchResult(
                        ok=True, url=url, content=resp.content,
                        status_code=resp.status_code,
                        final_url=str(resp.url),
                        content_type=resp.headers.get("Content-Type", ""),
                        headers=dict(resp.headers),
                        elapsed_seconds=elapsed,
                    )
                # keep retrying on transient/rate-limit statuses
                if resp.status_code not in (429, 500, 502, 503, 504):
                    return FetchResult(
                        ok=False, url=url, status_code=resp.status_code,
                        content=resp.content, error=f"HTTP {resp.status_code}",
                        elapsed_seconds=elapsed,
                    )
                if attempt >= self.max_retries:
                    return FetchResult(
                        ok=False, url=url, status_code=resp.status_code,
                        error=f"HTTP {resp.status_code} after {attempt} attempts",
                        elapsed_seconds=elapsed,
                    )
            except requests.exceptions.RequestException as exc:
                elapsed = time.time() - start
                if attempt >= self.max_retries:
                    return FetchResult(ok=False, url=url,
                                       error=f"{type(exc).__name__}: {exc}",
                                       elapsed_seconds=elapsed)
            wait = self.backoff * (2 ** (attempt - 1))
            time.sleep(wait)
