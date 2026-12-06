# =============================================================================
# Deadline countdown audit (PROJECT_HANDOFF.md §7 STAGE 4).
# Emits alerts STRICTLY at milestone crossings. Idempotent via SHA-256
# deadline fingerprints that include date_type + threshold.
#
# JEE Main Session 2 milestone map (confirmed dates, NTA Bulletin 24 Oct 2026):
#   APPLICATION_START 2027-01-05 : T-3, T-1, T-0 (P0 on opening day)
#   APPLICATION_END   2027-02-03 : T-7, T-3, T-1, T-0 (P0 on last day)
#   CITY_INTIMATION   2027-03-12 : T-1, T-0
#   ADMIT_CARD        2027-03-25 : T-1, T-0
#   EXAM_DATE         2027-04-02 : T-3, T-1
# Generic APPLICATION_END campaigns keep the legacy (7,3,1) crossings plus
# T-0 so existing behaviour/tests remain intact.
# =============================================================================
from __future__ import annotations

from datetime import date
from typing import Iterable

from ..campaign import Campaign
from ..fingerprint import deadline_fingerprint
from ..models import ChangeType

# date_type -> {days_before: priority}
MILESTONE_MAP: dict[str, dict[int, str]] = {
    "APPLICATION_START": {3: "P1", 1: "P1", 0: "P0"},
    "APPLICATION_END": {7: "P2", 3: "P1", 1: "P0", 0: "P0"},
    "CITY_INTIMATION": {1: "P1", 0: "P0"},
    "ADMIT_CARD": {1: "P1", 0: "P0"},
    "EXAM_DATE": {3: "P1", 1: "P1"},
}

_GENERIC_MAP: dict[int, str] = {7: "P2", 3: "P1", 1: "P0", 0: "P0"}

# Human messages for the JEE Main Session 2 opening/closing days.
_MILESTONE_MESSAGES: dict[tuple[str, int], str] = {
    ("APPLICATION_START", 0):
        "🟢 JEE Main 2027 Session 2 Registration Opens TODAY on jeemain.nta.nic.in!",
    ("APPLICATION_END", 0):
        "🔴 LAST DAY: JEE Main 2027 Session 2 Registration Closes Tonight at 11:50 PM IST!",
    ("CITY_INTIMATION", 0):
        "🟢 JEE Main 2027 Session 2 City Intimation Slip released today — check jeemain.nta.nic.in!",
    ("ADMIT_CARD", 0):
        "🟢 JEE Main 2027 Session 2 Admit Card released today — download from jeemain.nta.nic.in!",
}


def upcoming_milestones(
    campaign: Campaign,
    today: date,
    thresholds: Iterable[int] | None = None,
) -> list[dict]:
    """Return milestone alerts whose exact crossing falls today.

    `thresholds` is accepted for backward compatibility; when supplied it
    restricts APPLICATION_END crossings to the given set (legacy callers).
    All other date types always use MILESTONE_MAP.
    """
    out: list[dict] = []
    legacy = set(thresholds) if thresholds is not None else None
    for d in campaign.dates:
        date_type = (d.date_type or "").upper()
        mapping = MILESTONE_MAP.get(date_type, _GENERIC_MAP)
        if date_type == "APPLICATION_END" and legacy is not None:
            mapping = {k: v for k, v in mapping.items() if k in legacy}
        delta = (d.event_date - today).days
        if delta not in mapping:
            continue
        priority = mapping[delta]
        message = _MILESTONE_MESSAGES.get((date_type, delta)) or (
            f"Deadline approaching: {delta} days until "
            f"{date_type.replace('_', ' ').title()} on {d.event_date.isoformat()}."
        )
        out.append({
            "campaign_id": campaign.campaign_id,
            "title": campaign.title,
            "date_type": date_type,
            "target_date": d.event_date.isoformat(),
            "days_left": delta,
            "threshold": delta,
            "fingerprint": deadline_fingerprint(
                campaign.campaign_id, delta, today,
                date_type=date_type, target_date=d.event_date.isoformat()),
            "change_type": ChangeType.DEADLINE_APPROACHING,
            "priority": priority,
            "message": message,
        })
    return out


def closed_campaigns(campaigns: Iterable[Campaign], today: date) -> list[Campaign]:
    """Campaigns whose application window has ended but that are still ACTIVE."""
    closed = []
    for c in campaigns:
        end = c.application_end_date()
        if end and end < today and c.status.value == "ACTIVE":
            closed.append(c)
    return closed
