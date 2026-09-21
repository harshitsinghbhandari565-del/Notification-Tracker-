# =============================================================================
# Local SQLite mirror (PROJECT_HANDOFF.md §9.2 schema).
# Optional on-disk relational archive for offline audit; the JSON state
# remains the source of truth for scheduling. WAL mode, idempotent upserts.
# =============================================================================
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from ..campaign import Campaign

SCHEMA = """
CREATE TABLE IF NOT EXISTS organizations (
    org_id TEXT PRIMARY KEY,
    name TEXT,
    category TEXT,
    base_url TEXT
);
CREATE TABLE IF NOT EXISTS source_pages (
    page_id TEXT PRIMARY KEY,
    org_id TEXT,
    url TEXT,
    scraping_strategy TEXT,
    active INTEGER DEFAULT 0,
    last_checked_at TEXT,
    status_code INTEGER
);
CREATE TABLE IF NOT EXISTS examinations (
    exam_id TEXT PRIMARY KEY,
    org_id TEXT,
    name TEXT,
    career_category TEXT,
    is_relevant_to_btech_cse INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS recruitment_campaigns (
    campaign_id TEXT PRIMARY KEY,
    exam_id TEXT,
    source_id TEXT,
    organization TEXT,
    title TEXT,
    lifecycle_stage TEXT,
    status TEXT,
    category TEXT,
    official_pdf_url TEXT,
    application_url TEXT,
    confirmed INTEGER DEFAULT 0,
    last_verified_at TEXT
);
CREATE TABLE IF NOT EXISTS important_dates (
    date_id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT,
    date_type TEXT,
    event_timestamp TEXT,
    is_confirmed INTEGER DEFAULT 0,
    UNIQUE(campaign_id, date_type)
);
CREATE TABLE IF NOT EXISTS vacancies (
    vacancy_id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT,
    total INTEGER,
    branch_name TEXT,
    category_json TEXT,
    UNIQUE(campaign_id, branch_name)
);
CREATE TABLE IF NOT EXISTS eligibility_rules (
    rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT,
    min_academic_level TEXT,
    mandatory_subjects TEXT,
    dob_start TEXT,
    dob_end TEXT,
    min_pct REAL,
    UNIQUE(campaign_id)
);
CREATE TABLE IF NOT EXISTS detected_changes (
    change_id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT,
    detected_at TEXT,
    change_type TEXT,
    diff_summary TEXT
);
CREATE TABLE IF NOT EXISTS alert_history (
    alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT UNIQUE,
    priority TEXT,
    content TEXT,
    dispatched_at TEXT,
    notification_status TEXT DEFAULT 'SENT'
);
CREATE TABLE IF NOT EXISTS run_log (
    run_id TEXT PRIMARY KEY,
    started_at TEXT,
    finished_at TEXT,
    sources_checked INTEGER,
    sources_failed INTEGER,
    records_found INTEGER,
    alerts_generated INTEGER,
    notifications_sent INTEGER,
    fatal_error TEXT
);
"""


class SQLiteMirror:
    def __init__(self, db_path: str | Path = "data/defence_history.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def conn(self):
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.conn() as c:
            c.executescript(SCHEMA)

    # -- upsert helpers -------------------------------------------------------
    def upsert_campaign(self, c: Campaign) -> None:
        with self.conn() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO recruitment_campaigns
                   (campaign_id, exam_id, source_id, organization, title,
                    lifecycle_stage, status, category, official_pdf_url,
                    application_url, confirmed, last_verified_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (c.campaign_id, c.exam_id, c.source_id, c.organization, c.title,
                 c.lifecycle_stage.value if hasattr(c.lifecycle_stage, "value") else str(c.lifecycle_stage),
                 c.status.value if hasattr(c.status, "value") else str(c.status),
                 c.category, c.official_pdf_url, c.application_url,
                 int(c.confirmed), c.last_verified_at),
            )
            for d in c.dates:
                conn.execute(
                    """INSERT OR REPLACE INTO important_dates
                       (campaign_id, date_type, event_timestamp, is_confirmed)
                       VALUES (?,?,?,?)""",
                    (c.campaign_id, d.date_type, d.event_date.isoformat(),
                     int(d.confirmed)),
                )
            if c.dob_range or c.min_academic_level or c.min_percentage is not None:
                conn.execute(
                    """INSERT OR REPLACE INTO eligibility_rules
                       (campaign_id, min_academic_level, mandatory_subjects,
                        dob_start, dob_end, min_pct)
                       VALUES (?,?,?,?,?,?)
                       ON CONFLICT(campaign_id) DO UPDATE SET
                         min_academic_level=excluded.min_academic_level,
                         mandatory_subjects=excluded.mandatory_subjects,
                         dob_start=excluded.dob_start,
                         dob_end=excluded.dob_end,
                         min_pct=excluded.min_pct""",
                    (c.campaign_id, c.min_academic_level,
                     ",".join(c.mandatory_subjects),
                     (c.dob_range or {}).get("start"), (c.dob_range or {}).get("end"),
                     c.min_percentage),
                )

    def log_change(self, campaign_id: str, change_type: str,
                   diff_summary: str, detected_at: str) -> None:
        with self.conn() as conn:
            conn.execute(
                "INSERT INTO detected_changes (campaign_id, detected_at, change_type, diff_summary) "
                "VALUES (?,?,?,?)",
                (campaign_id, detected_at, change_type, diff_summary))

    def record_alert(self, fingerprint: str, priority: str, content: str,
                     dispatched_at: str, status: str = "SENT") -> bool:
        """Insert alert with UNIQUE fingerprint; returns False if duplicate."""
        with self.conn() as conn:
            try:
                conn.execute(
                    "INSERT INTO alert_history (fingerprint, priority, content, dispatched_at, notification_status) "
                    "VALUES (?,?,?,?,?)",
                    (fingerprint, priority, content, dispatched_at, status))
                return True
            except sqlite3.IntegrityError:
                return False
