# =============================================================================
# Shared base types & enums (handoff §9 data model, §5 lifecycle, §16 alerts).
# =============================================================================
from __future__ import annotations

import enum


class LifecycleStage(str, enum.Enum):
    """Recruitment lifecycle (handoff §5)."""
    ANNOUNCED = "ANNOUNCED"
    APPLICATION_OPEN = "APPLICATION_OPEN"
    CORRECTION_WINDOW = "CORRECTION_WINDOW"
    EXAM_SCHEDULED = "EXAM_SCHEDULED"
    ADMIT_CARD = "ADMIT_CARD"
    RESULT_DECLARED = "RESULT_DECLARED"
    COMPLETED = "COMPLETED"
    UNKNOWN = "UNKNOWN"


class AlertPriority(str, enum.Enum):
    """Alert priority bands (handoff §16)."""
    P0 = "P0"  # Critical / act immediately
    P1 = "P1"  # Important / act soon
    P2 = "P2"  # Relevant daily information
    P3 = "P3"  # Informational / low urgency


class ChangeType(str, enum.Enum):
    """Layered change-detection outcomes (handoff §7 STAGE 3 + task status list)."""
    NEW = "NEW"
    CHANGED = "CHANGED"
    DEADLINE_APPROACHING = "DEADLINE_APPROACHING"
    DEADLINE_EXTENDED = "DEADLINE_EXTENDED"
    DEADLINE_CLOSED = "DEADLINE_CLOSED"
    POSTPONED = "POSTPONED"
    CANCELLED = "CANCELLED"
    CORRIGENDUM = "CORRIGENDUM"
    ADDENDUM = "ADDENDUM"
    ADMIT_CARD_RELEASED = "ADMIT_CARD_RELEASED"
    RESULT_RELEASED = "RESULT_RELEASED"
    NO_CHANGE = "NO_CHANGE"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    REQUIRES_VERIFICATION = "REQUIRES_VERIFICATION"


class CampaignStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"
    POSTPONED = "POSTPONED"
    CANCELLED = "CANCELLED"
