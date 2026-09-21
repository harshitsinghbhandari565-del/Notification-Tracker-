# =============================================================================
# Deadline countdown audit (PROJECT_HANDOFF.md §7 STAGE 4).
# Emits alerts STRICTLY at milestone crossings: 7, 3, and 1 days before a
# relevant date. Idempotent via SHA-256 deadline fingerprints.
# =============================================================================
from __future__ import annotations

from datetime import date
from typing import Iterable

from ..campaign import Campaign
from ..fingerprint import deadline_fingerprint
from ..models import ChangeType


def upcoming_milestones(
    campaign: Campaign,
    today: date,
    thresholds: Iterable[int] = (7, 3, 1),
) -> list[dict]:
    """Return the milestone alert for a campaign whose next actionable date
    falls on an exact threshold crossing today; otherwise an empty list."""
    target = campaign.next_actionable_date(today)
    if target is None:
        return []
    delta = (target - today).days
    allowed = set(thresholds)
    if delta not in allowed or delta < 0:
        return []

    end = campaign.application_end_date()
    date_type = "APPLICATION_END" if end == target else "EXAM_DATE"
    return [{
        "campaign_id": campaign.campaign_id,
        "title": campaign.title,
        "date_type": date_type,
        "target_date": target.isoformat(),
        "days_left": delta,
        "threshold": delta,
        "fingerprint": deadline_fingerprint(campaign.campaign_id, delta, today),
        "change_type": ChangeType.DEADLINE_APPROACHING,
        "priority": "P0" if delta <= 1 else ("P1" if delta <= 3 else "P2"),
    }]


def closed_campaigns(campaigns: Iterable[Campaign], today: date) -> list[Campaign]:
    """Campaigns whose application window has ended but that are still ACTIVE."""
    closed = []
    for c in campaigns:
        end = c.application_end_date()
        if end and end < today and c.status.value == "ACTIVE":
            closed.append(c)
    return closed
