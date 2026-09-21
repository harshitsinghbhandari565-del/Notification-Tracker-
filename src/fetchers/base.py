# =============================================================================
# Fetcher abstractions (PROJECT_HANDOFF.md §6, task §9).
# =============================================================================
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class FetchResult:
    ok: bool
    url: str
    content: bytes = b""
    status_code: Optional[int] = None
    final_url: Optional[str] = None
    content_type: str = ""
    error: Optional[str] = None
    elapsed_seconds: float = 0.0
    not_modified: bool = False
    from_cache: bool = False
    headers: dict = field(default_factory=dict)


class BaseFetcher(ABC):
    name: str = "base"

    @abstractmethod
    def fetch(self, url: str, **kwargs) -> FetchResult:
        """Fetch a URL, returning a FetchResult. Never raises for HTTP-level
        failures — failures are captured in FetchResult.error."""
        raise NotImplementedError

    def fetch_conditional(self, url: str, etag: Optional[str] = None,
                          last_modified: Optional[str] = None, **kwargs) -> FetchResult:
        """Stage-1 transport check with conditional headers (default: plain fetch)."""
        return self.fetch(url, **kwargs)
