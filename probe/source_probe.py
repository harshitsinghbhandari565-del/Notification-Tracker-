# =============================================================================
# TEMPORARY source-reachability probe — PROBE RUN #1 (approved scope).
# Branch-only. Runs INSIDE GitHub Actions using the repository's OWN
# HTTPFetcher + html_parser + extract_table_records so results reflect exactly
# what the production daily monitor would see. Only known official URLs are
# probed; no directory enumeration, no evasion, no source activation.
# Writes probe/results/probe_results.json (committed back to this branch).
# =============================================================================
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.fetchers.http_fetcher import HTTPFetcher  # noqa: E402
from src.parsers.html_parser import (  # noqa: E402
    extract_table_records,
    parse as html_parse,
)

# (probe_id, url, keywords-that-prove-meaningful-content, kind)
# kind: "html" → parse page, count relevant links, try table extraction
#       "pdf"  → verify official PDF retrieval + PDF parser text extraction
# The cdnbbsr URL is a known, officially published NTA press-release PDF
# (linked from jeemain.nta.nic.in public notices) — no enumeration involved.
TARGETS = [
    ("NTA-exams-dir", "https://exams.nta.ac.in/",
     ["JEE", "NET", "Exam"], "html"),
    ("NTA-cdnbbsr-pdf",
     "https://cdnbbsr.s3waas.gov.in/s3f8e59f4b2fe7c5705bf878bbd494ccdf/uploads/2026/05/20260505152853066.pdf",
     ["Joint Entrance Examination", "NTA Score"], "pdf"),
    ("AFCAT-cdac", "https://afcat.cdac.in/AFCAT/",
     ["AFCAT", "Air Force", "notification"], "html"),
    ("Agnipathvayu-cdac", "https://agnipathvayu.cdac.in/av-recruitment/",
     ["Agniveer", "Vayu", "recruitment"], "html"),
    ("ICG-cdac", "https://joinindiancoastguard.cdac.in/cgcet/",
     ["Coast Guard", "CGCET", "recruitment"], "html"),
    ("BSF-rectt", "https://rectt.bsf.gov.in/",
     ["BSF", "recruitment", "Border Security"], "html"),
    ("EmploymentNews", "https://employmentnews.gov.in/",
     ["Employment News", "vacancy", "advertisement"], "html"),
]


def probe_one(pid: str, url: str, keywords: list[str], kind: str) -> dict:
    fetcher = HTTPFetcher(timeout=30.0, max_retries=2, backoff=2.0,
                          min_delay=1.0, max_delay=2.0)
    result = fetcher.fetch(url)
    out: dict = {
        "id": pid, "url": url, "kind": kind, "ok": bool(result.ok),
        "status_code": result.status_code,
        "final_url": result.final_url,
        "redirected": bool(result.final_url and result.final_url.rstrip("/") != url.rstrip("/")),
        "content_type": getattr(result, "content_type", None),
        "error": result.error,
        "content_bytes": len(result.content or b""),
        "keywords_expected": keywords,
    }
    if not (result.ok and result.content):
        out.update({"meaningful": False, "keywords_found": []})
        return out

    if kind == "pdf":
        try:
            from src.parsers.pdf_parser import parse as pdf_parse
            parsed = pdf_parse(result.content, filename_hint=url.rsplit("/", 1)[-1])
            text = (parsed.text or "") if parsed.ok else ""
            kw = [k for k in keywords if k.lower() in text.lower()]
            out.update({
                "pdf_parse_ok": bool(parsed.ok),
                "pdf_parse_error": parsed.error,
                "pdf_title": (parsed.title or "")[:150],
                "pdf_text_chars": len(text),
                "keywords_found": kw,
                "meaningful": bool(parsed.ok and kw),
            })
        except Exception as exc:
            out.update({"pdf_parse_ok": False, "pdf_parse_error": str(exc)[:200],
                        "keywords_found": [], "meaningful": False})
        return out

    page = html_parse(result.content, url=result.final_url or url)
    relevant = [l for l in page.links if l["is_relevant"]]
    kw = [k for k in keywords if k.lower() in (page.text or "").lower()]
    try:
        table_records = extract_table_records(page.raw_html,
                                              url=result.final_url or url)
        table_titles = [str(t.get("title", ""))[:100] for t in table_records[:5]]
    except Exception as exc:
        table_records, table_titles = [], [f"table-extract error: {exc}"[:150]]
    out.update({
        "page_title": page.title[:150],
        "normalized_lines": len(page.normalized_lines),
        "links_total": len(page.links),
        "links_relevant": len(relevant),
        "keywords_found": kw,
        "table_records": len(table_records),
        "table_sample": table_titles,
        "sample_relevant_anchors": [l["anchor"][:110] for l in relevant[:8]],
        # meaningful = expected org keywords present AND page yields
        # link/table structure the pipeline could actually monitor
        "meaningful": bool(kw) and (len(relevant) >= 3 or len(table_records) >= 1),
    })
    return out


def main() -> int:
    results = [probe_one(*t) for t in TARGETS]
    stamp = datetime.now(timezone.utc).isoformat()
    outdir = Path(__file__).resolve().parent / "results"
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "probe_results.json").write_text(
        json.dumps({"probe_run": 1, "probed_at_utc": stamp,
                    "environment": "github-actions", "results": results},
                   indent=2), encoding="utf-8")
    for r in results:
        print(f"[{r['id']}] ok={r['ok']} status={r.get('status_code')} "
              f"meaningful={r.get('meaningful')} "
              f"error={str(r.get('error'))[:90]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
