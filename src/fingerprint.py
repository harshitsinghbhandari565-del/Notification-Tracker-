# =============================================================================
# SHA-256 fingerprinting for deduplication & change detection
# (handoff §7 fingerprint logic, §9.1 content_hashes / alert_ledger).
# =============================================================================
from __future__ import annotations

import hashlib
from datetime import date
from typing import Iterable


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def content_hash(canonical_lines: Iterable[str]) -> str:
    """Deterministic hash of a normalized comparison payload."""
    return sha256_text("\n".join(canonical_lines))


def alert_fingerprint(notification_id: str, event_type: str, event_timestamp: str) -> str:
    """Unique alert fingerprint: SHA-256(notification_id + event_type + event_timestamp)."""
    return sha256_text(f"{notification_id}|{event_type}|{event_timestamp}")


def deadline_fingerprint(campaign_id: str, delta_days: int, today: date,
                         date_type: str = "APPLICATION_END",
                         target_date: str | None = None) -> str:
    """Idempotent deadline-milestone fingerprint (fires once per milestone).

    Includes `date_type` + `threshold` (+ target date) so APPLICATION_START
    T-1 and APPLICATION_END T-1 never collide in alert_ledger.json, and the
    05:00 IST primary run + 06:00 IST catch-up run on the same morning share
    one fingerprint (no double-send).
    """
    target = target_date or today.isoformat()
    return sha256_text(
        f"{campaign_id}|{date_type}|DEADLINE_{delta_days}_DAYS|{target}|{today.isoformat()}")


def record_fingerprint(title: str, source_id: str, advt_number: str | None) -> str:
    """Stable identity of a tracked record (for duplicate record suppression)."""
    return sha256_text(f"{source_id}|{advt_number or ''}|{title.lower().strip()}")
