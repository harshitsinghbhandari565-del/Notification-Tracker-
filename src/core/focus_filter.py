# =============================================================================
# JEE-Main-Only Focus Mode — alert gating helpers.
#
# During the Class 12 Board-exam preparation period (until 07 April 2027) the
# bot must stay silent except for NTA JEE (Main) 2027. This module is the
# single deterministic gate used by Pipeline.run() before dedup/dispatch:
#   1. campaign.notify_enabled must be True
#   2. campaign.exam_id must be in Settings.allowed_alert_exam_ids (or "ALL")
#   3. scraped text must match the strict JEE Main keyword matcher
# Unrelated NTA notices (NEET, UGC-NET, CSIR-NET, CMAT, GPAT, ...) are
# deterministically ignored.
# =============================================================================
from __future__ import annotations

import re
from typing import Iterable

# Strict JEE Main matcher: "jee", "joint entrance examination", "jeemain".
# Word-boundary aware so "jeep" etc. never match.
_JEE_RE = re.compile(
    r"(?:\bjee\s*\(?\s*main\s*\)?|\bjeemain\b|\bjoint\s+entrance\s+examination\b|\bjee\b)",
    re.IGNORECASE,
)

# Other NTA exams that must never leak through the JEE gate.
_NON_JEE_RE = re.compile(
    r"\b(?:neet|ugc[-\s]?net|csir[-\s]?net|cmat|gpat|cuet|swayam|aissee)\b",
    re.IGNORECASE,
)

# Session-1 vs Session-2 disambiguation for JEE Main notices.
# Session 1 (Jan 2026) is a closed window — never flood it as NEW.
_SESSION1_RE = re.compile(r"\bsession[\s\-–—]*1\b", re.IGNORECASE)
_SESSION2_RE = re.compile(
    r"\bsession[\s\-–—]*2\b|\bapril\s+2027\b", re.IGNORECASE)


def is_session1_only(text: str | None) -> bool:
    """True iff `text` refers ONLY to Session 1 / Session-1 (closed window).

    A title/body line that also mentions Session 2 / Session-2 / April 2027
    is NOT session-1-only and may still alert.
    """
    if not text:
        return False
    return bool(_SESSION1_RE.search(text)) and not bool(_SESSION2_RE.search(text))


def is_jee_main_text(text: str | None) -> bool:
    """True iff `text` is a JEE (Main) notice (strict keyword matcher)."""
    if not text:
        return False
    lowered = text.lower()
    if _NON_JEE_RE.search(lowered) and not _JEE_RE.search(lowered):
        return False
    # If both JEE and a non-JEE exam appear, require explicit JEE Main
    # phrasing to avoid mixed notice-board pages leaking NEET etc.
    if _NON_JEE_RE.search(lowered) and _JEE_RE.search(lowered):
        # Mixed page: only pass when the JEE match is explicit
        # ("jee main" / "jeemain" / "joint entrance examination").
        explicit = re.search(
            r"(?:jee\s*\(?\s*main|jeemain|joint\s+entrance\s+examination)",
            lowered,
        )
        return bool(explicit)
    return bool(_JEE_RE.search(lowered))


def is_allowed_exam_id(exam_id: str | None, allowed: Iterable[str]) -> bool:
    """True iff exam_id passes the allowed_alert_exam_ids gate."""
    allowed_list = [str(a).strip().upper() for a in (allowed or [])]
    if "ALL" in allowed_list:
        return True
    if not exam_id:
        return False
    return str(exam_id).strip().upper() in allowed_list


def campaign_allows_alert(campaign, allowed: Iterable[str]) -> bool:
    """True iff a Campaign passes notify_enabled + allowed-exam gates.

    ``ALLOWED_ALERT_EXAM_IDS=["ALL"]`` is the one-line post-2027-04-07
    unlock: it bypasses both the exam-id list and notify_enabled so all
    6 locked exams can notify without editing campaigns.toml.
    """
    if campaign is None:
        return False
    allowed_list = [str(a).strip().upper() for a in (allowed or [])]
    if "ALL" in allowed_list:
        return True
    if not getattr(campaign, "notify_enabled", False):
        return False
    return is_allowed_exam_id(getattr(campaign, "exam_id", None), allowed)


def alert_allows_dispatch(alert, campaign, allowed: Iterable[str]) -> bool:
    """Hard gate for a single Alert (or ChangeEvent-shaped object).

    - ``ALLOWED_ALERT_EXAM_IDS=["ALL"]`` (post-2027-04-07 unlock): every
      known campaign passes; no JEE keyword filter.
    - Focus mode (exam-id list): known campaign must pass notify_enabled +
      allowed-exam gates, and scraped NEW/CHANGED alerts must be JEE text.
    - Unknown/discovered campaign: must be JEE text.
    """
    # Force-test brief is handled by the caller (bypasses this gate).
    if getattr(alert, "campaign_id", None) == "FORCE_TEST":
        return True

    allowed_list = [str(a).strip().upper() for a in (allowed or [])]
    unlocked = "ALL" in allowed_list

    if campaign is not None:
        if not campaign_allows_alert(campaign, allowed):
            return False
        if unlocked:
            return True
        # Focus mode: milestone alerts for the allowed JEE campaign pass;
        # scraped NEW/CHANGED alerts must additionally be JEE text.
        event_type = getattr(getattr(alert, "event_type", None), "value", None) or ""
        if event_type in ("NEW", "CHANGED", "CORRIGENDUM", "ADDENDUM",
                          "ADMIT_CARD_RELEASED", "RESULT_RELEASED",
                          "DEADLINE_EXTENDED", "POSTPONED", "CANCELLED"):
            haystack = " ".join(filter(None, [
                getattr(alert, "title", "") or "",
                getattr(alert, "message", "") or "",
            ]))
            # The JEE campaign's own title is JEE text by construction;
            # discovered titles must match the strict matcher.
            if not is_jee_main_text(haystack) and "JEE" not in haystack.upper():
                return False
        return True

    # No campaign object: only allow explicit JEE text from NTA source.
    haystack = " ".join(filter(None, [
        getattr(alert, "title", "") or "",
        getattr(alert, "message", "") or "",
        getattr(alert, "source_id", "") or "",
    ]))
    return is_jee_main_text(haystack)


def filter_alerts(alerts, campaigns_by_id: dict, allowed: Iterable[str]) -> list:
    """Return only alerts that pass the JEE-Main-Only focus gate."""
    out = []
    for a in alerts:
        campaign = campaigns_by_id.get(getattr(a, "campaign_id", ""))
        if alert_allows_dispatch(a, campaign, allowed):
            out.append(a)
    return out


def filter_events(events, campaigns_by_id: dict, allowed: Iterable[str]) -> list:
    """Return only ChangeEvents that pass the focus gate (for reporting)."""
    out = []
    for ev in events:
        campaign = campaigns_by_id.get(getattr(ev, "campaign_id", ""))
        # Reuse alert gate logic via a lightweight shim.
        if alert_allows_dispatch(ev, campaign, allowed):
            out.append(ev)
    return out
