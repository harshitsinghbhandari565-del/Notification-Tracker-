# =============================================================================
# Dispatcher + dedup tests (handoff §15 item 5).
# =============================================================================
from __future__ import annotations

from datetime import date

from src.core.alert_engine import AlertEngine
from src.core.change_detector import ChangeEvent
from src.dispatchers.telegram_bot import split_messages
from src.models import ChangeType
from src.storage.json_store import JSONStore


def test_alert_deduplication(tmp_path):
    store = JSONStore(tmp_path)
    engine = AlertEngine(store)
    ev = ChangeEvent(
        campaign_id="C1", source_id="SRC-01", title="New campaign",
        change_type=ChangeType.NEW, priority="P1",
        summary="New campaign detected",
    )
    alerts = engine.build_alerts(ev, None)
    assert len(alerts) == 1
    # first pass: seen for the first time → survives
    fresh = engine.filter_duplicates(alerts)
    assert len(fresh) == 1
    engine.mark_dispatched(fresh)
    # second pass (same fingerprint) → suppressed
    assert engine.filter_duplicates(alerts) == []


def test_no_change_produces_no_alert(tmp_path):
    store = JSONStore(tmp_path)
    engine = AlertEngine(store)
    ev = ChangeEvent(
        campaign_id="C1", source_id="SRC-01", title="unchanged",
        change_type=ChangeType.NO_CHANGE, priority="P3")
    assert engine.build_alerts(ev, None) == []


def test_priority_mapping(tmp_path):
    store = JSONStore(tmp_path)
    engine = AlertEngine(store)
    ev = ChangeEvent(campaign_id="C2", source_id="SRC-01", title="corrigendum",
                     change_type=ChangeType.CORRIGENDUM, priority="P0",
                     summary="corrigendum")
    alerts = engine.build_alerts(ev, None)
    assert alerts and alerts[0].priority.value == "P0"


def test_message_splitting():
    section = "-" * 32
    chunk_a = "A" * 3000
    chunk_b = "B" * 3000
    text = f"{chunk_a}\n{section}\n{chunk_b}"
    parts = split_messages(text, max_chars=4000, section_break=section)
    assert len(parts) == 2
    assert all(len(p) <= 4000 for p in parts)


def test_message_short_not_split():
    assert split_messages("short message") == ["short message"]


def test_telegram_payload_shape():
    """Verify the exact Telegram API payload contract (no network call)."""
    from src.dispatchers.telegram_bot import TelegramDispatcher
    d = TelegramDispatcher("t", "c")
    assert d.configured is True
    assert d._url("sendMessage") == "https://api.telegram.org/bott/sendMessage"


def test_markdown_escaping():
    from src.dispatchers.telegram_bot import escape_markdown
    raw = "[CURRENTLY_ELIGIBLE] `code` text"
    escaped = escape_markdown(raw)
    assert escaped == r"\[CURRENTLY_ELIGIBLE\] \`code\` text"
    # em-dashes / ampersands must remain untouched (not markdown-reserved)
    assert escape_markdown("A & B — C") == "A & B — C"
