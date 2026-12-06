# =============================================================================
# Seed-overlay + confirmed-date alert protection suite.
#
# Guards the human-curated date-seeding path: campaigns already persisted in
# state/master_state.json must still receive curated fields (dates, confirmed,
# notes) from config/campaigns.toml seeds on every run — while runtime and
# extracted fields are NEVER overwritten by the seed.
# =============================================================================
from __future__ import annotations

from datetime import date, timedelta

from src.campaign import Campaign, campaign_from_dict
from src.config import Settings
from src.core.alert_engine import AlertEngine
from src.core.change_detector import ChangeEvent
from src.core.deadline_tracker import closed_campaigns, upcoming_milestones
from src.models import ChangeType
from src.runner import Pipeline
from src.storage.json_store import JSONStore


TODAY = date.today()


def _settings() -> Settings:
    return Settings(use_sqlite_mirror=False, telegram_bot_token=None,
                    telegram_chat_id=None,
                    min_delay_between_domain_requests=0,
                    max_delay_between_domain_requests=0)


def _stored_campaign(**overrides) -> Campaign:
    base = {
        "campaign_id": "STATIC-T1", "exam_id": "EXAM-01", "source_id": "SRC-11",
        "notify_enabled": True,
        "organization": "NTA", "title": "Overlay Test Campaign",
        "category": "TESTING_AGENCY", "confirmed": False,
        "min_academic_level": "CLASS_12_PCM",
        "mandatory_subjects": ["PHYSICS", "MATHEMATICS"],
        "requires_class12_pcm": True, "admission": True,
        "status": "ACTIVE",
    }
    base.update(overrides)
    return campaign_from_dict(base)


def _seed_dict(**overrides) -> dict:
    seed = {
        "campaign_id": "STATIC-T1", "exam_id": "EXAM-01", "source_id": "SRC-11",
        "notify_enabled": True,
        "organization": "NTA", "title": "Overlay Test Campaign",
        "category": "TESTING_AGENCY", "confirmed": True,
        "min_academic_level": "CLASS_12_PCM",
        "mandatory_subjects": ["PHYSICS", "MATHEMATICS"],
        "requires_class12_pcm": True, "admission": True,
        "notes": "DATE EVIDENCE: test fixture",
        "dates": [{"date_type": "APPLICATION_END",
                   "event_date": (TODAY + timedelta(days=7)).isoformat(),
                   "confirmed": True}],
    }
    seed.update(overrides)
    return seed


def _write_state(tmp_path, campaign: Campaign) -> JSONStore:
    store = JSONStore(tmp_path)
    store.write_master_state({
        "last_run_timestamp": None,
        "active_campaigns": {campaign.campaign_id: campaign.to_json_dict()},
    })
    return store


def _pipeline_campaigns(tmp_path, monkeypatch, seed: dict) -> list[Campaign]:
    monkeypatch.setattr("src.runner.load_active_sources", lambda: [])
    monkeypatch.setattr("src.runner.load_campaigns", lambda: [seed])
    pipe = Pipeline(_settings(), state_dir=tmp_path, for_real=False)
    return pipe._load_campaigns()


# ---------------------------------------------------------------- overlay ----

def test_seed_overlay_applies_confirmed_date_to_stored_campaign(tmp_path, monkeypatch):
    """REGRESSION: a campaign already in master_state must still pick up the
    curated confirmed date + confirmation flag from its TOML seed."""
    _write_state(tmp_path, _stored_campaign())  # stored: no dates, confirmed=False
    campaigns = _pipeline_campaigns(tmp_path, monkeypatch, _seed_dict())

    assert len(campaigns) == 1
    c = campaigns[0]
    assert c.confirmed is True, "seed confirmation state must overlay stored campaign"
    end = c.application_end_date()
    assert end == TODAY + timedelta(days=7), "seed confirmed date must overlay stored campaign"
    d = next(d for d in c.dates if d.date_type == "APPLICATION_END")
    assert d.confirmed is True
    assert "DATE EVIDENCE" in c.notes, "provenance notes must be carried from the seed"


def test_seed_overlay_never_duplicates_campaign_ids(tmp_path, monkeypatch):
    _write_state(tmp_path, _stored_campaign())
    campaigns = _pipeline_campaigns(tmp_path, monkeypatch, _seed_dict())
    ids = [c.campaign_id for c in campaigns]
    assert len(ids) == len(set(ids)) == 1


def test_seed_overlay_protects_runtime_and_extracted_fields(tmp_path, monkeypatch):
    """Runtime/extracted fields must survive the overlay untouched."""
    stored = _stored_campaign(
        title="Live-extracted exact advertisement title",
        status="CLOSED",                       # runtime transition
        lifecycle_stage="RESULT_DECLARED",     # extracted
        total_vacancies=42,                    # extracted
        official_pdf_url="https://official.example/advt.pdf",   # extracted
        application_url="https://apply.example/portal",         # extracted
        dates=[{"date_type": "EXAM_DATE",      # extracted date of another type
                "event_date": (TODAY + timedelta(days=30)).isoformat(),
                "confirmed": True}],
    )
    _write_state(tmp_path, stored)

    seed = _seed_dict(
        title="Seed placeholder title",
        status="ACTIVE",
        lifecycle_stage="ANNOUNCED",
        official_pdf_url="https://seed.example/",
        application_url="https://seed.example/apply",
    )
    campaigns = _pipeline_campaigns(tmp_path, monkeypatch, seed)
    c = campaigns[0]

    # curated fields applied
    assert c.confirmed is True
    assert c.application_end_date() == TODAY + timedelta(days=7)
    # runtime/extracted fields protected
    assert c.title == "Live-extracted exact advertisement title"
    assert c.status.value == "CLOSED"
    assert c.lifecycle_stage.value == "RESULT_DECLARED"
    assert c.total_vacancies == 42
    assert c.official_pdf_url == "https://official.example/advt.pdf"
    assert c.application_url == "https://apply.example/portal"
    # extracted date of a type NOT present in the seed is preserved
    assert c.exam_date() == TODAY + timedelta(days=30)


# ------------------------------------------------- confirmed-date alerting ----

def test_confirmed_application_end_alerts_at_every_threshold(tmp_path):
    """Confirmed campaign must alert at exactly 7/3/1 days with P2/P1/P0."""
    expected_priority = {7: "P2", 3: "P1", 1: "P0"}
    for delta, prio in expected_priority.items():
        c = _stored_campaign(
            campaign_id=f"CONF-{delta}", confirmed=True,
            dates=[{"date_type": "APPLICATION_END",
                    "event_date": (TODAY + timedelta(days=delta)).isoformat(),
                    "confirmed": True}])
        ms = upcoming_milestones(c, TODAY)
        assert len(ms) == 1 and ms[0]["priority"] == prio

        engine = AlertEngine(JSONStore(tmp_path), today=TODAY)
        ev = ChangeEvent(campaign_id=c.campaign_id, source_id=c.source_id,
                         title=c.title, change_type=ChangeType.DEADLINE_APPROACHING,
                         priority=prio, summary="deadline test")
        alerts = engine.build_alerts(ev, c)
        assert len(alerts) == 1, f"confirmed campaign must alert at T-{delta}"
        assert alerts[0].priority.value == prio


def test_unconfirmed_campaign_is_suppressed_at_every_threshold(tmp_path):
    """confirmed=False must suppress deadline alerts at BOTH gates."""
    for delta in (7, 3, 1):
        c = _stored_campaign(
            campaign_id=f"UNCONF-{delta}", confirmed=False,
            dates=[{"date_type": "APPLICATION_END",
                    "event_date": (TODAY + timedelta(days=delta)).isoformat(),
                    "confirmed": False}])
        # Gate 2 (alert engine) refuses to build the alert.
        engine = AlertEngine(JSONStore(tmp_path), today=TODAY)
        ev = ChangeEvent(campaign_id=c.campaign_id, source_id=c.source_id,
                         title=c.title, change_type=ChangeType.DEADLINE_APPROACHING,
                         priority="P0", summary="must be suppressed")
        assert engine.build_alerts(ev, c) == [], \
            f"unconfirmed campaign must never alert (T-{delta})"


def test_unconfirmed_seed_produces_no_alert_in_full_pipeline(tmp_path, monkeypatch):
    """End-to-end: overlay with confirmed=False at T-7 → zero deadline alerts."""
    _write_state(tmp_path, _stored_campaign())
    seed = _seed_dict(confirmed=False)
    seed["dates"][0]["confirmed"] = False
    monkeypatch.setattr("src.runner.load_active_sources", lambda: [])
    monkeypatch.setattr("src.runner.load_campaigns", lambda: [seed])
    pipe = Pipeline(_settings(), state_dir=tmp_path, for_real=True)
    pipe.run(offline=True)
    deadline = [a for a in pipe.last_alerts
                if a.event_type.value == "DEADLINE_APPROACHING"]
    assert deadline == []


# -------------------------------------------- correction & postponement ------

def test_date_correction_replaces_not_duplicates(tmp_path, monkeypatch):
    """A corrected official date must replace the old one in place and drive
    the milestone computation from the NEW date."""
    stored = _stored_campaign(
        confirmed=True,
        dates=[{"date_type": "APPLICATION_END",
                "event_date": (TODAY + timedelta(days=20)).isoformat(),
                "confirmed": True}])
    _write_state(tmp_path, stored)

    corrected = _seed_dict()  # seed now says TODAY+7 (the corrigendum date)
    campaigns = _pipeline_campaigns(tmp_path, monkeypatch, corrected)
    c = campaigns[0]

    ends = [d for d in c.dates if d.date_type == "APPLICATION_END"]
    assert len(ends) == 1, "correction must replace, never duplicate, the date entry"
    assert ends[0].event_date == TODAY + timedelta(days=7)
    ms = upcoming_milestones(c, TODAY)
    assert len(ms) == 1 and ms[0]["days_left"] == 7, \
        "milestone must derive from the corrected date"


def test_postponement_of_past_deadline_reopens_countdown(tmp_path, monkeypatch):
    """A past deadline postponed to a future official date must (a) no longer
    count as closed and (b) re-arm the countdown at the new date."""
    stored = _stored_campaign(
        confirmed=True,
        dates=[{"date_type": "APPLICATION_END",
                "event_date": (TODAY - timedelta(days=2)).isoformat(),
                "confirmed": True}])
    _write_state(tmp_path, stored)

    postponed = _seed_dict()  # corrigendum: new end = TODAY+7
    campaigns = _pipeline_campaigns(tmp_path, monkeypatch, postponed)
    c = campaigns[0]

    assert c.application_end_date() == TODAY + timedelta(days=7)
    assert closed_campaigns(campaigns, TODAY) == [], \
        "postponed campaign must not be treated as closed"
    ms = upcoming_milestones(c, TODAY)
    assert len(ms) == 1 and ms[0]["days_left"] == 7


# --------------------------------------------------- two-daily-run dedup -----

def test_two_daily_runs_dedupe_overlay_seeded_milestone(tmp_path, monkeypatch):
    """Production shape: both daily crons hit the same threshold day. The
    overlay-seeded confirmed date must alert once, then be ledger-suppressed
    (only after a SUCCESSFUL Telegram dispatch marks the fingerprint)."""
    _write_state(tmp_path, _stored_campaign())
    monkeypatch.setattr("src.runner.load_active_sources", lambda: [])
    monkeypatch.setattr("src.runner.load_campaigns", lambda: [_seed_dict()])

    # Successful send → mark_dispatched runs → run 2 is ledger-suppressed.
    from src.dispatchers.base import DispatchResult

    def _ok_send(self, text):
        return DispatchResult(ok=True, channel="telegram", message_id="1")

    monkeypatch.setattr(
        "src.dispatchers.telegram_bot.TelegramDispatcher.send", _ok_send)

    pipe1 = Pipeline(_settings(), state_dir=tmp_path, for_real=True)
    pipe1.run(offline=True)
    first = [a for a in pipe1.last_alerts
             if a.event_type.value == "DEADLINE_APPROACHING"]
    assert len(first) == 1 and first[0].days_left == 7
    assert pipe1.stats["notifications_sent"] == 1

    pipe2 = Pipeline(_settings(), state_dir=tmp_path, for_real=True)
    pipe2.run(offline=True)
    second = [a for a in pipe2.last_alerts
              if a.event_type.value == "DEADLINE_APPROACHING"]
    assert second == [], "second daily run must be deduplicated by the ledger"
    assert pipe2.stats["notifications_sent"] == 0
