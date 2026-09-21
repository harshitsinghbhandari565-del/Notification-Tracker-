# =============================================================================
# Storage layer tests (handoff §15 database items).
# =============================================================================
from __future__ import annotations

from datetime import date

import pytest

from src.campaign import campaign_from_dict
from src.storage.json_store import JSONStore
from src.storage.sqlite_mirror import SQLiteMirror


def _campaign():
    return campaign_from_dict({
        "campaign_id": "C_TEST", "exam_id": "EXAM-01", "source_id": "SRC-01",
        "organization": "UPSC", "title": "Test Campaign", "category": "OFFICER",
        "confirmed": True,
        "dates": [{"date_type": "APPLICATION_END", "event_date": "2027-01-09",
                   "confirmed": True}],
    })


def test_json_store_roundtrip(tmp_path):
    store = JSONStore(tmp_path)
    store.write_master_state({"last_run_timestamp": "now", "active_campaigns": {}})
    assert store.read_master_state()["last_run_timestamp"] == "now"

    store.write_hashes({"SRC-01": "abc123"})
    assert store.read_hashes()["SRC-01"] == "abc123"

    store.mark("fp1", {"event_type": "NEW"})
    assert store.marker_seen("fp1") is True
    assert store.marker_seen("fp2") is False


def test_json_store_tolerant_of_corrupt(tmp_path):
    store = JSONStore(tmp_path)
    store.master_state_path.write_text("{not valid json", encoding="utf-8")
    assert store.read_master_state() == {}


def test_sqlite_upsert_and_alert_dedup(tmp_path):
    mirror = SQLiteMirror(tmp_path / "test.db")
    mirror.init_schema()
    c = _campaign()
    mirror.upsert_campaign(c)
    # idempotent: run again, no error
    mirror.upsert_campaign(c)

    assert mirror.record_alert("fp1", "P1", "content", "now") is True
    assert mirror.record_alert("fp1", "P1", "content", "now") is False  # duplicate


def test_sqlite_change_log(tmp_path):
    mirror = SQLiteMirror(tmp_path / "test.db")
    mirror.init_schema()
    mirror.log_change("C1", "NEW", "detected", "2026-09-21T05:00:00+05:30")
    with mirror.conn() as conn:
        rows = conn.execute("SELECT COUNT(*) FROM detected_changes").fetchone()
        assert rows[0] == 1
