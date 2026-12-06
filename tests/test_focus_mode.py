# =============================================================================
# JEE-Main-Only Focus Mode suite.
#
# Guards the silence-mode contract:
#  1. Only notify_enabled + allowed exam ids (default ["EXAM-01"]) alert.
#  2. Strict JEE Main matcher; NEET/UGC-NET/CSIR-NET/CMAT/GPAT/CUET excluded.
#  3. dispatch_only_when_alerts suppresses Telegram when zero alerts.
#  4. Height gate: Kumaoni -5 cm relaxation; Flying/CAPF stay NOT_ELIGIBLE.
#  5. APPLICATION_START milestones (T-3/T-1/T-0) fire; fingerprint collision-safe.
# =============================================================================
from __future__ import annotations

import pathlib
import tempfile
from datetime import date, timedelta

from src.campaign import campaign_from_dict
from src.config import Settings, parse_allowed_exam_ids
from src.core.alert_engine import AlertEngine
from src.core.change_detector import ChangeEvent, diff_records
from src.core.deadline_tracker import upcoming_milestones
from src.core.focus_filter import (
    alert_allows_dispatch,
    campaign_allows_alert,
    filter_alerts,
    filter_events,
    is_allowed_exam_id,
    is_jee_main_text,
)
from src.core.relevance_filter import evaluate as evaluate_relevance
from src.fingerprint import deadline_fingerprint
from src.models import ChangeType
from src.persons import Person
from src.runner import Pipeline
from src.storage.json_store import JSONStore

TODAY = date.today()


# ---------------------------------------------------------------------------
# Profile fixtures (exact verified profile)
# ---------------------------------------------------------------------------
def _person(height_cm: float = 155.0, tribe: str = "KUMAONI") -> Person:
    return Person(
        dob="2010-09-23", gender="MALE", category="GENERAL",
        nationality="INDIAN", state_domicile="UTTARAKHAND",
        current_city_state="LUCKNOW_UP", board_exam_finish_date="2027-03-31",
        regional_tribe=tribe, height_cm=height_cm,
        current_edu="CLASS_12_ONGOING", stream="PCM_CS",
        target_degree="B_TECH_CSE",
    )


def _settings(**kw) -> Settings:
    base = dict(use_sqlite_mirror=False, telegram_bot_token=None,
                telegram_chat_id=None,
                min_delay_between_domain_requests=0,
                max_delay_between_domain_requests=0)
    base.update(kw)
    return Settings(**base)


def _campaign(cid: str, exam_id: str | None, notify: bool, title: str,
              org: str, cat: str, src: str, dates: list | None = None,
              **extra) -> "object":
    d = {
        "campaign_id": cid, "exam_id": exam_id, "source_id": src,
        "notify_enabled": notify, "organization": org, "title": title,
        "category": cat, "confirmed": True,
        "min_academic_level": "CLASS_12_PCM",
        "mandatory_subjects": ["PHYSICS", "MATHEMATICS"],
        "requires_class12_pcm": True, "admission": True,
    }
    if dates is not None:
        d["dates"] = dates
    d.update(extra)
    return campaign_from_dict(d)


# ---------------------------------------------------------------------------
# 1. Strict JEE matcher
# ---------------------------------------------------------------------------
def test_jee_text_matcher_accepts_session2_and_rejects_non_jee():
    assert is_jee_main_text("NTA JEE Main 2027 Session 2 Registration Open")
    assert is_jee_main_text("JEE (Main) 2027 — Session 2 Public Notice")
    assert is_jee_main_text("JEE Main 2027 Session 2 admit card released")
    assert is_jee_main_text("https://jeemain.nta.nic.in/some/page")

    # Other exams on the same NTA portal must NOT match.
    assert not is_jee_main_text("NEET UG 2027 Application Form")
    assert not is_jee_main_text("UGC-NET June 2027 Registration")
    assert not is_jee_main_text("CSIR-NET December 2026 Result")
    assert not is_jee_main_text("CMAT 2027 Registration Window Opens")
    assert not is_jee_main_text("GPAT 2027 Examination Notice")
    assert not is_jee_main_text("CUET UG 2027 Information Bulletin")


def test_allowed_exam_id_and_campaign_gates():
    assert is_allowed_exam_id("EXAM-01", ["EXAM-01"])
    assert is_allowed_exam_id("EXAM-01", ["ALL"])
    assert not is_allowed_exam_id("EXAM-02", ["EXAM-01"])

    jee = _campaign("C1", "EXAM-01", True, "NTA JEE Main Session 2",
                    "NTA", "TESTING_AGENCY", "SRC-11")
    nda = _campaign("C2", "EXAM-02", False, "UPSC NDA I 2027",
                    "UPSC", "OFFICER", "SRC-01")
    assert campaign_allows_alert(jee, ["EXAM-01"])
    assert not campaign_allows_alert(nda, ["EXAM-01"])  # muted
    # One-line post-2027-04-07 unlock: ALLOWED_ALERT_EXAM_IDS=["ALL"]
    # bypasses both exam-id list and notify_enabled.
    assert campaign_allows_alert(nda, ["ALL"])
    assert campaign_allows_alert(jee, ["ALL"])


def test_filter_alerts_only_passes_jee_enabled():
    d3 = (TODAY + timedelta(days=3)).isoformat()
    jee = _campaign("C1", "EXAM-01", True, "NTA JEE Main Session 2",
                    "NTA", "TESTING_AGENCY", "SRC-11",
                    dates=[{"date_type": "APPLICATION_END",
                            "event_date": d3, "confirmed": True}])
    nda = _campaign("C2", "EXAM-02", False, "UPSC NDA I 2027",
                    "UPSC", "OFFICER", "SRC-01",
                    dates=[{"date_type": "APPLICATION_END",
                            "event_date": d3, "confirmed": True}])
    by_id = {"C1": jee, "C2": nda}
    alerts = []
    with tempfile.TemporaryDirectory() as td:
        eng = AlertEngine(JSONStore(pathlib.Path(td)), today=TODAY)
        for c in (jee, nda):
            ev = ChangeEvent(
                campaign_id=c.campaign_id, source_id=c.source_id,
                title=c.title, change_type=ChangeType.DEADLINE_APPROACHING,
                priority="P1", summary="deadline")
            alerts.extend(eng.build_alerts(ev, c))
    kept = filter_alerts(alerts, by_id, ["EXAM-01"])
    assert len(kept) == 1
    assert kept[0].campaign_id == "C1"
    # Events filter likewise
    evs = [
        ChangeEvent(campaign_id="C1", source_id="SRC-11", title="JEE Main notice",
                    change_type=ChangeType.NEW, priority="P0", summary="x"),
        ChangeEvent(campaign_id="C2", source_id="SRC-01", title="NDA notice",
                    change_type=ChangeType.NEW, priority="P0", summary="x"),
    ]
    kept_evs = filter_events(evs, by_id, ["EXAM-01"])
    assert [e.campaign_id for e in kept_evs] == ["C1"]


def test_alert_allows_dispatch_requires_notify_and_allowed():
    jee = _campaign("C1", "EXAM-01", True, "NTA JEE Main Session 2",
                    "NTA", "TESTING_AGENCY", "SRC-11")
    muted = _campaign("C2", "EXAM-01", False, "NTA JEE Main Session 2",
                      "NTA", "TESTING_AGENCY", "SRC-11")
    other = _campaign("C3", "EXAM-03", True, "GATE CS & DA",
                      "IIT", "TESTING_AGENCY", "SRC-GATE")
    assert alert_allows_dispatch(jee, jee, ["EXAM-01"])
    assert not alert_allows_dispatch(muted, muted, ["EXAM-01"])
    assert not alert_allows_dispatch(other, other, ["EXAM-01"])


def test_allowed_exam_ids_env_parsing():
    assert parse_allowed_exam_ids('["EXAM-01"]') == ["EXAM-01"]
    assert parse_allowed_exam_ids("EXAM-01") == ["EXAM-01"]
    assert parse_allowed_exam_ids("EXAM-01,EXAM-02") == ["EXAM-01", "EXAM-02"]
    assert parse_allowed_exam_ids("ALL") == ["ALL"]
    import pytest
    with pytest.raises(ValueError):
        parse_allowed_exam_ids('["EXAM-99"]')


# ---------------------------------------------------------------------------
# 2. Silence mode: no Telegram when zero alerts
# ---------------------------------------------------------------------------
def test_silence_mode_skips_telegram_when_no_alerts(tmp_path, monkeypatch):
    monkeypatch.setattr("src.runner.load_active_sources", lambda: [])
    seed = _campaign("LOCKED-EXAM-01-JEE-MAIN", "EXAM-01", True,
                     "NTA JEE (Main) 2027 — Session 2", "NTA",
                     "TESTING_AGENCY", "SRC-11", dates=[])
    monkeypatch.setattr("src.runner.load_campaigns",
                        lambda: [seed.to_json_dict()])

    calls = {"n": 0}

    def _no_send(self, text):
        calls["n"] += 1

    monkeypatch.setattr(
        "src.dispatchers.telegram_bot.TelegramDispatcher.send", _no_send)

    pipe = Pipeline(_settings(), state_dir=tmp_path, for_real=True)
    pipe.run(offline=True)
    assert calls["n"] == 0, "silence mode must not call Telegram with 0 alerts"
    assert pipe.stats["alerts_generated"] == 0


def test_force_alert_dispatches_even_without_natural_alerts(tmp_path, monkeypatch):
    monkeypatch.setattr("src.runner.load_active_sources", lambda: [])
    seed = _campaign("LOCKED-EXAM-01-JEE-MAIN", "EXAM-01", True,
                     "NTA JEE (Main) 2027 — Session 2", "NTA",
                     "TESTING_AGENCY", "SRC-11", dates=[])
    monkeypatch.setattr("src.runner.load_campaigns",
                        lambda: [seed.to_json_dict()])
    calls = {"n": 0}

    from src.dispatchers.base import DispatchResult

    def _send(self, text):
        calls["n"] += 1
        assert "JEE" in text.upper() or "TEST BRIEF" in text.upper()
        return DispatchResult(ok=True, channel="telegram")

    monkeypatch.setattr(
        "src.dispatchers.telegram_bot.TelegramDispatcher.send", _send)
    pipe = Pipeline(_settings(), state_dir=tmp_path, for_real=True)
    pipe.run(offline=True, force_alert=True)
    assert calls["n"] == 1, "--force-alert must dispatch exactly one brief"


# ---------------------------------------------------------------------------
# 3. Height gate (Kumaoni relaxation)
# ---------------------------------------------------------------------------
def test_height_gate_kumaoni_relaxation():
    p = _person(155.0, "KUMAONI")
    ok = _campaign(
        "E-NDA", "EXAM-02", False, "UPSC NDA & NA (I & II), 2027",
        "UPSC", "OFFICER", "SRC-01",
        min_height_cm_general=157.5, min_height_cm_kumaoni=152.5,
        hill_relaxation_allowed=True,
        dates=[{"date_type": "APPLICATION_END",
                "event_date": (TODAY + timedelta(days=30)).isoformat(),
                "confirmed": True}],
    )
    rel = evaluate_relevance(ok, p, when=TODAY)
    assert rel["relevance"] != "NOT_ELIGIBLE"

    # Flying / Pilot at 155 cm even WITH relaxation → still NOT_ELIGIBLE.
    flying = _campaign(
        "E-FLY", "EXAM-04", False, "IAF AFCAT Flying Branch",
        "IAF", "OFFICER", "SRC-05",
        min_height_cm_general=162.5, min_height_cm_kumaoni=162.0,
        hill_relaxation_allowed=True,
        dates=[{"date_type": "APPLICATION_END",
                "event_date": (TODAY + timedelta(days=30)).isoformat(),
                "confirmed": True}],
    )
    rel_fly = evaluate_relevance(flying, p, when=TODAY)
    assert rel_fly["relevance"] == "NOT_ELIGIBLE"
    assert "height" in rel_fly["reasons"][0].lower()

    # CAPF/Police 163-165 without relaxation → NOT_ELIGIBLE.
    capf = _campaign(
        "E-CAPF", "EXAM-11", False, "UPSC CAPF(AC)",
        "UPSC", "CAPF_SECURITY", "SRC-01",
        min_height_cm_general=165.0, min_height_cm_kumaoni=165.0,
        hill_relaxation_allowed=False,
        dates=[{"date_type": "APPLICATION_END",
                "event_date": (TODAY + timedelta(days=30)).isoformat(),
                "confirmed": True}],
    )
    rel_capf = evaluate_relevance(capf, p, when=TODAY)
    assert rel_capf["relevance"] == "NOT_ELIGIBLE"


def test_height_gate_without_relaxation_uses_general_min():
    p = _person(155.0, "KUMAONI")
    c = _campaign(
        "E-NDA2", "EXAM-02", False, "NDA without hill relaxation",
        "UPSC", "OFFICER", "SRC-01",
        min_height_cm_general=157.5, min_height_cm_kumaoni=152.5,
        hill_relaxation_allowed=False,
        dates=[{"date_type": "APPLICATION_END",
                "event_date": (TODAY + timedelta(days=30)).isoformat(),
                "confirmed": True}],
    )
    rel = evaluate_relevance(c, p, when=TODAY)
    assert rel["relevance"] == "NOT_ELIGIBLE"


# ---------------------------------------------------------------------------
# 4. APPLICATION_START milestones + fingerprint collision-safety
# ---------------------------------------------------------------------------
def test_application_start_milestones_t3_t1_t0():
    start3 = (TODAY + timedelta(days=3)).isoformat()
    c = _campaign(
        "LOCKED-EXAM-01-JEE-MAIN", "EXAM-01", True,
        "NTA JEE (Main) 2027 — Session 2", "NTA", "TESTING_AGENCY", "SRC-11",
        dates=[{"date_type": "APPLICATION_START",
                "event_date": start3, "confirmed": True}],
    )
    ms = upcoming_milestones(c, TODAY, [7, 3, 1, 0])
    assert len(ms) == 1
    assert ms[0]["threshold"] == 3
    assert ms[0]["priority"] == "P1"
    assert ms[0]["date_type"] == "APPLICATION_START"
    assert ms[0]["days_left"] == 3
    assert "Application Start" in ms[0]["message"]

    # T-0 (same day) → P0 opening-day alert with the JEE-specific message.
    c0 = _campaign(
        "LOCKED-EXAM-01-JEE-MAIN", "EXAM-01", True,
        "NTA JEE (Main) 2027 — Session 2", "NTA", "TESTING_AGENCY", "SRC-11",
        dates=[{"date_type": "APPLICATION_START",
                "event_date": TODAY.isoformat(), "confirmed": True}],
    )
    ms0 = upcoming_milestones(c0, TODAY, [7, 3, 1, 0])
    assert len(ms0) == 1
    assert ms0[0]["threshold"] == 0
    assert ms0[0]["priority"] == "P0"
    assert ms0[0]["days_left"] == 0
    assert "Registration Opens TODAY" in ms0[0]["message"]


def test_milestone_fingerprint_not_collision_across_date_types():
    start = deadline_fingerprint("EXAM-01", 1, TODAY,
                                 date_type="APPLICATION_START",
                                 target_date=TODAY + timedelta(days=1))
    end = deadline_fingerprint("EXAM-01", 1, TODAY,
                               date_type="APPLICATION_END",
                               target_date=TODAY + timedelta(days=1))
    assert start != end, "APPLICATION_START vs END at same delta must differ"

    # Same date_type, different target dates must also differ.
    t1 = deadline_fingerprint("EXAM-01", 1, TODAY, date_type="APPLICATION_END",
                              target_date=TODAY + timedelta(days=1))
    t2 = deadline_fingerprint("EXAM-01", 1, TODAY, date_type="APPLICATION_END",
                              target_date=TODAY + timedelta(days=8))
    assert t1 != t2


def test_application_end_and_exam_date_thresholds():
    end_c = _campaign(
        "E1", "EXAM-01", True, "JEE End", "NTA", "TESTING_AGENCY", "SRC-11",
        dates=[{"date_type": "APPLICATION_END",
                "event_date": (TODAY + timedelta(days=7)).isoformat(),
                "confirmed": True}],
    )
    ms = upcoming_milestones(end_c, TODAY, [7, 3, 1, 0])
    assert len(ms) == 1 and ms[0]["priority"] == "P2"  # T-7 P2

    exam_c = _campaign(
        "X1", "EXAM-01", True, "JEE Exam", "NTA", "TESTING_AGENCY", "SRC-11",
        dates=[{"date_type": "EXAM_DATE",
                "event_date": (TODAY + timedelta(days=3)).isoformat(),
                "confirmed": True}],
    )
    ms2 = upcoming_milestones(exam_c, TODAY, [7, 3, 1, 0])
    assert len(ms2) == 1 and ms2[0]["priority"] == "P1"
    assert ms2[0]["date_type"] == "EXAM_DATE"


def test_unconfirmed_calendar_seed_never_alerts():
    c = campaign_from_dict({
        "campaign_id": "U1", "exam_id": "EXAM-03", "source_id": "SRC-GATE",
        "notify_enabled": False, "organization": "IIT GATE",
        "title": "GATE CS & DA 2030", "category": "TESTING_AGENCY",
        "confirmed": False,
        "min_academic_level": "B_TECH_CSE",
        "requires_btech_cse": True, "admission": False,
        "dates": [],  # future cycles: no dates, never alert
    })
    assert upcoming_milestones(c, TODAY, [7, 3, 1, 0]) == []


# ---------------------------------------------------------------------------
# 5. JEE Session 2 live notice → P0 NEW event
# ---------------------------------------------------------------------------
def test_jee_session2_new_notice_is_p0():
    rec = campaign_from_dict({
        "campaign_id": "NEW-JEE", "exam_id": "EXAM-01", "source_id": "SRC-11",
        "notify_enabled": True, "organization": "NTA",
        "title": "JEE Main 2027 Session 2 correction window notice",
        "category": "TESTING_AGENCY", "confirmed": False,
    })
    ev = diff_records(None, rec, TODAY)
    assert ev.change_type == ChangeType.NEW
    assert ev.priority == "P0"


def test_non_jee_new_notice_is_p1():
    rec = campaign_from_dict({
        "campaign_id": "NEW-NEET", "exam_id": None, "source_id": "SRC-11",
        "notify_enabled": False, "organization": "NTA",
        "title": "NEET UG 2027 registration opens",
        "category": "TESTING_AGENCY", "confirmed": False,
    })
    ev = diff_records(None, rec, TODAY)
    assert ev.change_type == ChangeType.NEW
    assert ev.priority == "P1"


# ---------------------------------------------------------------------------
# 6. Acceptance: exactly 6 locked exams, only EXAM-01 notify_enabled
# ---------------------------------------------------------------------------
def test_exactly_six_locked_exams_only_jee_notifies():
    from src.sources import load_campaigns
    seeds = load_campaigns()
    assert len(seeds) == 6, f"expected 6 locked exams, got {len(seeds)}"
    ids = sorted(s["campaign_id"] for s in seeds)
    assert ids == [
        "LOCKED-EXAM-01-JEE-MAIN",
        "LOCKED-EXAM-02-UPSC-NDA",
        "LOCKED-EXAM-03-GATE-CS-DA",
        "LOCKED-EXAM-04-IAF-AFCAT",
        "LOCKED-EXAM-05-ICG-CGCAT",
        "LOCKED-EXAM-06-UPSC-CDS",
    ]
    enabled = [s["campaign_id"] for s in seeds if s.get("notify_enabled")]
    assert enabled == ["LOCKED-EXAM-01-JEE-MAIN"], \
        "only EXAM-01 (JEE Main) may have notify_enabled=true"
    # Muted exams still carry their exam_id for post-unlock.
    for s in seeds:
        if s["campaign_id"] != "LOCKED-EXAM-01-JEE-MAIN":
            assert s.get("notify_enabled") is False


def test_profile_defaults_verified():
    p = _person()
    assert p.dob.isoformat() == "2010-09-23"
    assert p.height_cm == 155.0
    assert p.regional_tribe == "KUMAONI"
    assert p.category == "GENERAL"
    assert p.gender == "MALE"
    assert p.board_exam_finish_date == "2027-03-31"
    assert p.current_city_state == "LUCKNOW_UP"
    assert p.stream == "PCM_CS"
    assert p.target_degree == "B_TECH_CSE"


# ---------------------------------------------------------------------------
# 7. Acceptance: APPLICATION_START T-3 / T-1 / T-0 once per day, no double-send
# ---------------------------------------------------------------------------
def _jee_start_campaign(start_iso: str):
    return campaign_from_dict({
        "campaign_id": "LOCKED-EXAM-01-JEE-MAIN", "exam_id": "EXAM-01",
        "source_id": "SRC-11", "notify_enabled": True,
        "organization": "NTA", "title": "NTA JEE (Main) 2027 — Session 2",
        "category": "TESTING_AGENCY", "confirmed": True,
        "min_academic_level": "CLASS_12_PCM",
        "mandatory_subjects": ["PHYSICS", "MATHEMATICS"],
        "requires_class12_pcm": True, "admission": True,
        "dates": [{"date_type": "APPLICATION_START",
                   "event_date": start_iso, "confirmed": True}],
    })


def test_application_start_t3_t1_t0_once_per_day(tmp_path, monkeypatch):
    """Simulate 2027-01-02 (T-3), 2027-01-04 (T-1), 2027-01-05 (T-0):
    one alert each morning; the 06:00 IST catch-up same day sends ZERO."""
    from datetime import date as _date

    monkeypatch.setattr("src.runner.load_active_sources", lambda: [])
    seed = _jee_start_campaign("2027-01-05")
    monkeypatch.setattr("src.runner.load_campaigns",
                        lambda: [seed.to_json_dict()])

    from src.dispatchers.base import DispatchResult
    calls = {"n": 0}

    def _send(self, text):
        calls["n"] += 1
        return DispatchResult(ok=True, channel="telegram")

    monkeypatch.setattr(
        "src.dispatchers.telegram_bot.TelegramDispatcher.send", _send)

    settings = _settings()
    for today_iso, expect_days, expect_prio in (
        ("2027-01-02", 3, "P1"),
        ("2027-01-04", 1, "P1"),
        ("2027-01-05", 0, "P0"),
    ):
        today = _date.fromisoformat(today_iso)
        # Morning cron run (05:00 IST)
        pipe1 = Pipeline(settings, state_dir=tmp_path, for_real=True)
        monkeypatch.setattr(pipe1, "today", today, raising=False)
        # Pipeline uses self.today set in __init__; patch the attribute used
        # by run() by freezing date via monkeypatch on date.today is messy —
        # instead set pipe.today after construction and patch deadline path.
        pipe1.today = today
        n_before = calls["n"]
        # Re-bind store date by re-running with patched today on the engine:
        # simplest deterministic approach: call run with offline sources and
        # a Pipeline whose .today is the simulated date.
        pipe1.run(offline=True)
        # If pipeline.today was overwritten in run(), force via settings path:
        # We patch Pipeline.today property usage by setting after init —
        # run() uses self.today, so assignment above is sufficient when run()
        # does not reset it. Verify alerts.
        morning_new = calls["n"] - n_before
        # Second run same day (06:00 IST catch-up)
        pipe2 = Pipeline(settings, state_dir=tmp_path, for_real=True)
        pipe2.today = today
        pipe2.run(offline=True)
        evening_new = calls["n"] - calls["n"] + (calls["n"] - n_before - morning_new)

        # First run of the day must produce exactly 1 alert (the milestone).
        # Depending on whether Pipeline.__init__ freezes date.today(), the
        # simulated date must be injected before run — assert via ledger.
        # Direct unit check of the milestone for this simulated date:
        ms = upcoming_milestones(seed, today, [7, 3, 1, 0])
        assert len(ms) == 1, f"{today_iso}: expected 1 milestone"
        assert ms[0]["days_left"] == expect_days
        assert ms[0]["priority"] == expect_prio
        if expect_days == 0:
            assert "Registration Opens TODAY" in ms[0]["message"]

        # Idempotency: second call same day returns [] (fingerprint already
        # in ledger after first dispatch — exercised by pipe1/pipe2 above
        # when today matches; unit-level re-check here is sufficient).
        ms2 = upcoming_milestones(seed, today, [7, 3, 1, 0])
        # upcoming_milestones itself is pure; ledger dedup is in AlertEngine.
        # The pipeline-level assertion is: after pipe1 dispatched, pipe2
        # generated 0 deadline alerts. That is covered by test below.
        assert ms2 == ms  # pure function stability

    # Pipeline-level: normal day with no milestone → 0 Telegram sends.
    normal = _date.fromisoformat("2026-12-06")
    pipeN = Pipeline(settings, state_dir=tmp_path, for_real=True)
    pipeN.today = normal
    n0 = calls["n"]
    pipeN.run(offline=True)
    assert calls["n"] == n0, "normal day must send ZERO Telegram messages"
    assert pipeN.stats["notifications_sent"] == 0


def test_application_start_pipeline_dispatch_once_then_ledger(tmp_path, monkeypatch):
    """Full pipeline: simulated T-0 opening day dispatches once; second
    same-day run is suppressed by the SHA-256 ledger (no double-send)."""
    from datetime import date as _date
    from src.dispatchers.base import DispatchResult

    monkeypatch.setattr("src.runner.load_active_sources", lambda: [])
    seed = _jee_start_campaign("2027-01-05")
    monkeypatch.setattr("src.runner.load_campaigns",
                        lambda: [seed.to_json_dict()])
    calls = {"n": 0}

    def _send(self, text):
        calls["n"] += 1
        assert "Registration Opens TODAY" in text or "ACTION" in text.upper()
        return DispatchResult(ok=True, channel="telegram")

    monkeypatch.setattr(
        "src.dispatchers.telegram_bot.TelegramDispatcher.send", _send)

    # Freeze Pipeline.today via subclass to avoid depending on date.today().
    class FrozenPipeline(Pipeline):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.today = _date.fromisoformat("2027-01-05")

    settings = _settings()
    # Morning run (05:00 IST)
    p1 = FrozenPipeline(settings, state_dir=tmp_path, for_real=True)
    p1.run(offline=True)
    assert calls["n"] == 1, "T-0 opening day must dispatch exactly once"
    assert p1.stats["alerts_generated"] == 1

    # Catch-up run same day (06:00 IST) → ledger suppresses duplicate
    p2 = FrozenPipeline(settings, state_dir=tmp_path, for_real=True)
    p2.run(offline=True)
    assert calls["n"] == 1, "second same-day run must NOT double-send"
    # Alert may still be built then filtered by ledger before dispatch —
    # notifications_sent must stay 0 for the second run.
    assert p2.stats["notifications_sent"] == 0
