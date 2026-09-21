# =============================================================================
# Playwright Chromium fetcher (PROJECT_HANDOFF.md §6 ADR-07, UNK-01/02).
#
# Only used for dynamic/captcha portals (ssc.gov.in, joinindianarmy.nic.in).
# The import is lazy and the fetcher degrades cleanly when Playwright/browser
# binaries are unavailable, so the deterministic pipeline keeps running.
# =============================================================================
from __future__ import annotations

from typing import Optional

from .base import BaseFetcher, FetchResult

USER_AGENT = (
    "DefenceCareerMonitor/1.0 (personal defence recruitment monitor; "
    "operated by end-user; contact via repository)"
)


class BrowserFetcher(BaseFetcher):
    name = "playwright"

    def __init__(self, headless: bool = True, timeout_ms: int = 30000) -> None:
        self.headless = headless
        self.timeout_ms = timeout_ms
        self._error: Optional[str] = None

    def _import_playwright(self):
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
            return sync_playwright
        except Exception as exc:  # pragma: no cover - environment dependent
            self._error = f"playwright unavailable: {exc}"
            return None

    def fetch(self, url: str, wait_selectors: Optional[list[str]] = None,
              **kwargs) -> FetchResult:
        pw = self._import_playwright()
        if pw is None:
            return FetchResult(ok=False, url=url, error=self._error or "playwright unavailable")
        try:
            with pw() as p:
                browser = p.chromium.launch(headless=self.headless)
                context = browser.new_context(user_agent=USER_AGENT)
                page = context.new_page()
                page.goto(url, timeout=self.timeout_ms, wait_until="domcontentloaded")
                for sel in wait_selectors or []:
                    try:
                        page.wait_for_selector(sel, timeout=5000)
                    except Exception:
                        pass
                html = page.content()
                browser.close()
                return FetchResult(ok=True, url=url, content=html.encode("utf-8"),
                                   status_code=200, final_url=page.url,
                                   content_type="text/html; charset=utf-8")
        except Exception as exc:
            return FetchResult(ok=False, url=url, error=f"playwright: {exc}")
