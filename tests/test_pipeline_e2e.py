# =============================================================================
# End-to-end pipeline test (handoff §15 end-to-end item + §3.13 DoD #4).
# Runs the REAL pipeline classes with an OFFLINE fixture source so the full
# chain fetch → parse → store → compare → relevance → alert → report executes
# deterministically, then verifies a second run produces NO_CHANGE and no
# duplicate alerts. No live websites are contacted.
# =============================================================================
from __future__ import annotations

from pathlib import Path

import pytest

from src.config import Settings
from src.runner import Pipeline
from src.storage.json_store import JSONStore

EXAMPLE_HTML = """<!DOCTYPE html>
<html><head><title>Example Notice Board</title></head>
<body>
  <h1>Test Organisation Notices</h1>
  <ul>
    <li><a href="https://example.gov.in/notice-nda-2027.pdf">
        National Defence Academy Examination 2027 — notice</a></li>
    <li><a href="https://example.gov.in/apply">Online application portal</a></li>
  </ul>
</body></html>
"""


class FakeFetcher:
    name = "http"

    def fetch_conditional(self, url, etag=None, last_modified=None, **kw):
        from src.fetchers.base import FetchResult
        return FetchResult(ok=True, url=url, content=EXAMPLE_HTML.encode(),
                           status_code=200, final_url=url,
                           content_type="text/html")

    def fetch(self, url, **kw):
        from src.fetchers.base import FetchResult
        if url.endswith(".pdf"):
            return FetchResult(ok=True, url=url, content=b"%PDF-1.4 junk",
                               status_code=200, final_url=url,
                               content_type="application/pdf")
        return self.fetch_conditional(url)


@pytest.fixture
def patch_http(monkeypatch):
    """Replace HTTPFetcher construction inside the pipeline with FakeFetcher."""
    import src.runner as runner
    monkeypatch.setattr(runner, "HTTPFetcher",
                        lambda **kw: FakeFetcher())
    return runner


@pytest.fixture
def seed_registry(monkeypatch, tmp_path):
    """Point the active-source loader at a tiny deterministic registry."""
    from src.sources import Source
    fs = Source(
        id="SRC-TEST", organization="Test Organisation",
        category="CENTRAL_BODY", name="Test Notice Board",
        url="https://example.gov.in/notices", strategy="static_html",
        parser="generic", browser_required=False, pdf_capable=True,
        priority="P0", check_frequency="daily", active=True, health="UNKNOWN",
    )
    monkeypatch.setattr("src.runner.load_active_sources", lambda: [fs])
    return fs


def test_full_pipeline_two_runs(patch_http, seed_registry, tmp_path):
    from src.dispatchers.report_builder import ReportContext, build_report

    settings = Settings(use_sqlite_mirror=False, telegram_bot_token=None,
                        telegram_chat_id=None,
                        min_delay_between_domain_requests=0,
                        max_delay_between_domain_requests=0)
    store = JSONStore(tmp_path)
    assert store.read_hashes() == {}

    # ---- run 1: should discover a new record ---------------------------------
    pipe = Pipeline(settings, state_dir=tmp_path, for_real=False)
    ctx1 = pipe.run()
    assert pipe.stats["sources_checked"] == 1
    assert pipe.stats["sources_failed"] == 0
    # the report is buildable with the produced context
    report1 = build_report(ctx1)
    assert "DEFENCE CAREER DAILY BRIEF" in report1
    assert store.read_hashes().get("SRC-TEST")
    # discovered records are persisted into state
    state1 = store.read_master_state()
    assert state1["active_campaigns"], "expected campaign(s) persisted"

    # ---- run 2: unchanged → NO_CHANGE, no duplicate alerts -------------------
    pipe2 = Pipeline(settings, state_dir=tmp_path, for_real=False)
    ctx2 = pipe2.run()
    assert pipe2.stats["no_change"] >= 1
    assert pipe2.stats["alerts_generated"] == 0
    assert pipe2.stats["records_found"] == pipe.stats["records_found"]
