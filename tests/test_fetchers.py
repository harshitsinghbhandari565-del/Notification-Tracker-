# =============================================================================
# Fetcher unit tests (handoff §15 fetching items) using a mocked transport —
# no live network access in the test suite.
# =============================================================================
from __future__ import annotations

import threading

import pytest

from src.fetchers.http_fetcher import HTTPFetcher


class FakeResponse:
    def __init__(self, status_code=200, body=b"<html>ok</html>",
                 content_type="text/html", url="https://example.gov.in/page"):
        self.status_code = status_code
        self._body = body
        self.headers = {"Content-Type": content_type}
        self.url = url
        self.content = body
        self.history = []

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("http error")


class FakeSession:
    """Mimics requests.Session.get for offline tests."""
    route = {}
    lock = threading.Lock()
    call_log = []

    def __init__(self, *a, **k):
        self.headers = {}

    def get(self, url, headers=None, timeout=None, allow_redirects=True, **kw):
        FakeSession.call_log.append(url)
        resp = FakeSession.route.get(url)
        if resp is None:
            resp = FakeResponse(status_code=404, body=b"", url=url)
        return resp


@pytest.fixture
def fetcher(monkeypatch):
    monkeypatch.setattr("src.fetchers.http_fetcher.requests.Session", FakeSession)
    FakeSession.route = {}
    FakeSession.call_log = []
    hf = HTTPFetcher(timeout=5, max_retries=2, backoff=0.01,
                     min_delay=0, max_delay=0, respect_robots=False)
    return hf


def test_successful_request(fetcher):
    FakeSession.route["https://upsc.gov.in/x"] = FakeResponse(200, b"<html>hi</html>")
    res = fetcher.fetch("https://upsc.gov.in/x")
    assert res.ok is True
    assert res.status_code == 200
    assert res.content == b"<html>hi</html>"


def test_http_error_mapped(fetcher):
    FakeSession.route["https://upsc.gov.in/404"] = FakeResponse(404, b"not found")
    res = fetcher.fetch("https://upsc.gov.in/404")
    assert res.ok is False
    assert res.status_code == 404
    assert "404" in res.error


def test_304_not_modified(fetcher):
    resp = FakeResponse(304, b"")
    FakeSession.route["https://upsc.gov.in/etag"] = resp
    res = fetcher.fetch_conditional("https://upsc.gov.in/etag", etag="xyz")
    assert res.not_modified is True
    assert res.ok is True


def test_retry_then_success(fetcher):
    # first two attempts fail with 503, third succeeds
    responses = [FakeResponse(503, b"busy"), FakeResponse(503, b"busy"),
                 FakeResponse(200, b"ok")]
    counter = {"i": 0}

    class FlakySession(FakeSession):
        def get(self, url, headers=None, timeout=None, allow_redirects=True, **kw):
            r = responses[counter["i"]]
            counter["i"] += 1
            return r

    import src.fetchers.http_fetcher as hf_mod
    old = hf_mod.requests.Session
    hf_mod.requests.Session = FlakySession
    try:
        fetcher2 = HTTPFetcher(timeout=5, max_retries=3, backoff=0.01,
                               min_delay=0, max_delay=0, respect_robots=False)
        res = fetcher2.fetch("https://upsc.gov.in/flaky")
    finally:
        hf_mod.requests.Session = old
    assert res.ok is True
    assert res.status_code == 200


def test_timeout_mapped_as_error(fetcher):
    class TimeoutSession(FakeSession):
        def get(self, url, headers=None, timeout=None, allow_redirects=True, **kw):
            import requests
            raise requests.exceptions.Timeout("timed out")

    import src.fetchers.http_fetcher as hf_mod
    old = hf_mod.requests.Session
    hf_mod.requests.Session = TimeoutSession
    try:
        fetcher2 = HTTPFetcher(timeout=1, max_retries=2, backoff=0.01,
                               min_delay=0, max_delay=0, respect_robots=False)
        res = fetcher2.fetch("https://upsc.gov.in/timeout")
    finally:
        hf_mod.requests.Session = old
    assert res.ok is False
    assert "Timeout" in res.error
