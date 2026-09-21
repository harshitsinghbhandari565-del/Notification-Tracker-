# =============================================================================
# Polite synchronous HTTP fetcher (PROJECT_HANDOFF.md §6, §16 table, §17).
#
#  - descriptive User-Agent, timeouts, retries with exponential backoff
#  - conditional GET (ETag / If-Modified-Since) for STAGE-1 change detection
#  - robots.txt courtesy check (never a hard failure — gov portals sometimes
#    omit robots entirely)
#  - per-domain random polite delay, global concurrency cap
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
    "DefenceCareerMonitor/1.0 (personal defence recruitment monitor; "
    "+https://github.com owned by end-user; contact via repository)"
)

ROBOTS_TTL_SECONDS = 3600


class HTTPFetcher(BaseFetcher):
    name = "http"

    def __init__(self, timeout: float = 30.0, max_retries: int = 3,
                 backoff: float = 2.0, min_delay: float = 2.0,
                 max_delay: float = 4.5, max_concurrency: int = 3,
                 respect_robots: bool = True) -> None:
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
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/pdf,*/*;q=0.8",
            "Accept-Language": "en-IN,en;q=0.8",
        })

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

    def _fetch(self, url: str, headers: Optional[dict] = None,
               binary: bool = True) -> FetchResult:
        start = time.time()
        if not self._respect_robots(url):
            return FetchResult(ok=False, url=url, error="robots.txt disallows fetch",
                               elapsed_seconds=time.time() - start)
        self._polite_delay(url)

        attempt = 0
        while True:
            attempt += 1
            try:
                resp = self.session.get(
                    url, headers=headers, timeout=self.timeout,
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
