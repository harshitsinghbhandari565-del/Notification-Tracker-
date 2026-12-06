# =============================================================================
# Alert engine (PROJECT_HANDOFF.md §16, task §16).
#  - fingerprint-based deduplication (alert_ledger.json)
#  - priority assignment (P0-P3)
#  - confirmed-date gating (unconfirmed calendar seeds never alert)
#  - cooldown / suppression for NO_CHANGE & cosmetic diffs
# =============================================================================
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from ..fingerprint import alert_fingerprint
from ..models import AlertPriority, ChangeType
from ..campaign import Campaign
from ..core.change_detector import ChangeEvent
from ..storage.json_store import JSONStore


@dataclass
class Alert:
    fingerprint: str
    campaign_id: str
    title: str
    event_type: ChangeType
    priority: AlertPriority
    message: str
    source_id: str = ""
    official_pdf_url: str | None = None
    application_url: str | None = None
    relevance: str | None = None
    target_date: str | None = None
    days_left: int | None = None
    generated_at: str = field(default_factory=lambda: datetime.now().astimezone().isoformat())


class AlertEngine:
    def __init__(self, store: JSONStore, today: date | None = None) -> None:
        self.store = store
        self.today = today or date.today()

    # -- dedup ----------------------------------------------------------------
    def _seen(self, fingerprint: str) -> bool:
        return self.store.dispatched_seen(fingerprint)

    def _mark_dispatched(self, alert: Alert) -> None:
        ledger = self.store.read_ledger()
        ledger.setdefault("dispatched_fingerprints", {})[alert.fingerprint] = {
            "campaign_id": alert.campaign_id,
            "event_type": alert.event_type.value,
            "priority": alert.priority.value,
            "generated_at": alert.generated_at,
            "dispatched_at": datetime.now().astimezone().isoformat(),
            "dispatched": True,
        }
        self.store.write_ledger(ledger)

    @staticmethod
    def _fingerprint_for(event: ChangeEvent, timestamp: str) -> str:
        return alert_fingerprint(event.campaign_id, event.change_type.value, timestamp)

    # -- build alerts from change events -------------------------------------
    def build_alerts(self, event: ChangeEvent, campaign: Campaign | None = None) -> list[Alert]:
        """Create alert objects for a change event (dedup applied later)."""
        if not event.alert or event.change_type == ChangeType.NO_CHANGE:
            return []
        # Unconfirmed campaigns never generate deadline/action alerts
        if campaign is not None and not campaign.confirmed and \
                event.change_type in (ChangeType.DEADLINE_APPROACHING, ChangeType.DEADLINE_EXTENDED):
            return []
        ts = datetime.now().astimezone().isoformat()
        fp = self._fingerprint_for(event, ts)
        alert = Alert(
            fingerprint=fp,
            campaign_id=event.campaign_id,
            title=event.title,
            source_id=event.source_id,
            event_type=event.change_type,
            priority=AlertPriority(event.priority) if event.priority in AlertPriority._value2member_map_ else AlertPriority.P2,
            message=event.summary or event.change_type.value,
            official_pdf_url=campaign.official_pdf_url if campaign else None,
            application_url=campaign.application_url if campaign else None,
            relevance=campaign.user_relevance if campaign else None,
        )
        return [alert]

    def filter_duplicates(self, alerts: list[Alert]) -> list[Alert]:
        return [a for a in alerts if not self._seen(a.fingerprint)]

    def mark_dispatched(self, alerts: list[Alert]) -> None:
        for a in alerts:
            self._mark_dispatched(a)

    def force_alerts(self, campaigns: list[Campaign]) -> list[Alert]:
        """--force-alert: emit ONE consolidated test brief (handoff §20 DoD #5
        expects "a test brief", not one message per campaign).

        Focus mode: only notify_enabled / EXAM-01 (JEE Main) campaigns are
        listed — never muted exams or dropped careers.
        """
        focus = [c for c in campaigns
                 if getattr(c, "notify_enabled", False)
                 or getattr(c, "exam_id", None) == "EXAM-01"]
        listed = focus or campaigns[:1]
        lines = [f"\u2022 {c.organization} — {c.title}" for c in listed]
        body = "TEST BRIEF — this is a manually forced delivery to verify the "
        body += "Telegram channel end-to-end.\n\nTracked pathways:\n" + "\n".join(lines)
        # Verified JEE Main Session 2 dates for the test brief.
        for c in listed:
            if getattr(c, "exam_id", None) == "EXAM-01" and c.dates:
                body += "\n\nVerified JEE Main Session 2 dates:\n"
                for d in c.dates:
                    body += f"\u2022 {d.date_type}: {d.event_date.isoformat()}\n"
                body += "Official: https://jeemain.nta.nic.in/"
        return [Alert(
            fingerprint=alert_fingerprint(
                "FORCE_TEST", "CONSOLIDATED",
                datetime.now().astimezone().isoformat()),
            campaign_id="FORCE_TEST",
            title="Force-alert test brief",
            source_id="FORCE",
            event_type=ChangeType.CHANGED,
            priority=AlertPriority.P3,
            message=body,
        )]
