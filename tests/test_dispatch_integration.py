# =============================================================================
# Telegram dispatch integration test (handoff §15 notifications items).
# Mocks only the outbound HTTP POST; exercises the REAL payload construction,
# retry/error handling, and the stat counters end-to-end.
# =============================================================================
from __future__ import annotations

import httpx
import pytest

from src.config import Settings
from src.runner import Pipeline


class FakeResponse:
    status_code = 200

    def json(self):
        return {"ok": True, "result": {"message_id": 12345}}


def test_dispatch_success_records_stats(tmp_path, monkeypatch):
    captured = {"texts": [], "n": 0}

    def fake_post(url, json=None, timeout=None, **kw):
        assert url.startswith("https://api.telegram.org/bot")
        assert json["parse_mode"] == "Markdown"
        assert json["disable_web_page_preview"] is True
        captured["texts"].append(json["text"])
        captured["n"] += 1
        return FakeResponse()

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr("src.runner.load_active_sources", lambda: [])

    settings = Settings(use_sqlite_mirror=False,
                        telegram_bot_token="123456:TEST",
                        telegram_chat_id="987654",
                        min_delay_between_domain_requests=0,
                        max_delay_between_domain_requests=0)

    pipe = Pipeline(settings, state_dir=tmp_path, for_real=True)
    pipe.run(offline=True, force_alert=True)

    # One brief dispatched. The brief is transport-split into N Telegram
    # messages when >4,000 chars; each chunk is one POST.
    assert pipe.stats["notifications_sent"] == 1
    assert pipe.stats["notifications_failed"] == 0
    assert captured["n"] >= 1
    assert any("TEST BRIEF" in t for t in captured["texts"])


def test_dispatch_failure_writes_fallback(tmp_path, monkeypatch):
    """Persistent Telegram failure → error recorded, brief persisted to logs."""
    from src.dispatchers.telegram_bot import TelegramDispatcher

    class FailResponse:
        status_code = 429

        def json(self):
            return {"ok": False, "description": "Too Many Requests"}

    monkeypatch.setattr(httpx, "post", lambda *a, **kw: FailResponse())
    disp = TelegramDispatcher("token", "chat", fallback_dir=tmp_path / "logs",
                              retry_backoff=(0.01, 0.01, 0.01))

    from src.dispatchers.telegram_bot import escape_markdown
    result = disp.send(escape_markdown("[BRIEF] some text"))
    assert result.ok is False

    fallback_files = list((tmp_path / "logs").glob("fallback_brief_*.md"))
    assert fallback_files, "expected a fallback brief write on persistent failure"


def test_dispatch_missing_config_no_crash(tmp_path):
    """No token configured → clean DispatchResult error, no exception."""
    from src.dispatchers.telegram_bot import TelegramDispatcher
    disp = TelegramDispatcher(None, None)
    result = disp.send("hello")
    assert result.ok is False
    assert "not configured" in result.error
