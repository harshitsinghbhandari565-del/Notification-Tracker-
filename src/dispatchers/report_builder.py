# =============================================================================
# Daily morning report builder — JEE-Main-Only Focus Mode.
#
# Priorities: OFFICIAL → VERIFIED → RELEVANT → NEW/CHANGED → ACTIONABLE.
# In focus mode the brief shows ONLY actionable JEE Main alerts, verified
# JEE Main Session 2 dates, and official jeemain.nta.nic.in links — never
# muted exams, source-failure clutter, or dropped careers. Source failures
# are logged to run logs/stats only (graceful silence on geo-block).
# =============================================================================
from __future__ import annotations

from datetime import date
from typing import Any

from ..campaign import Campaign
from ..core.alert_engine import Alert
from ..core.change_detector import ChangeEvent
from ..models import AlertPriority

SECTION_BREAK = "--------------------------------"
DEADLINE_EMOJI = {7: "🟡", 3: "🟠", 1: "🔴", 0: "🔴"}

JEE_OFFICIAL_URL = "https://jeemain.nta.nic.in/"
JEE_BULLETIN_PDF = (
    "https://cdnbbsr.s3waas.gov.in/s3f8e59f4b2fe7c5705bf878bbd494ccdf/"
    "uploads/2026/10/202610241890224107.pdf"
)


class ReportContext:
    def __init__(self, run_date: date, source_count: int, alerts: list[Alert],
                 events: list[ChangeEvent], campaigns: list[Campaign],
                 unavailable: list[dict], checked_count: int,
                 failed_count: int, official_links: list[str]) -> None:
        self.run_date = run_date
        self.source_count = source_count
        self.alerts = alerts
        self.events = events
        self.campaigns = campaigns
        self.unavailable = unavailable
        self.checked_count = checked_count
        self.failed_count = failed_count
        self.official_links = official_links


def _jee_campaigns(ctx: ReportContext) -> list[Campaign]:
    """Only the notify_enabled JEE campaign(s) — muted exams never listed."""
    return [c for c in ctx.campaigns
            if getattr(c, "notify_enabled", False)
            or getattr(c, "exam_id", None) == "EXAM-01"]


def build_report(ctx: ReportContext) -> str:
    sections: list[str] = []
    header = (
        "================================================================================\n"
        "\U0001F1EE\U0001F1F3 DEFENCE CAREER DAILY BRIEF\n"
        "JEE-Main-Only Focus Mode (Class 12 Boards — silence except JEE Main)\n"
        f"Date: {ctx.run_date.isoformat()} | Sources Checked: {ctx.checked_count} | "
        f"Failed: {ctx.failed_count}\n"
        "================================================================================\n"
    )
    sections.append(header)

    action = _action_section(ctx)
    if action:
        sections.append(action)
    newsec = _new_section(ctx)
    if newsec:
        sections.append(newsec)
    changes = _changes_section(ctx)
    if changes:
        sections.append(changes)
    deadline = _deadline_section(ctx)
    if deadline:
        sections.append(deadline)
    verified = _verified_jee_section(ctx)
    if verified:
        sections.append(verified)

    body = "\n".join(sections)
    footer = _footer(ctx)
    return body + "\n" + footer


def _action_section(ctx: ReportContext) -> str | None:
    actionable = [a for a in ctx.alerts if a.priority in (AlertPriority.P0, AlertPriority.P1)]
    if not actionable:
        return None
    lines = ["\U0001F534 ACTION REQUIRED — JEE Main 2027"]
    for a in actionable:
        lines.append(f"\u2022 {a.title}")
        lines.append(f"  - What: {a.message}")
        if a.target_date and a.days_left is not None:
            lines.append(f"  - Deadline: {a.target_date} ({a.days_left} days remaining).")
        if a.relevance:
            lines.append(f"  - Relevance: [{a.relevance}]")
        if a.application_url:
            lines.append(f"  - Official Link: {a.application_url}")
        elif a.official_pdf_url:
            lines.append(f"  - Official Link: {a.official_pdf_url}")
    lines.append(SECTION_BREAK)
    return "\n".join(lines)


def _new_section(ctx: ReportContext) -> str | None:
    news = [a for a in ctx.alerts if a.event_type.value == "NEW"]
    if not news:
        return None
    lines = ["\U0001F195 NEW JEE MAIN NOTICES"]
    for a in news:
        lines.append(f"\u2022 {a.title}")
        if a.official_pdf_url:
            lines.append(f"  - Official PDF: {a.official_pdf_url}")
        if a.relevance:
            lines.append(f"  - Relevance: [{a.relevance}]")
    lines.append(SECTION_BREAK)
    return "\n".join(lines)


def _changes_section(ctx: ReportContext) -> str | None:
    changetypes = {"DEADLINE_EXTENDED", "CORRIGENDUM", "ADDENDUM", "POSTPONED",
                   "CANCELLED", "ADMIT_CARD_RELEASED", "RESULT_RELEASED", "CHANGED"}
    chg = [a for a in ctx.alerts if a.event_type.value in changetypes]
    if not chg:
        return None
    lines = ["\U0001F504 IMPORTANT JEE MAIN CHANGES & CORRIGENDA"]
    for a in chg:
        lines.append(f"\u2022 [{a.event_type.value}] {a.title}")
        lines.append(f"  - {a.message}")
        if a.official_pdf_url:
            lines.append(f"  - Official Link: {a.official_pdf_url}")
    lines.append(SECTION_BREAK)
    return "\n".join(lines)


def _deadline_section(ctx: ReportContext) -> str | None:
    rows = []
    today = ctx.run_date
    for c in _jee_campaigns(ctx):
        if not c.confirmed:
            continue
        for d in c.dates:
            if not d.confirmed:
                continue
            delta = (d.event_date - today).days
            if 0 <= delta <= 7:
                rows.append((delta, f"  \u2022 {d.event_date.isoformat()}: {c.organization} — {c.title} "
                                   f"({d.date_type}, {delta} days remaining)."))
    if not rows:
        return None
    rows.sort()
    lines = ["\U0001F4C5 JEE MAIN DEADLINE WATCH (Next 7 Days)"]
    lines += [t for _, t in rows]
    lines.append(SECTION_BREAK)
    return "\n".join(lines)


def _verified_jee_section(ctx: ReportContext) -> str | None:
    jee = _jee_campaigns(ctx)
    if not jee:
        return None
    lines = ["\U0001F4CB VERIFIED JEE MAIN SESSION 2 DATES (NTA Bulletin 24 Oct 2026)"]
    for c in jee:
        for d in c.dates:
            if d.confirmed:
                lines.append(f"  \u2022 {d.date_type}: {d.event_date.isoformat()}")
    lines.append(f"  - Official: {JEE_OFFICIAL_URL}")
    lines.append(f"  - Information Bulletin PDF: {JEE_BULLETIN_PDF}")
    lines.append(SECTION_BREAK)
    return "\n".join(lines)


def _footer(ctx: ReportContext) -> str:
    action_present = any(a.priority in (AlertPriority.P0, AlertPriority.P1)
                         for a in ctx.alerts)
    verdict = "ACTION REQUIRED — see 🔴 section above" if action_present \
        else "No immediate personal action required today"
    lines = [
        "================================================================================",
        "Candidate Profile: DOB 23 Sep 2010 | Class 12 PCM+CS (Lucknow) → 4-yr B.Tech CSE | General Male | 155 cm Kumaoni Hill Cert",
        "Information safety: only officially sourced facts are reported. "
        "Unconfirmed entries are labelled [EXPECTED CALENDAR — UNCONFIRMED].",
        f"Today's verdict: {verdict}",
    ]
    # Only official JEE links — never muted-exam or failure clutter.
    jee_links = [l for l in (ctx.official_links or []) if "nta.nic.in" in l or "nta.ac.in" in l]
    if jee_links:
        lines.append("Official JEE Main portal verified this run:")
        for link in jee_links[:5]:
            lines.append(f"  \u2022 {link}")
    lines.append("================================================================================")
    return "\n".join(lines)
