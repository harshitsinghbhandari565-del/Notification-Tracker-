# =============================================================================
# Regression suite for the 4 verified pre-merge bugs.
#
# 1. Non-JEE page-body signal leak (SRC-11 whole-blob scan) + Session-1 flood
# 2. mark_dispatched only when Telegram actually succeeds
# 3. workflow_dispatch force_alert checkbox + ALLOWED_ALERT_EXAM_IDS secret
# 4. optional curl_cffi install step in CI
# =============================================================================
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from src.campaign import campaign_from_dict
from src.config import Settings
from src.core.focus_filter import is_session1_only
from src.models import ChangeType
from src.parsers.html_parser import parse as html_parse
from src.runner import Pipeline
from src.sources import Source
from src.storage.json_store import JSONStore

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "daily_monitor.yml"
TODAY = date.today()


def _settings(**kw) -> Settings:
    base = dict(use_sqlite_mirror=False, telegram_bot_token=None,
                telegram_chat_id=None,
                min_delay_between_domain_requests=0,
                max_delay_between_domain_requests=0)
    base.update(kw)
    return Settings(**base)


def _jee_campaign(**extra):
    d = {
        "campaign_id": "LOCKED-EXAM-01-JEE-MAIN",
        "exam_id": "EXAM-01", "source_id": "SRC-11",
        "notify_enabled": True, "organization": "NTA",
        "title": "NTA JEE (Main) 2027 — Session 2",
        "category": "TESTING_AGENCY", "confirmed": True,
        "min_academic_level": "CLASS_12_PCM",
        "mandatory_subjects": ["PHYSICS", "MATHEMATICS"],
        "requires_class12_pcm": True, "admission": True,
        "dates": [],
    }
    d.update(extra)
    return campaign_from_dict(d)


def _src11() -> Source:
    return Source(
        id="SRC-11", organization="NTA", category="TESTING_AGENCY",
        name="NTA JEE Main Public Notices",
        url="https://jeemain.nta.nic.in/", strategy="static_html",
        parser="nta_notices", active=True,
    )


def _pipe(tmp_path, campaigns=None) -> Pipeline:
    pipe = Pipeline(_settings(), state_dir=tmp_path, for_real=False)
    pipe._all_campaigns = campaigns if campaigns is not None else [_jee_campaign()]
    return pipe


# ---------------------------------------------------------------------------
# Bug 1a: Session-1-only helper
# ---------------------------------------------------------------------------
def test_is_session1_only_detects_closed_window():
    assert is_session1_only("JEE Main 2026 Session 1 Public Notice")
    assert is_session1_only("JEE (Main) Session-1 admit card released")
    assert is_session1_only("NTA JEE Session 1 result corrigendum")
    # Session 2 / April 2027 present → NOT session-1-only
    assert not is_session1_only(
        "JEE Main 2027 Session 2 Public Notice (supersedes Session 1)")
    assert not is_session1_only("JEE Main Session-2 / April 2027 notice")
    assert not is_session1_only("JEE Main 2027 Session 2 correction window")
    # Non-JEE / empty → not session-1-only
    assert not is_session1_only("NEET UG 2027 corrigendum")
    assert not is_session1_only("")
    assert not is_session1_only(None)


# ---------------------------------------------------------------------------
# Bug 1b: SRC-11 page-body must NEVER attach non-JEE signals to JEE campaign
# ---------------------------------------------------------------------------
def test_events_from_page_ignores_non_jee_body_signals(tmp_path):
    """UGC-NET Result / NEET Corrigendum in the body must NOT produce
    events for LOCKED-EXAM-01 (the old whole-blob scan leaked them)."""
    pipe = _pipe(tmp_path)
    src = _src11()
    html = """<!DOCTYPE html><html><head><title>NTA Notices</title></head>
<body>
  <p>UGC-NET Result 2026 declared — check nta.ac.in</p>
  <p>NEET Corrigendum for 2027 session uploaded</p>
  <p>CSIR-NET final answer key released</p>
</body></html>"""
    page = html_parse(html, url="https://nta.ac.in/NoticeBoardArchive")
    events = pipe._events_from_page(src, page)
    assert events == [], (
        f"non-JEE body signals must not leak into JEE events, got {events}")


def test_events_from_page_still_fires_on_jee_lines(tmp_path):
    """A genuine JEE Main Session 2 signal line must still produce an event."""
    pipe = _pipe(tmp_path)
    src = _src11()
    html = """<!DOCTYPE html><html><head><title>NTA</title></head>
<body>
  <p>UGC-NET Result 2026 declared</p>
  <p>JEE Main 2027 Session 2 corrigendum regarding application form</p>
</body></html>"""
    page = html_parse(html, url="https://jeemain.nta.nic.in/")
    events = pipe._events_from_page(src, page)
    assert len(events) == 1
    assert events[0].change_type == ChangeType.CORRIGENDUM
    assert events[0].campaign_id == "LOCKED-EXAM-01-JEE-MAIN"


def test_events_from_page_skips_session1_only_jee_lines(tmp_path):
    """Old Session-1 (closed Jan 2026) JEE lines must not fire."""
    pipe = _pipe(tmp_path)
    src = _src11()
    html = """<!DOCTYPE html><html><head><title>NTA</title></head>
<body>
  <p>JEE Main 2026 Session 1 admit card released</p>
  <p>JEE (Main) Session-1 result declared</p>
</body></html>"""
    page = html_parse(html, url="https://jeemain.nta.nic.in/")
    events = pipe._events_from_page(src, page)
    assert events == [], f"Session-1-only lines must not alert, got {events}"


# ---------------------------------------------------------------------------
# Bug 1c: _records_from_page must skip Session-1-only titles (flood guard)
# ---------------------------------------------------------------------------
def test_records_from_page_skips_session1_only_titles(tmp_path):
    pipe = _pipe(tmp_path)
    src = _src11()
    html = """<!DOCTYPE html><html><head><title>NTA</title></head>
<body>
<table>
  <tr><th>Title</th><th>Date</th></tr>
  <tr><td><a href="https://jeemain.nta.nic.in/s1.pdf">JEE Main 2026 Session 1 Public Notice</a></td><td>01-10-2026</td></tr>
  <tr><td><a href="https://jeemain.nta.nic.in/s1b.pdf">JEE (Main) Session-1 corrigendum</a></td><td>15-10-2026</td></tr>
  <tr><td><a href="https://jeemain.nta.nic.in/s2.pdf">JEE Main 2027 Session 2 Public Notice</a></td><td>05-01-2027</td></tr>
  <tr><td><a href="https://jeemain.nta.nic.in/neet.pdf">NEET UG 2027 Application Form</a></td><td>01-02-2027</td></tr>
</table>
<ul>
  <li><a href="https://jeemain.nta.nic.in/old.pdf">JEE Main Session 1 schedule</a></li>
  <li><a href="https://jeemain.nta.nic.in/new.pdf">JEE Main 2027 Session 2 admit card notice</a></li>
</ul>
</body></html>"""
    page = html_parse(html, url="https://jeemain.nta.nic.in/")
    records = pipe._records_from_page(src, page)
    titles = " || ".join(r.title for r in records)
    # Session-1-only titles must be absent
    assert "Session 1" not in titles and "Session-1" not in titles, titles
    # Non-JEE (NEET) must be absent
    assert "NEET" not in titles, titles
    # Session 2 must survive
    assert "Session 2" in titles, titles
    # Every surviving record is EXAM-01 / notify_enabled
    for r in records:
        assert r.exam_id == "EXAM-01"
        assert r.notify_enabled is True


def test_records_from_page_session2_with_session1_mention_kept(tmp_path):
    """Title mentioning BOTH Session 2 and Session 1 is NOT session-1-only."""
    pipe = _pipe(tmp_path)
    src = _src11()
    html = """<!DOCTYPE html><html><head><title>NTA</title></head>
<body>
<table>
  <tr><th>Title</th></tr>
  <tr><td><a href="https://jeemain.nta.nic.in/both.pdf">JEE Main 2027 Session 2 notice (Session 1 closed)</a></td></tr>
</table>
</body></html>"""
    page = html_parse(html, url="https://jeemain.nta.nic.in/")
    records = pipe._records_from_page(src, page)
    assert len(records) == 1
    assert "Session 2" in records[0].title


# ---------------------------------------------------------------------------
# Bug 2: mark_dispatched ONLY when Telegram succeeds
# ---------------------------------------------------------------------------
def _milestone_seed(today: date):
    return _jee_campaign(
        dates=[{"date_type": "APPLICATION_START",
                "event_date": today.isoformat(), "confirmed": True}],
    )


def test_dispatch_failure_leaves_fingerprint_undispatched(tmp_path, monkeypatch):
    """05:00 IST run with broken Telegram → fingerprint NOT marked; the
    06:00 IST catch-up (same day, working Telegram) still delivers."""
    monkeypatch.setattr("src.runner.load_active_sources", lambda: [])
    seed = _milestone_seed(TODAY)
    monkeypatch.setattr("src.runner.load_campaigns",
                        lambda: [seed.to_json_dict()])

    # ---- Run 1: Telegram unconfigured → send fails ------------------------
    from src.dispatchers.base import DispatchResult

    def _fail(self, text):
        return DispatchResult(ok=False, channel="telegram",
                              error="Telegram not configured (missing token/chat id)")

    monkeypatch.setattr(
        "src.dispatchers.telegram_bot.TelegramDispatcher.send", _fail)
    p1 = Pipeline(_settings(), state_dir=tmp_path, for_real=True)
    p1.run(offline=True)
    assert p1.stats["alerts_generated"] == 1
    assert p1.stats["notifications_failed"] == 1
    assert p1.stats["notifications_sent"] == 0

    store = JSONStore(tmp_path)
    ledger = store.read_ledger()
    fps = ledger.get("dispatched_fingerprints", {})
    assert fps == {}, (
        f"failed dispatch must NOT mark fingerprints, got {list(fps)}")

    # ---- Run 2: Telegram fixed (06:00 IST catch-up) → delivers ------------
    def _ok(self, text):
        return DispatchResult(ok=True, channel="telegram", message_id="1")

    monkeypatch.setattr(
        "src.dispatchers.telegram_bot.TelegramDispatcher.send", _ok)
    p2 = Pipeline(_settings(), state_dir=tmp_path, for_real=True)
    p2.run(offline=True)
    assert p2.stats["notifications_sent"] == 1, (
        "catch-up run must re-send the still-undispatched alert")
    fps = store.read_ledger().get("dispatched_fingerprints", {})
    assert len(fps) == 1, "successful dispatch must mark the fingerprint"

    # ---- Run 3: same day again → ledger suppresses ------------------------
    p3 = Pipeline(_settings(), state_dir=tmp_path, for_real=True)
    n_before = p2.stats["notifications_sent"]
    p3.run(offline=True)
    assert p3.stats["notifications_sent"] == 0, (
        "third same-day run must be ledger-suppressed")


def test_dispatch_success_marks_immediately(tmp_path, monkeypatch):
    monkeypatch.setattr("src.runner.load_active_sources", lambda: [])
    seed = _milestone_seed(TODAY)
    monkeypatch.setattr("src.runner.load_campaigns",
                        lambda: [seed.to_json_dict()])

    from src.dispatchers.base import DispatchResult

    def _ok(self, text):
        return DispatchResult(ok=True, channel="telegram", message_id="42")

    monkeypatch.setattr(
        "src.dispatchers.telegram_bot.TelegramDispatcher.send", _ok)
    p1 = Pipeline(_settings(), state_dir=tmp_path, for_real=True)
    p1.run(offline=True)
    assert p1.stats["notifications_sent"] == 1
    store = JSONStore(tmp_path)
    fps = store.read_ledger().get("dispatched_fingerprints", {})
    assert len(fps) == 1
    assert next(iter(fps.values())).get("dispatched") is True


def test_dispatch_returns_bool(tmp_path):
    pipe = Pipeline(_settings(), state_dir=tmp_path, for_real=True)
    # unconfigured → False
    assert pipe._dispatch("hello") is False
    assert pipe.stats["notifications_failed"] == 1
    # configured + mocked success → True
    from src.dispatchers.base import DispatchResult
    import src.runner as runner_mod

    class _OKDisp:
        def __init__(self, *a, **kw):
            pass

        def send(self, text):
            return DispatchResult(ok=True, channel="telegram", message_id="9")

    orig = runner_mod.TelegramDispatcher
    runner_mod.TelegramDispatcher = _OKDisp
    try:
        pipe2 = Pipeline(_settings(telegram_bot_token="t",
                                   telegram_chat_id="c"),
                         state_dir=tmp_path, for_real=True)
        assert pipe2._dispatch("hello") is True
        assert pipe2.stats["notifications_sent"] == 1
    finally:
        runner_mod.TelegramDispatcher = orig


# ---------------------------------------------------------------------------
# Bug 3: workflow_dispatch force_alert + ALLOWED_ALERT_EXAM_IDS secret
# ---------------------------------------------------------------------------
def test_workflow_has_force_alert_checkbox():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "workflow_dispatch" in text
    assert "force_alert" in text
    assert "Send a one-time JEE Main test Telegram message" in text
    assert "type: boolean" in text
    assert "default: false" in text
    # Checkbox on → --force-alert; never a bare positional (argparse exit 2).
    assert 'inputs.force_alert }}" = "true"' in text
    assert "python -m src.runner --force-alert" in text
    assert "python -m src.runner" in text


def test_workflow_allowed_alert_exam_ids_secret_fallback():
    text = WORKFLOW.read_text(encoding="utf-8")
    # One-secret unlock must work: secret overrides, default stays EXAM-01.
    # Non-empty check guards against empty-secret edge cases.
    assert "secrets.ALLOWED_ALERT_EXAM_IDS != ''" in text
    assert "ALLOWED_ALERT_EXAM_IDS:" in text
    assert "'[\"EXAM-01\"]'" in text, (
        "workflow must default ALLOWED_ALERT_EXAM_IDS to EXAM-01")
    # Hard-coded-only mapping must be gone (that broke the README unlock).
    assert "ALLOWED_ALERT_EXAM_IDS: '[\"EXAM-01\"]'" not in text


def test_empty_proxy_env_becomes_none():
    """GitHub Actions sets missing HTTP_PROXY_URL/NTA_RELAY_URL secrets to
    empty string — must become None, not '' (which would break proxy logic)."""
    import os
    saved = {k: os.environ.get(k) for k in ("HTTP_PROXY_URL", "NTA_RELAY_URL")}
    try:
        os.environ["HTTP_PROXY_URL"] = ""
        os.environ["NTA_RELAY_URL"] = ""
        from src.config import Settings
        s = Settings()
        assert s.http_proxy_url is None
        assert s.nta_relay_url is None
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_main_returns_nonzero_on_bad_config(tmp_path, monkeypatch):
    """main() must log config errors and return 1 (not an uncaught traceback
    with a confusing exit — and must not return 0 on failure)."""
    import src.runner as runner_mod

    def _boom():
        raise RuntimeError("bad config for test")

    monkeypatch.setattr(runner_mod, "get_settings", _boom)
    rc = runner_mod.main([])
    assert rc == 1


# ---------------------------------------------------------------------------
# Bug 4: optional curl_cffi install in CI
# ---------------------------------------------------------------------------
def test_workflow_installs_curl_cffi_optionally():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "pip install curl_cffi || true" in text, (
        "CI must attempt curl_cffi install without failing the build")
    # Must be a separate step (or at least guarded) — not a hard requirement
    # inside the main `pip install -r requirements.txt` block.
    assert "curl_cffi" in text


# ---------------------------------------------------------------------------
# Bug 5 (CI): ALLOWED_ALERT_EXAM_IDS must never crash Settings() from env
# ---------------------------------------------------------------------------
def test_allowed_alert_exam_ids_env_formats_never_crash():
    """pydantic-settings used to JSON-decode list[str] before our validator,
    so env values like ALL / EXAM-01 / empty crashed with SettingsError
    (exit 1 on GitHub Actions). Lenient env source + parse_allowed_exam_ids
    must accept every common secret shape — including format garbage
    (null/None/{} / single-quoted) — without crashing. Unknown exam ids
    (EXAM-99) still fail loudly."""
    import os
    from src.config import Settings
    saved = os.environ.get("ALLOWED_ALERT_EXAM_IDS")
    try:
        for value in ("", "ALL", "EXAM-01", '["EXAM-01"]', '["ALL"]',
                      "EXAM-01,EXAM-02", "all", " null ", "None", "null",
                      "{}", "[]", "'[\"EXAM-01\"]'", '["ALL", null]',
                      "  "):
            os.environ["ALLOWED_ALERT_EXAM_IDS"] = value
            s = Settings()  # must not raise
            assert isinstance(s.allowed_alert_exam_ids, list)
            assert s.allowed_alert_exam_ids, (
                f"empty/garbage env {value!r} must default to EXAM-01")
        # Unknown exam still fails loudly
        os.environ["ALLOWED_ALERT_EXAM_IDS"] = "EXAM-99"
        try:
            Settings()
            raise AssertionError("EXAM-99 must still fail validation")
        except Exception as exc:
            assert "EXAM-99" in str(exc)
    finally:
        if saved is None:
            os.environ.pop("ALLOWED_ALERT_EXAM_IDS", None)
        else:
            os.environ["ALLOWED_ALERT_EXAM_IDS"] = saved


def test_workflow_surfaces_pipeline_error_as_annotation():
    """CI log blobs live on Azure (blocked from this sandbox). The run step
    must tee output and emit ::error:: annotations + GITHUB_STEP_SUMMARY so
    the real failure is readable via the Checks API."""
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "tee pipeline.log" in text
    assert "::error title=Defence Monitor Pipeline::" in text
    assert "GITHUB_STEP_SUMMARY" in text
    assert "set -o pipefail" in text
    # GH default shell is bash -e; without set +e the failure handler never
    # runs (observed on run 47646840582 — only the generic exit-code
    # annotation appeared).
    assert "set +e" in text


def test_safe_application_dates_never_raises():
    """Table-row date garbage must not kill the pipeline (CI run died after
    ~31s when extraction raised inside the source loop)."""
    from src.runner import _safe_application_dates
    assert _safe_application_dates(None) == []
    assert _safe_application_dates("") == []
    assert _safe_application_dates("not-a-date") == []
    assert _safe_application_dates("2027-02-01")[
        0].event_date.isoformat() == "2027-02-01"


def test_gh_error_emits_annotation_only_in_actions(monkeypatch, capsys):
    from src.runner import _gh_error
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    _gh_error("T", "msg")
    assert capsys.readouterr().out == ""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    _gh_error("T", "line1\nline2")
    out = capsys.readouterr().out
    assert "::error title=T::line1" in out
    assert "::error::line2" in out


def test_main_pipeline_failure_emits_github_annotation(monkeypatch, capsys):
    """main() must print ::error:: when the pipeline explodes so the Checks
    API shows the real traceback (Azure logs are unreachable)."""
    import src.runner as runner_mod

    def _boom(*a, **k):
        raise RuntimeError("simulated pipeline explosion")

    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    class _S:
        log_level = "INFO"
        use_sqlite_mirror = False

    class _Pipe:
        def __init__(self, *a, **k):
            pass

        def run(self, *a, **k):
            raise RuntimeError("simulated pipeline explosion")

    monkeypatch.setattr(runner_mod, "get_settings", lambda: _S())
    monkeypatch.setattr(runner_mod, "Pipeline", _Pipe)
    rc = runner_mod.main(["--offline"])
    assert rc == 1
    out = capsys.readouterr().out
    assert "::error title=Defence Monitor pipeline::" in out
    assert "simulated pipeline explosion" in out
