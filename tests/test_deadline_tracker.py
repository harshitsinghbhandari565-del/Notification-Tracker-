# =============================================================================
# Deadline milestone audit tests (handoff §7 STAGE 4 — exact crossings).
# =============================================================================
from __future__ import annotations

from datetime import date

from src.campaign import campaign_from_dict
from src.core.deadline_tracker import closed_campaigns, upcoming_milestones


def _campaign(end_iso: str) -> "Campaign":
    return campaign_from_dict({
        "campaign_id": "C1", "source_id": "SRC-01", "organization": "UPSC",
        "title": "NC Test", "category": "OFFICER", "confirmed": True,
        "dates": [{"date_type": "APPLICATION_END", "event_date": end_iso,
                   "confirmed": True}],
    })


def test_milestone_exactly_seven_days():
    c = _campaign("2026-09-28")
    ms = upcoming_milestones(c, date(2026, 9, 21))  # exactly 7 days out
    assert len(ms) == 1
    assert ms[0]["days_left"] == 7
    assert ms[0]["priority"] == "P2"


def test_milestone_exactly_three_days():
    c = _campaign("2026-09-24")
    ms = upcoming_milestones(c, date(2026, 9, 21))
    assert len(ms) == 1 and ms[0]["days_left"] == 3
    assert ms[0]["priority"] == "P1"


def test_milestone_exactly_one_day():
    c = _campaign("2026-09-22")
    ms = upcoming_milestones(c, date(2026, 9, 21))
    assert len(ms) == 1 and ms[0]["days_left"] == 1
    assert ms[0]["priority"] == "P0"


def test_no_milestone_off_boundary_days():
    # 5 days out is NOT a milestone crossing → no alert
    c = _campaign("2026-09-26")
    assert upcoming_milestones(c, date(2026, 9, 21)) == []
    # 2 days out → no alert
    c2 = _campaign("2026-09-23")
    assert upcoming_milestones(c2, date(2026, 9, 21)) == []


def test_idempotent_fingerprint():
    c = _campaign("2026-09-28")
    m1 = upcoming_milestones(c, date(2026, 9, 21))
    m2 = upcoming_milestones(c, date(2026, 9, 21))
    assert m1 and m1[0]["fingerprint"] == m2[0]["fingerprint"]


def test_past_deadline_no_milestone():
    c = _campaign("2026-09-01")  # already past
    assert upcoming_milestones(c, date(2026, 9, 21)) == []


def test_closed_campaigns_detected():
    active = _campaign("2026-09-01")
    assert [c.campaign_id for c in closed_campaigns([active], date(2026, 9, 21))] == ["C1"]
