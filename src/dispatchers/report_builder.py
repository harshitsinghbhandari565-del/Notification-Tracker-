# =============================================================================
# Daily morning report builder (PROJECT_HANDOFF.md §10.2, task §18).
#
# Priorities: OFFICIAL → VERIFIED → RELEVANT → NEW/CHANGED → ACTIONABLE.
# Sections are rendered ONLY when they have content (no empty sections, no
# filler). Unconfirmed calendar-tracked entries are explicitly labelled.
# =============================================================================
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from ..campaign import Campaign
from ..core.alert_engine import Alert
from ..core.change_detector import ChangeEvent
from ..models import AlertPriority
from ..persons import (
    CATEGORY_AGNIVEER,
    CATEGORY_CAPF_SECURITY,
    CATEGORY_CIVILIAN_DEFENCE,
    CATEGORY_DRDO_RESEARCH,
    CATEGORY_INTEL_SECURITY,
    CATEGORY_OFFICER,
    CATEGORY_TECHNICAL_IT_CYBER,
)

SECTION_BREAK = "--------------------------------"
DEADLINE_EMOJI = {7: "🟡", 3: "🟠", 1: "🔴"}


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


def build_report(ctx: ReportContext) -> str:
    sections: list[str] = []
    header = (
        "================================================================================\n"
        "\U0001F1EE\U0001F1F3 DEFENCE CAREER DAILY BRIEF\n"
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
    btech = _btech_section(ctx)
    if btech:
        sections.append(btech)
    officer = _officer_section(ctx)
    if officer:
        sections.append(officer)
    agni = _agniveer_section(ctx)
    if agni:
        sections.append(agni)
    civ = _civilian_section(ctx)
    if civ:
        sections.append(civ)
    capf = _capf_section(ctx)
    if capf:
        sections.append(capf)
    intel = _intel_section(ctx)
    if intel:
        sections.append(intel)
    unavailable = _unavailable_section(ctx)
    if unavailable:
        sections.append(unavailable)

    body = "\n".join(sections)
    footer = _footer(ctx)
    return body + "\n" + footer


def _action_section(ctx: ReportContext) -> str | None:
    actionable = [a for a in ctx.alerts if a.priority in (AlertPriority.P0, AlertPriority.P1)]
    if not actionable:
        return None
    lines = ["\U0001F534 ACTION REQUIRED"]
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
    lines = ["\U0001F195 NEW OPPORTUNITIES & NOTIFICATIONS"]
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
    lines = ["\U0001F504 IMPORTANT CHANGES & CORRIGENDA"]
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
    for c in ctx.campaigns:
        end = c.application_end_date()
        if not end or not c.confirmed:
            continue
        delta = (end - today).days
        if 0 <= delta <= 7:
            rows.append((delta, f"  \u2022 {end.isoformat()}: {c.organization} — {c.title} "
                               f"({delta} days remaining)."))
    if not rows:
        return None
    rows.sort()
    lines = ["\U0001F4C5 DEADLINE WATCH (Next 7 Days)"]
    lines += [t for _, t in rows]
    lines.append(SECTION_BREAK)
    return "\n".join(lines)


def _cat_section(ctx: ReportContext, category: str, title: str,
                 emoji: str) -> str | None:
    items = [c for c in ctx.campaigns if c.category == category]
    if not items:
        return None
    lines = [f"{emoji} {title}"]
    for c in items:
        rel = c.user_relevance or "UNCLASSIFIED"
        confirmed = "[CONFIRMED]" if c.confirmed else "[EXPECTED CALENDAR — UNCONFIRMED]"
        lines.append(f"\u2022 {c.organization} — {c.title}")
        lines.append(f"  - Relevance: [{rel}] {confirmed}")
        if c.official_pdf_url and c.official_pdf_url.startswith("http"):
            lines.append(f"  - Portal: {c.official_pdf_url}")
    lines.append(SECTION_BREAK)
    return "\n".join(lines)


def _btech_section(ctx: ReportContext) -> str | None:
    return _cat_section(ctx, CATEGORY_TECHNICAL_IT_CYBER,
                        "B.TECH CSE & ADVANCED DEFENCE TECH RADAR", "\U0001F4BB")


def _officer_section(ctx: ReportContext) -> str | None:
    return _cat_section(ctx, CATEGORY_OFFICER,
                        "OFFICER CADRE (NDA / CDS / AFCAT / TES / NAVY B.TECH)", "\U0001F396\uFE0F")


def _agniveer_section(ctx: ReportContext) -> str | None:
    return _cat_section(ctx, CATEGORY_AGNIVEER,
                        "AGNIVEER & SERVICE-BASED PATHWAYS", "\U0001FA96")


def _civilian_section(ctx: ReportContext) -> str | None:
    return _cat_section(ctx, CATEGORY_CIVILIAN_DEFENCE,
                        "CIVILIAN DEFENCE & RESEARCH (MoD / BRO / DGQA)", "\U0001F3DB\uFE0F")


def _capf_section(ctx: ReportContext) -> str | None:
    return _cat_section(ctx, CATEGORY_CAPF_SECURITY,
                        "CAPF & ALLIED SECURITY (BSF / CRPF / CISF / ITBP / SSB)", "\U0001F6E1\uFE0F")


def _intel_section(ctx: ReportContext) -> str | None:
    return _cat_section(ctx, CATEGORY_INTEL_SECURITY,
                        "INTELLIGENCE & TECHNICAL SECURITY (IB / NTRO / CAB SEC)", "\U0001F575\uFE0F")


def _unavailable_section(ctx: ReportContext) -> str | None:
    if not ctx.unavailable:
        return None
    lines = ["\u26A0\uFE0F SOURCE WARNINGS"]
    for u in ctx.unavailable:
        lines.append(f"  \u2022 {u.get('organization', u.get('url'))}: {u.get('reason', 'unknown error')}")
    lines.append(SECTION_BREAK)
    return "\n".join(lines)


def _footer(ctx: ReportContext) -> str:
    action_present = any(a.priority in (AlertPriority.P0, AlertPriority.P1)
                         for a in ctx.alerts)
    verdict = "ACTION REQUIRED — see 🔴 section above" if action_present \
        else "No immediate personal action required today"
    lines = [
        "================================================================================",
        f"Candidate Profile: Class 12 (PCM+CS) → target B.Tech CSE | Domicile: "
        f"Uttarakhand (Kumaoni)",
        f"Information safety: only officially sourced facts are reported. "
        f"Unconfirmed entries are labelled [EXPECTED CALENDAR — UNCONFIRMED].",
        f"Today's verdict: {verdict}",
    ]
    if ctx.official_links:
        lines.append("Official primary portals verified this run:")
        for link in ctx.official_links[:10]:
            lines.append(f"  \u2022 {link}")
    lines.append("================================================================================")
    return "\n".join(lines)
