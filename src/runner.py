# =============================================================================
# Main pipeline orchestrator (PROJECT_HANDOFF.md §10, §14, task §6 "MVP first").
#
# Official Source → Fetch → Parse → Normalize → Store → Compare → Detect Change
# → Relevance → Alert → Notification → Log Execution
#
# CLI flags: --dry-run, --force-alert, --source <id>, --no-browser,
#            --state-dir, --offline
# =============================================================================
from __future__ import annotations

import argparse
import os
import re
import sys
import time
import traceback
from datetime import date, datetime
from pathlib import Path

from loguru import logger

from .campaign import Campaign, ImportantDate, campaign_from_dict
from .config import get_settings
from .core.alert_engine import AlertEngine
from .core.change_detector import ChangeEvent, diff_records
from .core.deadline_tracker import closed_campaigns, upcoming_milestones
from .core.focus_filter import (
    filter_alerts as _filter_alerts_focus,
    filter_events as _filter_events_focus,
    is_jee_main_text,
    is_session1_only,
)
from .core.relevance_filter import evaluate as evaluate_relevance
from .dispatchers.report_builder import ReportContext, build_report
from .dispatchers.telegram_bot import TelegramDispatcher
from .fetchers.browser_fetcher import BrowserFetcher
from .fetchers.http_fetcher import NTA_FALLBACK_ENDPOINTS, HTTPFetcher
from .fingerprint import content_hash, record_fingerprint
from .models import CampaignStatus, ChangeType
from .normalization import clean_url
from .parsers.html_parser import extract_table_records, parse as html_parse
from .parsers.regex_engine import extract_dates, signal_present
from .persons import Person
from .sources import load_active_sources, load_campaigns
from .storage.json_store import JSONStore
from .storage.sqlite_mirror import SQLiteMirror

_CATEGORY_FOR = {
    "CENTRAL_BODY": "OFFICER",
    "ARMED_FORCES": "OFFICER",
    "DRDO_RESEARCH": "DRDO_RESEARCH",
    "CAPF_SECURITY": "CAPF_SECURITY",
    "INTELLIGENCE_SECURITY": "INTELLIGENCE_SECURITY",
    "CIVILIAN_DEFENCE": "CIVILIAN_DEFENCE",
    "DEFENCE_PSU": "TECHNICAL_IT_CYBER",
    "TESTING_AGENCY": "OTHER",
    "CENTRAL_GAZETTE": "OTHER",
}


def setup_logging(level: str = "INFO", log_dir: Path | None = None) -> None:
    logger.remove()
    logger.add(sys.stderr, level=level.upper(),
               format=("<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
                       "<level>{level: <7}</level> | <cyan>{name}</cyan> | {message}"))
    if log_dir:
        log_dir.mkdir(parents=True, exist_ok=True)
        logger.add(log_dir / "monitor.log", rotation="1 day", retention="14 days",
                   level=level.upper(), encoding="utf-8")


class Pipeline:
    def __init__(self, settings=None, state_dir: Path | None = None,
                 no_browser: bool = False, for_real: bool = True) -> None:
        self.settings = settings or get_settings()
        self.store = JSONStore(state_dir)
        self.today = date.today()
        self.person = Person.from_settings(self.settings)
        self.no_browser = no_browser
        self.for_real = for_real
        self.mirror: SQLiteMirror | None = None
        self.last_alerts: list = []
        self.stats = {
            "sources_checked": 0, "sources_failed": 0, "records_found": 0,
            "alerts_generated": 0, "notifications_sent": 0,
            "notifications_failed": 0, "no_change": 0, "changes_detected": 0,
        }

    # ------------------------------------------------------------------ run --
    def run(self, only_source: str | None = None,
            force_alert: bool = False, offline: bool = False) -> ReportContext:
        started = datetime.now().astimezone()
        logger.info("=== Defence monitor run START {} ===", started.isoformat())

        sources = ([s for s in load_active_sources()
                    if not only_source or s.id == only_source]
                   if not offline else [])
        campaigns = self._load_campaigns()
        self._all_campaigns = campaigns
        hashes = self.store.read_hashes()

        fresh_hashes: dict[str, str] = {}
        unavailable: list[dict] = []
        discovered: list[Campaign] = []
        events: list[ChangeEvent] = []
        official_links: list[str] = []

        # ---- PHASE A: fetch active sources (politely) ----
        if sources:
            http = HTTPFetcher(
                timeout=self.settings.request_timeout_seconds,
                max_retries=self.settings.max_retries,
                backoff=self.settings.retry_backoff_seconds,
                min_delay=self.settings.min_delay_between_domain_requests,
                max_delay=self.settings.max_delay_between_domain_requests,
                max_concurrency=self.settings.max_concurrency,
                proxy_url=getattr(self.settings, "http_proxy_url", None),
                relay_url=getattr(self.settings, "nta_relay_url", None),
            )
            browser = BrowserFetcher(headless=self.settings.headless_browser) \
                if not self.no_browser else None

            for source in sources:
                # One bad source (parse/extract/date) must never kill the run.
                try:
                    self.stats["sources_checked"] += 1
                    t0 = time.time()
                    prev_hash = hashes.get(source.id)
                    logger.info("Fetch {} ({}) strategy={}", source.id,
                                source.organization, source.strategy)

                    if source.strategy == "playwright":
                        if browser is None:
                            unavailable.append({
                                "organization": source.organization,
                                "url": source.url,
                                "reason": "browser automation disabled/absent"})
                            self.stats["sources_failed"] += 1
                            continue
                        result = browser.fetch(source.url)
                    else:
                        result = http.fetch_conditional(source.url)

                    # NTA JEE Main resilience: on HTTP 403 (Akamai geo-block
                    # on US runners) probe official fallback endpoints, then
                    # Playwright. Graceful silence: log only, never Telegram.
                    if not result.ok and source.id == "SRC-11":
                        logger.warning(
                            "NTA primary fetch failed ({}); probing fallback "
                            "endpoints…", result.error)
                        for endpoint in NTA_FALLBACK_ENDPOINTS:
                            if endpoint == source.url:
                                continue
                            fallback = http.fetch_conditional(endpoint)
                            if fallback.ok:
                                logger.info("NTA fallback succeeded: {}",
                                            endpoint)
                                result = fallback
                                break
                        if not result.ok and browser is not None:
                            logger.info(
                                "NTA: trying Playwright Chromium fallback…")
                            via_browser = browser.fetch(source.url)
                            if via_browser.ok:
                                result = via_browser

                    if not result.ok:
                        # Graceful silence on geo-block: log only, no Telegram.
                        logger.warning("SOURCE FAILURE {}: {}", source.id,
                                       result.error)
                        unavailable.append({
                            "organization": source.organization,
                            "url": source.url,
                            "reason": result.error
                            or f"HTTP {result.status_code}"})
                        self.stats["sources_failed"] += 1
                        continue

                    page = html_parse(result.content or b"",
                                      url=result.final_url or result.url)
                    self.stats["records_found"] += len(page.links)
                    official_links.append(
                        clean_url(result.final_url or result.url))

                    # STAGE 2: normalized content-hash comparison
                    new_hash = content_hash(page.normalized_lines)
                    fresh_hashes[source.id] = new_hash
                    if prev_hash == new_hash:
                        logger.debug("{} unchanged", source.id)
                        self.stats["no_change"] += 1
                        continue

                    logger.info("{} changed; extracting…", source.id)
                    discovered.extend(self._records_from_page(source, page))
                    events.extend(self._events_from_page(source, page))
                    logger.debug("{} took {:.2f}s", source.id,
                                 time.time() - t0)
                except Exception as exc:
                    logger.warning(
                        "SOURCE PROCESSING FAILED {}: {}: {}", source.id,
                        type(exc).__name__, exc)
                    unavailable.append({
                        "organization": source.organization,
                        "url": source.url,
                        "reason": f"{type(exc).__name__}: {exc}"})
                    self.stats["sources_failed"] += 1
                    continue
        else:
            logger.info("No network sources requested (offline/empty registry).")

        # ---- PHASE B: store fresh hashes ----
        if fresh_hashes:
            self.store.write_hashes(fresh_hashes)

        # ---- PHASE C: reconcile discovered records against known campaigns ----
        events.extend(self._reconcile(campaigns, discovered))

        # ---- PHASE D: relevance + persistence + deadline milestones ----
        alert_engine = AlertEngine(self.store, today=self.today)
        alerts: list = []

        for c in campaigns:
            rel = evaluate_relevance(c, self.person, when=self.today)
            c.user_relevance = rel["relevance"]
            c.relevance_details = rel
            if self.mirror:
                try:
                    self.mirror.upsert_campaign(c)
                except Exception as exc:  # database failure must not kill the run
                    logger.warning("Mirror write failed for {}: {}", c.campaign_id, exc)
            # DEADLINE_CLOSED transition: window ended but still ACTIVE
            if c.confirmed and c in closed_campaigns(campaigns, self.today) \
                    and c.status == CampaignStatus.ACTIVE:
                c.status = CampaignStatus.CLOSED
                ev_closed = ChangeEvent(
                    campaign_id=c.campaign_id, source_id=c.source_id, title=c.title,
                    change_type=ChangeType.DEADLINE_CLOSED, priority="P3",
                    summary=f"Application window closed for {c.title}.")
                events.append(ev_closed)
            for m in upcoming_milestones(c, self.today, self.settings.deadline_thresholds):
                if not c.confirmed:
                    continue  # unconfirmed calendar seeds never alert
                ev = ChangeEvent(
                    campaign_id=m["campaign_id"], source_id=c.source_id,
                    title=c.title, change_type=ChangeType.DEADLINE_APPROACHING,
                    priority=m["priority"],
                    summary=m.get("message") or (
                        f"Deadline approaching: {m['days_left']} days until "
                        f"{m['target_date']}."),
                )
                for a in alert_engine.build_alerts(ev, c):
                    a.fingerprint = m["fingerprint"]
                    a.target_date = m["target_date"]
                    a.days_left = m["days_left"]
                    alerts.append(a)
                if self.mirror and m:
                    try:
                        self.mirror.log_change(
                            c.campaign_id, ChangeType.DEADLINE_APPROACHING.value,
                            m["days_left"], datetime.now().astimezone().isoformat())
                    except Exception as exc:
                        logger.warning("change log write failed: {}", exc)

        for ev in events:
            target = next((c for c in campaigns if c.campaign_id == ev.campaign_id), None)
            alerts.extend(alert_engine.build_alerts(ev, target))
            if self.mirror:
                try:
                    self.mirror.log_change(ev.campaign_id, ev.change_type.value,
                                           ev.summary, datetime.now().astimezone().isoformat())
                except Exception as exc:
                    logger.warning("change log write failed: {}", exc)

        # ---- PHASE E: persist reconciled campaign state ----
        self._persist_campaigns(campaigns)

        # ---- PHASE F: JEE-Main-Only hard filter + dedup + force-alert ----
        # ONLY alerts with notify_enabled=True AND exam_id in
        # allowed_alert_exam_ids (unless "ALL") AND JEE text may pass.
        allowed = getattr(self.settings, "allowed_alert_exam_ids", ["EXAM-01"])
        by_id = {c.campaign_id: c for c in campaigns}
        alerts = _filter_alerts_focus(alerts, by_id, allowed)
        events = _filter_events_focus(events, by_id, allowed)
        alerts = alert_engine.filter_duplicates(alerts)
        if force_alert:
            alerts.extend(alert_engine.filter_duplicates(
                alert_engine.force_alerts(campaigns)))
        self.stats["alerts_generated"] = len(alerts)
        self.last_alerts = alerts

        # ---- PHASE G: report + dispatch (silence mode) ----
        ctx = ReportContext(
            run_date=self.today, source_count=len(sources), alerts=alerts,
            events=events, campaigns=campaigns, unavailable=unavailable,
            checked_count=self.stats["sources_checked"],
            failed_count=self.stats["sources_failed"],
            official_links=official_links,
        )
        report_text = build_report(ctx)

        if self.for_real:
            if (getattr(self.settings, "dispatch_only_when_alerts", True)
                    and not force_alert and len(alerts) == 0):
                logger.info(
                    "No new JEE Main alerts today — skipping Telegram "
                    "dispatch (silence mode active).")
            else:
                # Only mark fingerprints dispatched when Telegram actually
                # succeeded — a failed/unconfigured 05:00 IST run must leave
                # the ledger clean so the 06:00 IST catch-up (or the next
                # run after fixing secrets) still delivers the alert.
                if self._dispatch(report_text):
                    alert_engine.mark_dispatched(alerts)
        else:
            print(report_text)

        # ---- PHASE H: execution log ----
        self._log_run(started)
        logger.info(
            "=== Run END: {} sources, {} failed, {} records, {} changes, {} alerts, "
            "{} notifications ===",
            self.stats["sources_checked"], self.stats["sources_failed"],
            self.stats["records_found"], self.stats["changes_detected"],
            self.stats["alerts_generated"], self.stats["notifications_sent"],
        )
        return ctx

    # ------------------------------------------------------------ helpers ----
    def _load_campaigns(self) -> list[Campaign]:
        stored = self.store.read_master_state().get("active_campaigns", {})
        campaigns: list[Campaign] = []
        for cid, data in stored.items():
            try:
                campaigns.append(Campaign.from_json_dict(data))
            except Exception as exc:
                logger.warning("Campaign {} failed to load: {}", cid, exc)
        existing = {c.campaign_id: c for c in campaigns}
        for seed in load_campaigns():
            try:
                held = existing.get(seed["campaign_id"])
                if held is not None:
                    # Seed overlay: config/campaigns.toml is the source of truth
                    # for HUMAN-CURATED fields only (official dates, the
                    # confirmation flag, provenance notes). Runtime/extracted
                    # fields on the stored campaign are never touched here.
                    _overlay_seed_curation(held, campaign_from_dict(seed))
                else:
                    campaigns.append(campaign_from_dict(seed))
            except Exception as exc:
                logger.warning("Seed {} failed: {}", seed.get("campaign_id"), exc)
        return campaigns

    def _records_from_page(self, source, page) -> list[Campaign]:
        records: list[Campaign] = []
        table_parsers = {"upsc_active_exams", "rac_advertisements",
                         "ceptam_notice_board", "bro_table", "bel_careers",
                         "hal_careers", "bdl_careers", "mdl_careers",
                         "ntro_table", "nta_notices", "dgqa_notices",
                         "mha_vacancies", "cgda_notices"}
        if source.parser in table_parsers:
            table_records = extract_table_records(page.raw_html, url=source.url)
            for tr in table_records:
                # NTA focus gate: ignore non-JEE notices (NEET/UGC-NET/...)
                # and stale Session-1-only titles (closed Jan 2026 window).
                if source.id == "SRC-11" and (
                        not is_jee_main_text(tr["title"])
                        or is_session1_only(tr["title"])):
                    continue
                is_jee = source.id == "SRC-11"
                # build a discovered campaign for each table row
                rec = Campaign(
                    campaign_id=record_fingerprint(tr["title"], source.id, None),
                    source_id=source.id,
                    organization=source.organization,
                    title=tr["title"],
                    category=_CATEGORY_FOR.get(source.category, "OTHER"),
                    official_pdf_url=tr.get("link") or None,
                    application_url=clean_url(source.url),
                    confirmed=False,
                    info_status="INFERRED",
                    exam_id="EXAM-01" if is_jee else None,
                    notify_enabled=True if is_jee else False,
                    dates=_safe_application_dates(tr.get("date")),
                )
                records.append(rec)
            # always fall back to link scan for anything the table missed
            table_ids = {r.campaign_id for r in records}
        else:
            table_ids = set()

        for link in [l for l in page.links if l["is_relevant"]][:15]:
            # NTA focus gate: strict JEE Main keyword matcher, and skip
            # stale Session-1-only titles (closed Jan 2026 window) so the
            # first live scrape does not flood old notices as NEW alerts.
            if source.id == "SRC-11":
                anchor = link.get("anchor", "") or ""
                url_text = link.get("url", "") or ""
                if is_session1_only(anchor) or is_session1_only(url_text):
                    continue
                if not (is_jee_main_text(anchor) or is_jee_main_text(url_text)
                        or "jee" in url_text.lower()):
                    continue
            if link["is_pdf"]:
                rec = self._record_from_pdf(source, link)
                if rec and rec.campaign_id not in table_ids:
                    if source.id == "SRC-11":
                        rec.exam_id = "EXAM-01"
                        rec.notify_enabled = True
                    records.append(rec)
                continue
            title = link["anchor"][:200]
            cid = record_fingerprint(title, source.id, None)
            if cid in table_ids:
                continue
            title_dates = extract_dates(title)
            is_jee = source.id == "SRC-11"
            rec = Campaign(
                campaign_id=cid,
                source_id=source.id,
                organization=source.organization,
                title=title,
                category=_CATEGORY_FOR.get(source.category, "OTHER"),
                official_pdf_url=link["url"],
                application_url=clean_url(source.url),
                confirmed=False,
                info_status="INFERRED",
                exam_id="EXAM-01" if is_jee else None,
                notify_enabled=True if is_jee else False,
                dates=[ImportantDate(date_type="APPLICATION_END",
                                     event_date=d["date"], confirmed=False)
                       for d in title_dates[:1]],
            )
            records.append(rec)
        return records

    # table extraction uses page.raw_html directly (see _records_from_page)

    def _record_from_pdf(self, source, link) -> Campaign | None:
        http = HTTPFetcher(timeout=self.settings.request_timeout_seconds,
                           max_retries=2, backoff=self.settings.retry_backoff_seconds,
                           min_delay=1.0, max_delay=2.0)
        result = http.fetch(link["url"])
        if not result.ok or not result.content:
            logger.warning("PDF fetch failed {}: {}", link["url"], result.error)
            return None
        from .parsers.pdf_parser import parse as pdf_parse
        parsed = pdf_parse(result.content, filename_hint=link["anchor"])
        if not parsed.ok:
            logger.warning("PDF parse failed {}: {} (preserving source link; "
                           "marked REQUIRES_VERIFICATION)", link["url"], parsed.error)
            return Campaign(
                campaign_id=record_fingerprint(link["anchor"], source.id, None),
                source_id=source.id,
                organization=source.organization,
                title=link["anchor"][:200],
                category=_CATEGORY_FOR.get(source.category, "OTHER"),
                official_pdf_url=link["url"],
                application_url=clean_url(source.url),
                confirmed=False,
                info_status="REQUIRES_VERIFICATION",
            )
        title = parsed.title or link["anchor"][:200]
        dates = extract_dates(parsed.text)
        end_dates = [d for d in dates if d["iso"] >= self.today.isoformat()]
        dbound = parsed.metadata or {}
        return Campaign(
            campaign_id=record_fingerprint(title, source.id, None),
            source_id=source.id,
            organization=source.organization,
            title=title,
            category=_CATEGORY_FOR.get(source.category, "OTHER"),
            official_pdf_url=link["url"],
            application_url=clean_url(source.url),
            confirmed=True,
            info_status="OFFICIAL",
            dates=[ImportantDate(date_type="APPLICATION_END", event_date=d["date"],
                                 confirmed=True) for d in end_dates[:1]],
        )

    def _events_from_page(self, source, page) -> list[ChangeEvent]:
        """Signal-keyword events on the page body for tracked campaigns.

        SRC-11 (NTA) NEVER scans the whole `page.text` blob: fallback
        endpoints like nta.ac.in/NoticeBoardArchive mix UGC-NET Result /
        NEET Corrigendum into the body, which would attach to
        LOCKED-EXAM-01's title and leak past focus_filter. Only individual
        lines/sentences that BOTH match is_jee_main_text AND are not
        Session-1-only (closed Jan 2026 window) are scanned.
        """
        events: list[ChangeEvent] = []
        body = page.text or ""
        tracked = [c for c in self._all_campaigns
                   if c.source_id == source.id or c.official_pdf_url == source.url]
        if source.id == "SRC-11":
            units: list[str] = []
            for line in body.splitlines():
                line = line.strip()
                if not line:
                    continue
                # Also sentence-split long single-line blobs.
                for part in re.split(r"(?<=[.!?])\s+", line):
                    part = part.strip()
                    if part:
                        units.append(part)
            scan_text = "\n".join(
                u for u in units
                if is_jee_main_text(u) and not is_session1_only(u))
        else:
            scan_text = body
        for c in tracked:
            for kind, ctype in (("CORRIGENDUM", ChangeType.CORRIGENDUM),
                                ("POSTPONED", ChangeType.POSTPONED),
                                ("RESULT", ChangeType.RESULT_RELEASED),
                                ("ADMIT_CARD", ChangeType.ADMIT_CARD_RELEASED)):
                if signal_present(scan_text, kind):
                    events.append(ChangeEvent(
                        campaign_id=c.campaign_id, source_id=source.id,
                        title=c.title, change_type=ctype, priority="P1",
                        summary=(f"{kind} signal observed on "
                                 f"{source.organization} for {c.title}.")))
                    break
        return events

    def _reconcile(self, campaigns: list[Campaign],
                   discovered: list[Campaign]) -> list[ChangeEvent]:
        """Diff discovered records against known campaigns (STAGE 3)."""
        events: list[ChangeEvent] = []
        known = {c.campaign_id: c for c in campaigns}
        for rec in discovered:
            prev = known.get(rec.campaign_id)
            if prev is None:
                # brand-new record not previously tracked
                campaigns.append(rec)
                known[rec.campaign_id] = rec
                events.append(diff_records(None, rec, self.today))
                continue
            # merge observed fields into the previous record and diff deeply
            working = prev.model_copy(deep=True)
            ev = diff_records(working, rec, self.today)
            # merge observed fields into the previous record (dates etc.)
            prev.merge_from(rec)
            prev.last_verified_at = datetime.now().astimezone().isoformat()
            if ev.change_type == ChangeType.NO_CHANGE:
                continue
            events.append(ev)
        self.stats["changes_detected"] = sum(
            1 for e in events if e.change_type != ChangeType.NO_CHANGE)
        return events

    def _persist_campaigns(self, campaigns: list[Campaign]) -> None:
        state = self.store.read_master_state()
        state["active_campaigns"] = {c.campaign_id: c.to_json_dict()
                                     for c in campaigns}
        state["last_run_timestamp"] = datetime.now().astimezone().isoformat()
        self.store.write_master_state(state)

    def _dispatch(self, text: str) -> bool:
        """Send via Telegram. Returns True only when delivery succeeded."""
        disp = TelegramDispatcher(self.settings.telegram_bot_token,
                                  self.settings.telegram_chat_id,
                                  timeout=self.settings.telegram_timeout_seconds,
                                  fallback_dir=Path("logs"))
        result = disp.send(text)
        if result.ok:
            self.stats["notifications_sent"] += 1
            logger.info("Telegram brief dispatched (message_id={})", result.message_id)
            return True
        self.stats["notifications_failed"] += 1
        logger.error("Telegram dispatch failed: {}", result.error)
        return False

    def _log_run(self, started: datetime) -> None:
        if not self.mirror:
            return
        try:
            with self.mirror.conn() as conn:
                conn.execute(
                    "INSERT INTO run_log (run_id, started_at, finished_at, "
                    "sources_checked, sources_failed, records_found, "
                    "alerts_generated, notifications_sent, fatal_error) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (started.isoformat(), started.isoformat(),
                     datetime.now().astimezone().isoformat(),
                     self.stats["sources_checked"], self.stats["sources_failed"],
                     self.stats["records_found"], self.stats["alerts_generated"],
                     self.stats["notifications_sent"], None))
        except Exception as exc:
            logger.warning("run_log write failed: {}", exc)

    @property
    def _all_campaigns(self) -> list[Campaign]:
        return getattr(self, "_all_campaigns_store", [])

    @_all_campaigns.setter
    def _all_campaigns(self, value: list[Campaign]) -> None:
        self._all_campaigns_store = value


def _overlay_seed_curation(stored: Campaign, seed: Campaign) -> None:
    """Apply HUMAN-CURATED seed fields onto an already-persisted campaign.

    config/campaigns.toml is maintained by a human against official documents;
    state/master_state.json is maintained by the pipeline. When both know a
    campaign, the seed wins ONLY for the curated fields below — everything
    runtime/extracted (title, status, lifecycle_stage, vacancies, URLs,
    relevance, hashes, date types absent from the seed, …) stays untouched.

    Overlaid fields (exhaustive):
      * dates      — per date_type upsert via Campaign.set_date (replace-in-place;
                     never duplicates; seed-absent date types are preserved)
      * confirmed  — campaign-level confirmation flag (gates deadline alerts)
      * notes      — provenance / DATE EVIDENCE audit trail (only when non-empty)
      * exam_id, notify_enabled, height fields, eligibility flags
                   — curated focus-mode / eligibility fields from TOML
    """
    for d in seed.dates:
        stored.set_date(d.date_type, d.event_date, confirmed=d.confirmed)
    stored.confirmed = seed.confirmed
    if seed.notes:
        stored.notes = seed.notes
    # Curated focus-mode + eligibility overlay (TOML is source of truth).
    stored.exam_id = seed.exam_id
    stored.notify_enabled = seed.notify_enabled
    stored.min_height_cm_general = seed.min_height_cm_general
    stored.min_height_cm_kumaoni = seed.min_height_cm_kumaoni
    stored.hill_relaxation_allowed = seed.hill_relaxation_allowed
    stored.min_academic_level = seed.min_academic_level
    stored.mandatory_subjects = seed.mandatory_subjects
    stored.requires_class12_pcm = seed.requires_class12_pcm
    stored.requires_btech_cse = seed.requires_btech_cse
    stored.requires_graduate_any = seed.requires_graduate_any
    stored.admission = seed.admission
    stored.min_percentage = seed.min_percentage


def _gh_error(title: str, message: str) -> None:
    """Emit GitHub Actions ::error:: annotations (readable via Checks API
    even when Azure job-log blobs are unreachable from sandboxes)."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    safe_title = title.replace("\n", " ")[:200]
    print(f"::error title={safe_title}::{message}", flush=True)
    for line in str(message).splitlines()[:30]:
        clean = line.rstrip("\r")
        if clean:
            print(f"::error::{clean}", flush=True)


def _safe_application_dates(raw: object) -> list[ImportantDate]:
    """Parse a table-row date into APPLICATION_END; never raise on garbage."""
    if not raw:
        return []
    try:
        iso = str(raw).strip()[:10]
        return [ImportantDate(date_type="APPLICATION_END",
                              event_date=date.fromisoformat(iso),
                              confirmed=False)]
    except Exception:
        return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Indian Defence Exam & Career Intelligence")
    parser.add_argument("--dry-run", action="store_true",
                        help="Run the pipeline and print the report without dispatching")
    parser.add_argument("--force-alert", action="store_true",
                        help="Emit a test brief even if nothing changed")
    parser.add_argument("--source", type=str, default=None,
                        help="Restrict the run to a single source id (e.g. SRC-01)")
    parser.add_argument("--no-browser", action="store_true",
                        help="Skip Playwright/browser-based sources")
    parser.add_argument("--state-dir", type=Path, default=None,
                        help="Override the state directory")
    parser.add_argument("--offline", action="store_true",
                        help="Skip all network fetching (build report from state only)")
    args = parser.parse_args(argv)

    try:
        settings = get_settings()
    except Exception as exc:
        # Never die silently in CI — log the exact config problem.
        setup_logging("INFO", Path("logs"))
        msg = f"Configuration failed: {type(exc).__name__}: {exc}"
        logger.error(msg)
        _gh_error("Defence Monitor configuration", msg)
        return 1
    setup_logging(settings.log_level, Path("logs"))

    try:
        pipeline = Pipeline(settings, state_dir=args.state_dir,
                            no_browser=args.no_browser,
                            for_real=not args.dry_run)
        if settings.use_sqlite_mirror:
            try:
                pipeline.mirror = SQLiteMirror(settings.sqlite_db_path)
                pipeline.mirror.init_schema()
            except Exception as exc:
                logger.warning("SQLite mirror disabled: {}", exc)

        pipeline.run(only_source=args.source, force_alert=args.force_alert,
                     offline=args.offline)
    except Exception:
        logger.exception("Pipeline run failed")
        tb = traceback.format_exc(limit=15)
        _gh_error("Defence Monitor pipeline",
                  f"Pipeline run failed:\n{tb}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
