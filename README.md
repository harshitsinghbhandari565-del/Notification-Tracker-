# Indian Defence Exam & Career Intelligence System

An autonomous, scheduled, **₹0-recurring-cost** monitoring system that watches
official Government of India defence, military, research, paramilitary and
intelligence recruitment portals, detects meaningful changes (new ads,
corrigenda, deadline shifts, admit cards, results), evaluates them against a
configurable candidate profile, and delivers a de-duplicated daily Telegram
briefing.

`PROJECT_HANDOFF.md` remains the detailed, authoritative specification. This
README covers running, configuring and operating the implementation.

---

## What it does

```
Official Source → Fetch → Parse → Normalize → Store → Compare → Detect Change
→ Relevance → Alert → Notification → Log Execution
```

- Monitors a registry of **28 official source endpoints** (5 enabled for live
  polling by default; the remainder registered pending verification/browser
  setup — see `config/sources.toml`).
- Tracks **20 recurring recruitment pathways** (NDA, TES, Navy B.Tech, CDS,
  AFCAT, TGC, SSC-Tech, Navy SSC-IT, ICG, DRDO Scientist 'B', CAPF AC, SSC CPO,
  IB ACIO, NTRO, BEL, HAL, Agniveer ×3, Navik) across the lifecycle.
- Classifies every opportunity as **CURRENTLY_ELIGIBLE**,
  **POTENTIALLY_ELIGIBLE_FUTURE**, **NOT_ELIGIBLE**, or **REQUIRES_VERIFICATION**.
- Change detection is a deterministic 4-stage pipeline (transport
  conditional-GET → normalized content hash → structured entity diff → deadline
  milestone audit). Unchanged content and cosmetic edits never alert.
- Alerts carry **P0–P3** priorities and are de-duplicated by a SHA-256
  fingerprint ledger.

## Architecture

Python 3.11 application; two persistence tiers:

| Tier | Where | Storage |
| :--- | :--- | :--- |
| **Cloud primary** | GitHub Actions (cron `30 23 * * *` = 05:00 IST) | Git-tracked JSON in `state/` |
| **Local mirror** | Your PC (Windows/Linux/macOS) | SQLite (`data/defence_history.db`) |

Notification channel: **Telegram Bot API** (free, no per-message cost).

Deterministic core only — no paid AI, no paid APIs, no paid hosting. An
optional AI post-processing hook is disabled by default and is never a single
point of failure.

### Repository layout

```
.github/workflows/daily_monitor.yml   # scheduled CI run
config/sources.toml                   # 28-source monitoring registry
config/campaigns.toml                 # 20-pathway tracking registry (seeds)
src/
  config.py         persons.py        models.py     campaign.py
  normalization.py  fingerprint.py    sources.py
  core/    change_detector  deadline_tracker  relevance_filter  alert_engine
  fetchers/            base  http_fetcher  browser_fetcher
  parsers/  html_parser  pdf_parser  regex_engine
  storage/  json_store  sqlite_mirror
  dispatchers/         base  telegram_bot  report_builder
  runner.py                           # pipeline orchestrator / CLI
state/                                # git-tracked JSON state
tests/                                # pytest suite (offline, mock transport)
```

## Requirements

- Python 3.11+
- (Optional) Playwright + Chromium — only for dynamic portals
  (ssc.gov.in, joinindianarmy.nic.in), which are disabled until verified.

## Installation

```bash
git clone <repo-url>
cd Notification-Tracker-
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt

# Optional (dynamic-portal sources only):
playwright install chromium --with-deps
```

## Configuration

```bash
cp .env.example .env   # then edit
```

| Variable | Required | Purpose |
| :--- | :--- | :--- |
| `TELEGRAM_BOT_TOKEN` | for dispatch | From `@BotFather` |
| `TELEGRAM_CHAT_ID` | for dispatch | Your numeric chat id |
| `USER_DOB`, `USER_STREAM`, … | optional | Candidate profile overrides (defaults = project spec) |
| `USE_SQLITE_MIRROR` | optional | `true` to write the local SQLite mirror |
| `APP_ENV` | optional | `production` (CI) / `development` |

All secrets load from environment variables (GitHub Actions secrets or `.env`).

## Running locally

```bash
# full test suite (offline — mock transport only, no live websites)
pytest tests/ -v

# end-to-end dry run — prints the morning brief, does NOT send Telegram
python -m src.runner --dry-run

# real run: fetch sources, detect changes, dispatch Telegram briefing
python -m src.runner

# force a test brief (verifies Telegram wiring end-to-end)
python -m src.runner --force-alert

# restrict to one source / subset
python -m src.runner --dry-run --source SRC-01
```

Flags: `--dry-run`, `--force-alert`, `--source <id>`, `--no-browser`,
`--offline`, `--state-dir <path>`.

## Scheduling

- **Cloud (default):** `.github/workflows/daily_monitor.yml` runs at 23:30 UTC
  (05:00 IST) and 00:30 UTC (catch-up), and can be triggered manually from the
  GitHub *Actions* tab. It commits updated `state/` files back to the repo.
  Required repo settings: *Settings → Actions → General → Workflow permissions*
  → **Read and write permissions**. Add `TELEGRAM_BOT_TOKEN` /
  `TELEGRAM_CHAT_ID` as repository **secrets**.
- **Local (backup):** schedule `python -m src.runner` via cron/Task Scheduler.

## Notifications

Telegram Markdown brief, split at section boundaries if >4000 chars. Priorities
flow OFFICIAL → VERIFIED → RELEVANT → NEW/CHANGED → ACTIONABLE. Unconfirmed
entries are explicitly labelled `[EXPECTED CALENDAR — UNCONFIRMED]` and can
never generate deadline alerts. On delivery failure the brief is written to
`logs/fallback_brief_*.md` and never crashes the run.

## Troubleshooting

| Symptom | Cause / fix |
| :--- | :--- |
| No Telegram message | Set `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`; check `--force-alert` |
| All sources "SOURCE UNAVAILABLE" | Network/egress issue; retry later — state is preserved |
| `playwright` errors | Chromium not installed; those sources are inactive by default |
| SQLite errors | Check write permissions on `data/`; mirror is optional |

## Security

- `.env`, databases, logs, and Playwright binaries are git-ignored.
- Never commit tokens. Credentials are injected via CI secrets / `.env`.
- Polite crawling: ≤3 concurrent requests, per-domain back-off, descriptive UA,
  robots.txt courtesy. No authentication/CAPTCHA bypass, no auto-application.

## Limitations & status

- **Live source verification is pending** on the disabled registry sources (the
  URLs come verbatim from the handoff and have not been live-verified in this
  environment; they are registered `active=false`, not invented). Browser
  automation (Playwright) install was not possible in the build sandbox and is
  isolated behind a graceful-degradation path.
- Deterministic extraction is intentionally conservative: anything it cannot
  confirm is reported as `REQUIRES_VERIFICATION`, never guessed.
- Not tested here: real Telegram delivery (no live token), real scheduled CI
  run (needs the GitHub repo + secrets), live scraping of the dynamically
  gated portals. The offline test suite (49 tests) passes.

## Cost

₹0 recurring. GitHub Actions free tier (2,000 Linux minutes/month; this uses
~2 min/day), Telegram Bot API (free), SQLite/JSON (local), all dependencies
open-source. No paid APIs, proxies, hosting, or AI endpoints.
