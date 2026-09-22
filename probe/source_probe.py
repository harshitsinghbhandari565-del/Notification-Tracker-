# =============================================================================
# TEMPORARY probe — exams.nta.ac.in Playwright rendering test (approved scope).
# Branch-only, read-only investigation. Uses the repository's OWN
# BrowserFetcher (Playwright Chromium, honest UA, no stealth/evasion) and the
# repository's OWN html_parser, so results reflect exactly what production
# would see. Compares plain-HTTP vs rendered DOM to establish whether
# JavaScript rendering exposes monitorable NTA content.
# No source activation. No production config changes. No arbitrary link
# following — only same-page DOM inspection; link classification is done by
# hostname string matching against official NTA/S3WaaS domains.
# =============================================================================
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.fetchers.browser_fetcher import BrowserFetcher  # noqa: E402
from src.fetchers.http_fetcher import HTTPFetcher  # noqa: E402
from src.parsers.html_parser import (  # noqa: E402
    extract_table_records,
    parse as html_parse,
)

URL = "https://exams.nta.ac.in/"

OFFICIAL_HOST_SUFFIXES = (
    "nta.ac.in", "nta.nic.in", "s3waas.gov.in",
)

# crude current-ness signal: mentions of recent months/years in rendered text
CURRENT_YEAR_PAT = re.compile(r"\b(2026|2027)\b")
STALE_YEAR_PAT = re.compile(r"\b(2024|2025)\b")


def analyse(content: bytes | None, final_url: str, label: str) -> dict:
    if not content:
        return {"label": label, "usable": False, "reason": "no content"}
    page = html_parse(content, url=final_url or URL)
    text = page.text or ""
    links = page.links
    official = [l for l in links
                if (urlparse(l["url"]).hostname or "").endswith(OFFICIAL_HOST_SUFFIXES)]
    pdfs = [l for l in links if l["is_pdf"]]
    s3waas_pdfs = [l for l in pdfs
                   if "s3waas.gov.in" in (urlparse(l["url"]).hostname or "")]
    jee_links = [l for l in links if "jee" in l["url"].lower()
                 or "jee" in l["anchor"].lower()]
    relevant = [l for l in links if l["is_relevant"]]
    try:
        table_records = extract_table_records(page.raw_html, url=final_url or URL)
    except Exception:
        table_records = []
    cur_years = sorted(set(CURRENT_YEAR_PAT.findall(text)))
    old_years = sorted(set(STALE_YEAR_PAT.findall(text)))
    return {
        "label": label,
        "page_title": page.title[:150],
        "text_chars": len(text),
        "normalized_lines": len(page.normalized_lines),
        "links_total": len(links),
        "links_relevant": len(relevant),
        "links_official_nta_s3waas": len(official),
        "links_jee": len(jee_links),
        "links_pdf": len(pdfs),
        "links_s3waas_pdf": len(s3waas_pdfs),
        "table_records": len(table_records),
        "table_sample": [str(t.get("title", ""))[:100] for t in table_records[:5]],
        "sample_official_links": [
            {"anchor": l["anchor"][:90], "url": l["url"][:140]}
            for l in official[:12]],
        "sample_jee_links": [
            {"anchor": l["anchor"][:90], "url": l["url"][:140]}
            for l in jee_links[:8]],
        "years_current_mentioned": cur_years,
        "years_prior_mentioned": old_years,
        "usable": bool(official) and (len(relevant) >= 3 or len(table_records) >= 1
                                      or len(jee_links) >= 1),
    }


def main() -> int:
    out: dict = {"probe": "exams.nta.ac.in playwright vs http",
                 "probed_at_utc": datetime.now(timezone.utc).isoformat(),
                 "environment": "github-actions", "url": URL}

    # 1) plain HTTP baseline (repo fetcher)
    http = HTTPFetcher(timeout=30.0, max_retries=2, backoff=2.0,
                       min_delay=1.0, max_delay=2.0)
    r_http = http.fetch(URL)
    out["http"] = {
        "ok": bool(r_http.ok), "status": r_http.status_code,
        "final_url": r_http.final_url, "bytes": len(r_http.content or b""),
        "error": r_http.error,
    }
    if r_http.ok and r_http.content:
        out["http"]["analysis"] = analyse(r_http.content,
                                          r_http.final_url or URL, "http")

    # 2) rendered DOM via the repo's existing BrowserFetcher (honest UA).
    #    wait_selectors gives the SPA time to paint list content if any.
    browser = BrowserFetcher(headless=True, timeout_ms=45000)
    r_pw = browser.fetch(URL, wait_selectors=["a[href*='nta']", "a[href*='.pdf']",
                                              "table", ".card", "li a"])
    out["playwright"] = {
        "ok": bool(r_pw.ok), "status": r_pw.status_code,
        "final_url": r_pw.final_url, "bytes": len(r_pw.content or b""),
        "error": r_pw.error,
    }
    if r_pw.ok and r_pw.content:
        out["playwright"]["analysis"] = analyse(r_pw.content,
                                                r_pw.final_url or URL,
                                                "playwright")

    outdir = Path(__file__).resolve().parent / "results"
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "probe_results.json").write_text(json.dumps(out, indent=2),
                                               encoding="utf-8")
    print(json.dumps({k: (v if k not in ("http", "playwright")
                          else {kk: vv for kk, vv in v.items()
                                if kk != "analysis"})
                      for k, v in out.items()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
