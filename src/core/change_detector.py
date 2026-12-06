# =============================================================================
# Differential / change-detection engine (PROJECT_HANDOFF.md §7).
#
# Layered: (1) content-hash no-op → (2) structured field diff → (3) event
# keywords → (4) deadline milestone audit (see deadline_tracker.py).
# Statuses come from the handoff's exact vocabulary (models.ChangeType).
# =============================================================================
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from ..campaign import Campaign
from ..models import ChangeType
from ..parsers.regex_engine import classify_signals, signal_present


@dataclass
class ChangeEvent:
    campaign_id: str
    source_id: str
    title: str
    change_type: ChangeType
    priority: str = "P2"
    summary: str = ""
    details: dict = field(default_factory=dict)
    alert: bool = True  # suppress cosmetic/no-op events


def diff_records(
    previous: Optional[Campaign],
    incoming: Campaign,
    today: Optional[date] = None,
) -> ChangeEvent:
    """Compare previous vs incoming structured records; classify the change."""
    today = today or date.today()
    if previous is None:
        # JEE Main Session 2 live notices are P0 (opening/correction/etc.).
        _jee_hot = ("session 2", "session-2", "april 2027", "application",
                    "public notice", "correction", "city intimation",
                    "admit card", "extension", "corrigendum")
        _is_jee_hot = (
            getattr(incoming, "exam_id", None) == "EXAM-01"
            or incoming.source_id == "SRC-11"
        ) and any(k in (incoming.title or "").lower() for k in _jee_hot)
        return ChangeEvent(
            campaign_id=incoming.campaign_id,
            source_id=incoming.source_id,
            title=incoming.title,
            change_type=ChangeType.NEW,
            priority="P0" if _is_jee_hot else "P1",
            summary=f"New campaign detected: {incoming.title}",
            details={"event": "NEW"},
        )

    # Compute a non-mutating structured diff: merge incoming into a COPY of
    # previous so neither operand is modified (deadline comparison below must
    # compare the original prev date against the incoming date).
    snapshot = previous.model_copy(deep=True)
    changed_fields = snapshot.merge_from(incoming)
    prev_end = previous.application_end_date()
    new_end = incoming.application_end_date()

    # 1. Deadline closed
    if new_end and new_end < today:
        return ChangeEvent(
            campaign_id=incoming.campaign_id,
            source_id=incoming.source_id,
            title=incoming.title,
            change_type=ChangeType.DEADLINE_CLOSED,
            priority="P3",
            summary=f"Application window closed on {new_end.isoformat()}.",
        )

    # 2. Deadline extended
    if prev_end and new_end and new_end > prev_end:
        days = (new_end - prev_end).days
        return ChangeEvent(
            campaign_id=incoming.campaign_id,
            source_id=incoming.source_id,
            title=incoming.title,
            change_type=ChangeType.DEADLINE_EXTENDED,
            priority="P1",
            summary=("Application deadline moved from "
                     f"{prev_end.isoformat()} to {new_end.isoformat()} (+{days}d)."),
            details={"old_end": prev_end.isoformat(), "new_end": new_end.isoformat()},
        )

    # 3. Event keyword signals (title + relevant urls text)
    title = incoming.title or ""
    sigs = classify_signals(title)
    if signal_present(title, "CORRIGENDUM"):
        return ChangeEvent(incoming.campaign_id, incoming.source_id, incoming.title,
                           ChangeType.CORRIGENDUM, "P0",
                           f"Corrigendum detected for {title}.", details={"signal": "CORRIGENDUM"})
    if signal_present(title, "CANCELLED"):
        return ChangeEvent(incoming.campaign_id, incoming.source_id, incoming.title,
                           ChangeType.CANCELLED, "P0",
                           f"Cancellation/withdrawal detected for {title}.")
    if signal_present(title, "POSTPONED"):
        return ChangeEvent(incoming.campaign_id, incoming.source_id, incoming.title,
                           ChangeType.POSTPONED, "P1",
                           f"Postponement detected for {title}.")
    if signal_present(title, "RESULT"):
        return ChangeEvent(incoming.campaign_id, incoming.source_id, incoming.title,
                           ChangeType.RESULT_RELEASED, "P1",
                           f"Result announced for {title}.")
    if signal_present(title, "ADMIT_CARD"):
        return ChangeEvent(incoming.campaign_id, incoming.source_id, incoming.title,
                           ChangeType.ADMIT_CARD_RELEASED, "P1",
                           f"Admit card released for {title}.")

    # 4. Structured field changes (dates, titles, vacancies, pdfs…)
    if changed_fields:
        meaningful = [k for k in changed_fields
                      if not k.startswith("related_links") and not k.startswith("last_verified")]
        if meaningful:
            keys = ", ".join(meaningful[:6])
            return ChangeEvent(
                campaign_id=incoming.campaign_id,
                source_id=incoming.source_id,
                title=incoming.title,
                change_type=ChangeType.CHANGED,
                priority="P1",
                summary=f"Record updated ({keys}): {incoming.title}",
                details={"fields": changed_fields},
            )

    # 5. No meaningful change
    return ChangeEvent(
        campaign_id=incoming.campaign_id,
        source_id=incoming.source_id,
        title=incoming.title,
        change_type=ChangeType.NO_CHANGE,
        priority="P3",
        summary="",
        alert=False,
    )
