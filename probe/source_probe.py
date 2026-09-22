# =============================================================================
# TEMPORARY source-reachability probe (Agent 2 repair task, branch-only).
# Runs INSIDE GitHub Actions to test candidate official URLs using the
# repository's OWN HTTPFetcher + html_parser, so results reflect exactly what
# the production daily monitor would see. Never touches state/, never
# dispatches Telegram, never fabricates content. Results are written to
# probe/results/ and committed back to this branch only.
# =============================================================================
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.fetchers.browser_fetcher import BrowserFetcher  # noqa: E402
from src.fetchers.http_fetcher import HTTPFetcher  # noqa: E402
from src.parsers.html_parser import parse as html_parse  # noqa: E402

# (probe_id, url, keywords-that-prove-meaningful-content, method)
TARGETS = [
    ("SRC-01-www-http", "https://www.upsc.gov.in/examinations/active-exams",
     ["National Defence Academy", "Combined Defence Services", "Active Examinations"],
     "http"),
    ("SRC-01-www-browser", "https://www.upsc.gov.in/examinations/active-exams",
     ["National Defence Academy", "Combined Defence Services", "Active Examinations"],
     "browser"),
]


def probe_one(pid: str, url: str, keywords: list[str], method: str = "http") -> dict:
    if method == "browser":
        fetcher = BrowserFetcher(headless=True)
        result = fetcher.fetch(url)
    else:
        fetcher = HTTPFetcher(timeout=30.0, max_retries=2, backoff=2.0,
                              min_delay=1.0, max_delay=2.0)
        result = fetcher.fetch(url)
    out: dict = {"id": pid, "url": url, "method": method, "ok": bool(result.ok),
                 "status_code": result.status_code,
                 "final_url": result.final_url,
                 "error": result.error,
                 "content_bytes": len(result.content or b"")}
    if result.ok and result.content:
        page = html_parse(result.content, url=result.final_url or url)
        relevant = [l for l in page.links if l["is_relevant"]]
        kw_found = [k for k in keywords if k.lower() in (page.text or "").lower()]
        out.update({
            "page_title": page.title,
            "normalized_lines": len(page.normalized_lines),
            "links_total": len(page.links),
            "links_relevant": len(relevant),
            "keywords_found": kw_found,
            "keywords_expected": keywords,
            "meaningful": bool(kw_found) and len(relevant) >= 3,
            "sample_relevant_anchors": [l["anchor"][:120] for l in relevant[:8]],
        })
    else:
        out.update({"meaningful": False, "keywords_found": [],
                    "keywords_expected": keywords})
    return out


def main() -> int:
    results = [probe_one(*t) for t in TARGETS]
    stamp = datetime.now(timezone.utc).isoformat()
    outdir = Path(__file__).resolve().parent / "results"
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "probe_results.json").write_text(
        json.dumps({"probed_at_utc": stamp, "environment": "github-actions",
                    "results": results}, indent=2), encoding="utf-8")
    for r in results:
        print(f"[{r['id']}] ok={r['ok']} status={r.get('status_code')} "
              f"meaningful={r.get('meaningful')} error={r.get('error')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
