# =============================================================================
# Pipeline-level deadline-milestone + dedup integration (offline, deterministic).
# A confirmed campaign at T-7 must produce exactly one P2 deadline alert on the
# first run, and zero on an identical second run (ledger idempotency).
# =============================================================================
from __future__ import annotations

from datetime import date, timedelta

from src.campaign import campaign_from_dict
from src.config import Settings
from src.runner import Pipeline
from src.storage.json_store import JSONStore


def test_pipeline_deadline_milestone_idempotent(tmp_path, monkeypatch):
    # No active network sources — exercise the milestone/ledger path only.
    monkeypatch.setattr("src.runner.load_active_sources", lambda: [])

    today = date.today()
    seven_days_out = (today + timedelta(days=7)).isoformat()

    settings = Settings(use_sqlite_mirror=False, telegram_bot_token=None,
                        telegram_chat_id=None,
                        min_delay_between_domain_requests=0,
                        max_delay_between_domain_requests=0)

    store = JSONStore(tmp_path)
    # Focus mode: milestone alerts only fire for notify_enabled EXAM-01.
    seed = campaign_from_dict({
        "campaign_id": "T7_TEST", "source_id": "SRC-11", "exam_id": "EXAM-01",
        "notify_enabled": True,
        "organization": "NTA", "title": "NTA JEE (Main) 2027 — T-7 Milestone",
        "category": "TESTING_AGENCY", "confirmed": True,
        "min_academic_level": "CLASS_12_PCM",
        "mandatory_subjects": ["PHYSICS", "MATHEMATICS"],
        "requires_class12_pcm": True, "admission": True,
        "dates": [{"date_type": "APPLICATION_END",
                   "event_date": seven_days_out, "confirmed": True}],
    })
    store.write_master_state({
        "last_run_timestamp": None,
        "active_campaigns": {"T7_TEST": seed.to_json_dict()},
    })

    # Mock a SUCCESSFUL Telegram send: fingerprints are only marked
    # dispatched when delivery succeeds (failed 05:00 runs must stay
    # undispatched for the 06:00 catch-up — see test_regression_fixes).
    from src.dispatchers.base import DispatchResult

    def _ok_send(self, text):
        return DispatchResult(ok=True, channel="telegram", message_id="1")

    monkeypatch.setattr(
        "src.dispatchers.telegram_bot.TelegramDispatcher.send", _ok_send)

    # Run 1 (for_real=True) → exactly one milestone alert, ledger marked.
    pipe1 = Pipeline(settings, state_dir=tmp_path, for_real=True)
    pipe1.run(offline=True)
    deadline_alerts = [a for a in pipe1.last_alerts
                       if a.event_type.value == "DEADLINE_APPROACHING"]
    assert len(deadline_alerts) == 1, "T-7 campaign must emit exactly one milestone alert"
    assert deadline_alerts[0].priority.value == "P2"
    assert deadline_alerts[0].days_left == 7
    assert pipe1.stats["notifications_sent"] == 1

    # Run 2 (same day) → the same fingerprint is suppressed by the ledger.
    pipe2 = Pipeline(settings, state_dir=tmp_path, for_real=True)
    pipe2.run(offline=True)
    deadline_alerts2 = [a for a in pipe2.last_alerts
                        if a.event_type.value == "DEADLINE_APPROACHING"]
    assert deadline_alerts2 == [], "milestone fingerprint must be deduplicated on rerun"
    assert pipe2.stats["notifications_sent"] == 0
