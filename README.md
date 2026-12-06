# Indian Defence Exam & Career Intelligence System

An autonomous, scheduled, **₹0-recurring-cost** monitoring system that watches
official Government of India defence, military, research, paramilitary and
intelligence recruitment portals, detects meaningful changes (new ads,
corrigenda, deadline shifts, admit cards, results), evaluates them against a
configurable candidate profile, and delivers a de-duplicated daily Telegram
briefing — **only when there is something actionable**.

`PROJECT_HANDOFF.md` remains the detailed, authoritative specification. This
README covers running, configuring and operating the implementation.

---

## JEE-Main-Only Focus Mode (active until 07 April 2027)

Current operating mode during Class 12 CBSE Board preparation:

| Rule | Behaviour |
| :--- | :--- |
| **Only `EXAM-01` may alert** | `NTA JEE (Main) 2027 Session 2` — `notify_enabled = true` |
| **Other 5 locked exams are muted** | `EXAM-02`–`EXAM-06` stay configured with `notify_enabled = false` |
| **Zero daily digest spam** | With `DISPATCH_ONLY_WHEN_ALERTS=true` and no new JEE alerts, Telegram is **not** called (log: “No new JEE Main alerts today — skipping Telegram dispatch (silence mode active).”) |
| **Zero NTA 403 spam** | Geo-blocked `.gov.in` fetches are logged only — never pushed as Telegram failures |
| **No unrelated NTA exams** | NEET / UGC-NET / CSIR-NET / CMAT / GPAT / CUET notices are deterministically ignored |

### The 6 locked written exams (2027–2031)

| ID | Exam | Notify now | Unlocks (careers) |
| :-- | :--- | :--- | :--- |
| `EXAM-01` | **NTA JEE (Main) 2027 — Session 2** | ✅ **YES** | LU & BBAU B.Tech CSE (UPTAC), Army 10+2 TES, Navy 10+2 B.Tech |
| `EXAM-02` | UPSC NDA & NA (I & II) 2027 | ❌ muted | Army, Navy, IAF Ground Duty Tech/Non-Tech (Flying excluded at 155 cm) |
| `EXAM-03` | GATE CS & DA (target 2030/31) | ❌ muted | NTRO/NCIIPC, IB ACIO-II/Tech, DRDO CAIR/DYSL-AI, DRDO Scientist B, ADA Scientist B, DRDO JRF, IAF AE-L GATE Entry |
| `EXAM-04` | IAF AFCAT (+ EKT) (target 2031+) | ❌ muted | IAF AE-L Tech, IAF Weapon Systems (Flying excluded) |
| `EXAM-05` | ICG CGCAT Asst Commandant GD (target 2031+) | ❌ muted | Permanent Assistant Commandant GD (Kumaoni min 152 cm) |
| `EXAM-06` | UPSC CDS IMA/INA/OTA (target 2030/31) | ❌ muted | Indian Navy INA PC, Indian Army IMA & OTA |

**Verified JEE Main Session 2 dates** (NTA Information Bulletin, 24 Oct 2026):

| Milestone | Date | Alerts |
| :--- | :--- | :--- |
| Application opens | **2027-01-05** | T-3, T-1, **T-0 (P0)** |
| Application closes | **2027-02-03** (11:50 PM IST) | T-7, T-3, T-1, **T-0 (P0)** |
| City intimation | **2027-03-12** | T-1, T-0 |
| Admit card | **2027-03-25** | T-1, T-0 |
| Exam days | **2027-04-02 … 07** | T-3, T-1 |

Official portal: <https://jeemain.nta.nic.in/>

### Unlock all 6 exams after 07 April 2027 (one line)

Set this GitHub Actions secret **or** `.env` variable — no code change:

```bash
ALLOWED_ALERT_EXAM_IDS=["ALL"]
```

(In GitHub Actions: *Settings → Secrets and variables → Actions → New
repository secret*, name `ALLOWED_ALERT_EXAM_IDS`, value `["ALL"]`. The
workflow already maps this env var.) Optionally also flip individual
`notify_enabled = true` flags in `config/campaigns.toml` if you want only a
subset.

---

## What it does

```
Official Source → Fetch → Parse → Normalize → Store → Compare → Detect Change
→ Relevance → Alert → Notification → Log Execution
```

- Monitors a registry of **29 official source endpoints** (only the JEE/NTA
  source is `active=true` while Focus Mode is on — see `config/sources.toml`).
- Tracks the **6 locked written exams** above across the lifecycle.
- Classifies every opportunity as **CURRENTLY_ELIGIBLE**,
  **POTENTIALLY_ELIGIBLE_FUTURE**, **NOT_ELIGIBLE**, or **REQUIRES_VERIFICATION**.
- **Height gate:** Kumaoni Hill Certificate gives a statutory **−5 cm**
  relaxation where allowed (Army Officer 152.5 cm, Navy Officer 152 cm, IAF
  Ground Duty/Weapon Systems 152 cm, ICG Assistant Commandant GD 152 cm).
  Flying/Pilot (162–162.5 cm) and CAPF/Police (163–165 cm) remain
  `NOT_ELIGIBLE` at 155 cm.
- Change detection is a deterministic 4-stage pipeline (transport
  conditional-GET → normalized content hash → structured entity diff → deadline
  milestone audit). Unchanged content and cosmetic edits never alert.
- Alerts carry **P0–P3** priorities and are de-duplicated by a SHA-256
  fingerprint ledger that includes `date_type` + `target_date` (collision-safe).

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
.github/workflows/daily_monitor.yml   # scheduled CI run (+ optional proxy env)
config/sources.toml                   # source registry (JEE/NTA active only)
config/campaigns.toml                 # 6 locked-exam tracking registry (seeds)
src/
  config.py         persons.py        models.py     campaign.py
  normalization.py  fingerprint.py    sources.py
  core/    change_detector  deadline_tracker  relevance_filter  alert_engine
           focus_filter                      # JEE-Main-Only gate
  fetchers/            base  http_fetcher  browser_fetcher
  parsers/  html_parser  pdf_parser  regex_engine
  storage/  json_store  sqlite_mirror
  dispatchers/         base  telegram_bot  report_builder
  runner.py                           # pipeline orchestrator / CLI
state/                                # git-tracked JSON state (6 campaigns)
tests/                                # pytest suite (offline, mock transport)
```

## Requirements

- Python 3.11+
- (Optional) Playwright + Chromium — NTA fallback when Akamai returns 403.
- (Optional) `curl_cffi` — browser-impersonation fetch for NTA; if installed
  it is used automatically, otherwise the fetcher falls back to `requests`
  with browser-grade headers.

## Installation

```bash
git clone <repo-url>
cd Notification-Tracker-
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt

# Optional (NTA resilience / dynamic portals):
playwright install chromium --with-deps
pip install curl_cffi
```

## Configuration

```bash
cp .env.example .env   # then edit
```

| Variable | Required | Purpose |
| :--- | :--- | :--- |
| `TELEGRAM_BOT_TOKEN` | for dispatch | From `@BotFather` |
| `TELEGRAM_CHAT_ID` | for dispatch | Your numeric chat id |
| `ALLOWED_ALERT_EXAM_IDS` | optional | Focus Mode gate; default `["EXAM-01"]`; set `["ALL"]` after 07 Apr 2027 |
| `DISPATCH_ONLY_WHEN_ALERTS` | optional | `true` (default) = silence when no JEE alerts |
| `HTTP_PROXY_URL` / `NTA_RELAY_URL` | optional | Relay/proxy for Akamai-geo-fenced NTA on US runners |
| `USER_DOB`, `USER_HEIGHT_CM`, … | optional | Candidate profile overrides (defaults = exact verified profile) |
| `USE_SQLITE_MIRROR` | optional | `true` to write the local SQLite mirror |
| `APP_ENV` | optional | `production` (CI) / `development` |

All secrets load from environment variables (GitHub Actions secrets or `.env`).

### Required GitHub Actions secrets

| Secret | Required | Notes |
| :--- | :--- | :--- |
| `TELEGRAM_BOT_TOKEN` | ✅ | Bot token from `@BotFather` |
| `TELEGRAM_CHAT_ID` | ✅ | Numeric chat id of the destination |
| `ALLOWED_ALERT_EXAM_IDS` | optional | e.g. `["ALL"]` post-2027-04-07 |
| `HTTP_PROXY_URL` | optional | Plug-in proxy for NTA 403 |
| `NTA_RELAY_URL` | optional | Cloudflare Worker / relay prefix for NTA |

## Running locally

```bash
# full test suite (offline — mock transport only, no live websites)
pytest tests/ -v

# offline dry run — prints the morning brief, does NOT send Telegram
python -m src.runner --offline --dry-run

# real run: fetch sources, detect changes, dispatch Telegram briefing
python -m src.runner

# one-time Telegram test (verifies wiring end-to-end)
python -m src.runner --force-alert

# restrict to one source / subset
python -m src.runner --dry-run --source SRC-11
```

Flags: `--dry-run`, `--force-alert`, `--source <id>`, `--no-browser`,
`--offline`, `--state-dir <path>`.

### Trigger a one-time Telegram test from GitHub

The workflow supports manual runs: **Actions → Indian Defence Intelligence
Daily Monitor → Run workflow**. A `--force-alert` test brief can also be sent
locally with `python -m src.runner --force-alert` (bypasses silence mode,
lists only JEE Main).

## Scheduling

- **Cloud (default):** `.github/workflows/daily_monitor.yml` runs at 23:30 UTC
  (05:00 IST) and 00:30 UTC (catch-up), and can be triggered manually from the
  GitHub *Actions* tab. It commits updated `state/` files back to the repo.
  Required repo settings: *Settings → Actions → General → Workflow permissions*
  → **Read and write permissions**. Add `TELEGRAM_BOT_TOKEN` /
  `TELEGRAM_CHAT_ID` as repository **secrets**.
- **Local (backup):** schedule `python -m src.runner` via cron/Task Scheduler.

## Notifications

Telegram Markdown brief, split at section boundaries if >4000 chars. In Focus
Mode the brief shows **only** actionable JEE Main alerts, verified Session 2
dates, and official `jeemain.nta.nic.in` links — never muted exams or
source-failure clutter. Priorities flow OFFICIAL → VERIFIED → RELEVANT →
NEW/CHANGED → ACTIONABLE. Unconfirmed entries are explicitly labelled
`[EXPECTED CALENDAR — UNCONFIRMED]` and can never generate deadline alerts.
On delivery failure the brief is written to `logs/fallback_brief_*.md` and
never crashes the run. **When there are no new JEE alerts, Telegram is not
called at all** (no “no action required” digest).

## NTA 403 resilience (US GitHub runners)

Akamai fronts `jeemain.nta.nic.in` and often returns HTTP 403 to cloud-runner
IPs. The fetcher degrades gracefully in this order:

1. Browser-grade headers + optional `curl_cffi` Chrome impersonation
2. Official fallback endpoints (`/public-notices/`, `exams.nta.ac.in/JEE/`,
   `nta.ac.in/NoticeBoardArchive`, wp-json/feed)
3. Playwright Chromium (if installed)
4. Optional `HTTP_PROXY_URL` / `NTA_RELAY_URL` relay (zero-code plug-in)

Failures are **logged only** — never Telegram-spammed. Deadline milestones for
the verified JEE Session 2 calendar still dispatch deterministically from the
seed dates regardless of live fetch outcome.

## Troubleshooting

| Symptom | Cause / fix |
| :--- | :--- |
| No Telegram message | Silence mode (no JEE alerts) is expected; use `--force-alert` to test wiring |
| “SOURCE FAILURE SRC-11 … HTTP 403” | Akamai geo-block; set `HTTP_PROXY_URL`/`NTA_RELAY_URL` or install Playwright/curl_cffi |
| All sources “SOURCE UNAVAILABLE” | Network/egress issue; retry later — state is preserved |
| `playwright` errors | Chromium not installed; NTA still works via headers/curl_cffi/fallbacks |
| SQLite errors | Check write permissions on `data/`; mirror is optional |

## Security

- `.env`, databases, logs, and Playwright binaries are git-ignored.
- Never commit tokens. Credentials are injected via CI secrets / `.env`.
- Polite crawling: ≤3 concurrent requests, per-domain back-off, descriptive UA,
  robots.txt courtesy. No authentication/CAPTCHA bypass, no auto-application.

## Limitations & status

- **Focus Mode is intentional:** only JEE Main Session 2 alerts until
  07 April 2027. The other 5 locked exams are configured and ready to unlock
  with one env change.
- Deterministic extraction is intentionally conservative: anything it cannot
  confirm is reported as `REQUIRES_VERIFICATION`, never guessed. No marks,
  ranks, medical details, unannounced dates, vacancies, application numbers,
  or links are invented.
- Not tested here: real Telegram delivery (no live token), real scheduled CI
  run (needs the GitHub repo + secrets), live scraping of Akamai-gated NTA.
  The offline test suite (90 tests) passes.

## Cost

₹0 recurring. GitHub Actions free tier (2,000 Linux minutes/month; this uses
~2 min/day), Telegram Bot API (free), SQLite/JSON (local), all dependencies
open-source. No paid APIs, proxies, hosting, or AI endpoints.
