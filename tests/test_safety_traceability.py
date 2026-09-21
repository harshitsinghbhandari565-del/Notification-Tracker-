# =============================================================================
# Information-safety & traceability tests (task §32, §33).
# Important recruitment info MUST carry an official source link; unconfirmed
# calendar seeds must never generate deadline alerts; nothing is fabricated.
# =============================================================================
from __future__ import annotations

from datetime import date, timedelta

from src.campaign import campaign_from_dict
from src.core.alert_engine import AlertEngine
from src.core.change_detector import ChangeEvent
from src.models import ChangeType
from src.storage.json_store import JSONStore


def test_new_alert_carries_official_link(tmp_path):
    store = JSONStore(tmp_path)
    engine = AlertEngine(store)
    c = campaign_from_dict({
        "campaign_id": "C1", "source_id": "SRC-01", "organization": "UPSC",
        "title": "Fresh campaign", "official_pdf_url": "https://upsc.gov.in/x.pdf",
        "application_url": "https://upsconline.nic.in", "confirmed": True,
    })
    ev = diff_new(c)
    alerts = engine.build_alerts(ev, c)
    assert alerts, "NEW alert expected"
    a = alerts[0]
    assert a.official_pdf_url.startswith("https://upsc.gov.in")
    assert a.application_url == "https://upsconline.nic.in"


def test_unconfirmed_seed_never_alerts_at_milestone(tmp_path):
    """Calendar-tracked (unconfirmed) campaigns cannot emit deadline alerts."""
    store = JSONStore(tmp_path)
    engine = AlertEngine(store)
    c = campaign_from_dict({
        "campaign_id": "SEED", "source_id": "SRC-01", "organization": "UPSC",
        "title": "Unconfirmed calendar seed", "confirmed": False,
        "dates": [{"date_type": "APPLICATION_END",
                   "event_date": (date.today() + timedelta(days=7)).isoformat(),
                   "confirmed": False}],
    })
    ev = ChangeEvent(
        campaign_id="SEED", source_id="SRC-01", title="seed",
        change_type=ChangeType.DEADLINE_APPROACHING, priority="P2", summary="x")
    assert engine.build_alerts(ev, c) == []


def test_no_fabricated_vacancies_or_dates():
    """Discovering a record from scarce text must yield empty structured facts,
    not invented ones."""
    from src.fingerprint import record_fingerprint
    from src.campaign import Campaign
    c = Campaign(campaign_id=record_fingerprint("Some notice", "SRC-01", None),
                 source_id="SRC-01", organization="UPSC", title="Some notice")
    assert c.total_vacancies is None
    assert c.application_end_date() is None
    assert c.dates == []


def test_every_change_status_is_a_valid_enum():
    """The handoff's status vocabulary (§7/§16) is fully represented."""
    expected = {"NEW", "CHANGED", "DEADLINE_APPROACHING", "DEADLINE_EXTENDED",
                "DEADLINE_CLOSED", "POSTPONED", "CANCELLED", "CORRIGENDUM",
                "ADDENDUM", "ADMIT_CARD_RELEASED", "RESULT_RELEASED",
                "NO_CHANGE", "SOURCE_UNAVAILABLE", "REQUIRES_VERIFICATION"}
    actual = {m.value for m in ChangeType}
    assert expected == actual


def diff_new(c):
    return ChangeEvent(campaign_id=c.campaign_id, source_id=c.source_id,
                       title=c.title, change_type=ChangeType.NEW,
                       priority="P1", summary=f"New: {c.title}")
