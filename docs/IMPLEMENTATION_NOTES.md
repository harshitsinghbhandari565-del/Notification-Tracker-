# Implementation Notes & Decision Sync

> `PROJECT_HANDOFF.md` remains the authoritative specification. This file
> records where the implementation made a **documented, intentional** decision
> that differs from (or extends) the handoff, per "keep documentation
> synchronized" (handoff §28 / task §28). Each entry: what changed, why, and
> impact.

## 0. JEE-Main-Only Focus Mode (2026-12 refactor)

- **What:** The system now tracks **only the 6 locked written exams**
  (`LOCKED-EXAM-01-JEE-MAIN` … `LOCKED-EXAM-06-UPSC-CDS`). Only `EXAM-01`
  (NTA JEE Main 2027 Session 2) has `notify_enabled=true`. All other 5 exams
  are fully configured with verified URLs/dates-or-placeholders but
  `notify_enabled=false`. A hard gate in `src/core/focus_filter.py` filters
  every `ChangeEvent` and `Alert` before dedup/dispatch:
  `notify_enabled==True` AND `exam_id ∈ allowed_alert_exam_ids` (unless
  `"ALL"`) AND (in focus mode) JEE keyword match for scraped events.
- **Why:** User directive during Class 12 CBSE Board preparation: zero
  notifications except JEE Main Session 2 registration/notice/city-intimation/
  admit-card/countdown milestones; zero daily digest spam; zero NTA HTTP 403
  Telegram spam from US GitHub runners.
- **Impact:** `ALLOWED_ALERT_EXAM_IDS` (default `["EXAM-01"]`) is the single
  env toggle. After **07 April 2027**, set `ALLOWED_ALERT_EXAM_IDS=["ALL"]`
  (one line — no code change) to unlock all 6 exams. `DISPATCH_ONLY_WHEN_ALERTS`
  (default `true`) suppresses Telegram entirely when `len(alerts)==0`.

## 1. Source registry — active vs. registered (handoff §4 implementation)

- **What:** The 29-entry registry is fully present (`config/sources.toml`).
  Only **SRC-11** (`jeemain.nta.nic.in`) is `active=true` while Focus Mode is
  on. `SRC-01` (UPSC), `SRC-08` (DRDO RAC), `SRC-05` (AFCAT), `SRC-07` (ICG)
  are `active=false` (muted exams / pending verification). `SRC-GATE`
  (`gate2027.iitr.ac.in`) was added, `active=false`.
- **URL fixes (verified against official portals):**
  - `SRC-05` AFCAT: `https://afcat.cdac.in/AFCAT/` → **`https://afcat.edcil.co.in/`**
  - `SRC-07` ICG: `…/cgcet/` typo → **`…/cgcat/`**
  - `SRC-11` NTA: unchanged canonical URL; resilience layered in the fetcher
    (see §8).
- **Why:** Focus Mode requires silence for non-JEE sources; AFCAT/CGCAT old
  URLs were deprecated/typo'd. Enabling muted sources blind would produce
  guaranteed run failures.
- **Impact:** Only JEE/NTA is polled live. Registry remains data-driven —
  flip `active=true` per exam when unlocking after 07 April 2027.

## 2. Synchronous requests-based fetcher (not async httpx)

- **What:** The HTTP fetcher is polite, sequential, with per-domain backoff.
  It uses `requests` for mature conditional-GET and retry ergonomics;
  `httpx` is pinned and used for the Telegram transport. Browser-grade
  headers, optional `curl_cffi` impersonation, NTA multi-endpoint fallback,
  and optional `HTTP_PROXY_URL`/`NTA_RELAY_URL` relay are layered on top.
- **Why:** The handoff calls for ≤3 concurrent requests and 2–4.5s per-domain
  delays. Akamai-fronted NTA blocks US cloud-runner IPs with HTTP 403 —
  resilience must degrade gracefully (headers → curl_cffi → fallback URLs →
  Playwright → relay), never crash or Telegram-spam.
- **Impact:** NTA 403 is logged only; verified Session 2 milestone alerts
  still dispatch deterministically from seed dates regardless of live fetch.

## 3. `state/` JSON schema keys

- **What:** `alert_ledger.json` uses `dispatched_fingerprints` (handoff
  §9.1 example); the reader tolerates a legacy `fingerprints` key.
  `master_state.json` uses `active_campaigns` and contains **only the 6
  locked exam campaigns** (`LOCKED-EXAM-01-JEE-MAIN` … `LOCKED-EXAM-06-UPSC-CDS`).
- **Why:** Aligning exactly with the focus-mode contract (no STATIC-01..20
  pathways remain).
- **Impact:** State files are readable against the handoff schema; old
  pathway state was purged on refactor.

## 4. Seed campaigns: 6 locked exams with verified ground-truth dates

- **What:** `config/campaigns.toml` registers **only the 6 locked exams**.
  - `LOCKED-EXAM-01-JEE-MAIN` (`EXAM-01`, `notify_enabled=true`): all five
    Session 2 dates `confirmed=true` (APPLICATION_START 2027-01-05,
    APPLICATION_END 2027-02-03, CITY_INTIMATION 2027-03-12, ADMIT_CARD
    2027-03-25, EXAM_DATE 2027-04-02) — evidence: NTA Information Bulletin
    dated 24 Oct 2026.
  - `LOCKED-EXAM-02-UPSC-NDA` (`EXAM-02`, muted): NDA-I dates confirmed
    (2026-12-02 / 2026-12-22 / 2027-04-11 per UPSC Notice 03/2027-NDA-I &
    Calendar 2027); NDA-II noted in `notes` (Notification 2027-05-12, Last
    Date 2027-06-01, Exam 2027-09-19).
  - `EXAM-03`–`06` (GATE/AFCAT/CGCAT/CDS): **no future dates invented** —
    `dates=[]`, `confirmed=false`, target-stage notes only. Unconfirmed
    calendar seeds never alert.
- **Why:** Prompt requires exact ground-truth URLs/dates and explicitly
  forbids inventing unannounced future dates.
- **Impact:** Only confirmed JEE Session 2 dates produce milestone alerts
  today; future cycles stay silent until official confirmation.

## 5. Height gate + Kumaoni relaxation (verified profile)

- **What:** `Person` carries `height_cm=155.0`, `category=GENERAL`,
  `current_city_state=LUCKNOW_UP`, `board_exam_finish_date=2027-03-31`.
  `Campaign` carries `min_height_cm_general` / `min_height_cm_kumaoni` /
  `hill_relaxation_allowed`. `_height_gate()` in `relevance_filter` runs
  after citizenship check. Kumaoni (Uttarakhand Hill Area Certificate) gives
  **−5 cm** where allowed: Army Officer 152.5, Navy Officer 152, IAF Ground
  Duty/Weapon Systems 152, ICG Assistant Commandant GD 152. Flying/Pilot
  (162–162.5) and CAPF/Police (163–165) stay `NOT_ELIGIBLE` at 155 cm even
  with relaxation.
- **Why:** Exact verified profile from the user; statutory hill-area
  relaxation must be deterministic, not guessed.
- **Impact:** NDA/CDS/AFCAT/CGCAT seeds encode the correct minimums; Flying
  and CAPF pathways are excluded from eligibility without inventing anything.

## 6. APPLICATION_START milestones + collision-safe fingerprints

- **What:** `deadline_tracker.MILESTONE_MAP` now includes
  `APPLICATION_START {3:P1, 1:P1, 0:P0}` alongside `APPLICATION_END
  {7:P2, 3:P1, 1:P0, 0:P0}`, `CITY_INTIMATION`/`ADMIT_CARD {1:P1, 0:P0}`,
  `EXAM_DATE {3:P1, 1:P1}`. `deadline_fingerprint()` hashes
  `campaign|date_type|DEADLINE_{delta}_DAYS|target|today`.
- **Why:** Prompt requires opening-day (T-0) and last-day (T-0) P0 alerts;
  T-7/T-3/T-1 for end-date; T-1/T-0 for city-intimation/admit-card; T-3/T-1
  for exam-date. Fingerprints must not collide across date types (same
  delta, different milestone).
- **Impact:** Idempotent ledger dedup between the 05:00 IST and 06:00 IST
  daily runs; no duplicate sends for the same crossing.

## 7. Silence mode & report scoping

- **What:** `Pipeline.run()` Phase G only calls Telegram when
  `dispatch_only_when_alerts` is false OR `len(alerts)>0` OR `--force-alert`.
  Otherwise it logs
  `“No new JEE Main alerts today — skipping Telegram dispatch (silence mode active).”`
  and does not call Telegram. `report_builder` shows only actionable JEE
  alerts, verified Session 2 dates, and official `jeemain.nta.nic.in` links —
  never muted exams or source-failure clutter. `--force-alert` emits one
  consolidated test brief listing only `notify_enabled`/EXAM-01 campaigns.
- **Why:** Zero daily “no action required” digest spam; zero muted-exam
  noise; force-test must still verify Telegram end-to-end.
- **Impact:** Telegram traffic is strictly actionable-JEE-only during Focus
  Mode.

## 8. NTA fetch resilience (Akamai 403 on US runners)

- **What:** `HTTPFetcher` sends browser-grade headers (Chrome UA, Sec-Fetch,
  Referer for NTA hosts), optionally uses `curl_cffi` Chrome impersonation
  when installed, probes official fallback endpoints
  (`jeemain.nta.nic.in/`, `/public-notices/`, `exams.nta.ac.in/JEE/`,
  `nta.ac.in/NoticeBoardArchive`, wp-json/feed), then Playwright Chromium,
  then optional `HTTP_PROXY_URL`/`NTA_RELAY_URL` relay. Failures log only —
  never Telegram.
- **Why:** Akamai denies ordinary GitHub-runner IPs with HTTP 403; the
  prompt forbids daily Telegram error spam for `.gov.in`/`.nic.in` 403s.
- **Impact:** Graceful silence on geo-block; verified milestone alerts still
  dispatch from seeds. Relay is a zero-code plug-in via env/secrets.

## 9. Seed overlay extends to focus/eligibility fields

- **What:** `_overlay_seed_curation` now also overlays `exam_id`,
  `notify_enabled`, height fields, and academic/eligibility flags from TOML
  onto persisted campaigns (in addition to dates/confirmed/notes).
- **Why:** TOML is the human-curated source of truth for focus-mode and
  eligibility; runtime must never silently mute/unmute exams.
- **Impact:** Unlocking after 07 April 2027 is a TOML/env change, not a
  state-file hand edit.

## 10. Optional AI layer

- **What:** Config exposes `AI_ENABLED` / `AI_PROVIDER` (default `false` /
  `none`) with **no** implementation wired yet.
- **Why:** Handoff §8.2 makes AI strictly optional and post-deterministic;
  task §29 says do not implement AI before the deterministic core functions.
- **Impact:** Core is 100% deterministic; adding AI later cannot break it.

## 11. Retry schedule & message splitting

- **What:** Telegram retry backoff is `(2, 8, 30)` seconds per handoff §16;
  the schedule is injectable for tests. Report >4,000 chars is split at
  `--------------------------------` section boundaries (handoff §10.1).
- **Why/impact:** unchanged behavior; made testable.

---

## Known limitations (honest status)

| Area | Status |
| :--- | :--- |
| Live scrape of SRC-11 (NTA) | **Geo-blocked from US runners (HTTP 403)** — resilience layered (headers/curl_cffi/fallbacks/Playwright/relay); graceful silence; milestone alerts from verified seeds still fire |
| Telegram delivery | Verified with **mocked** 200/429 responses only; no live token |
| GitHub Actions scheduled run | Workflow authored; cannot execute here (needs repo secrets) |
| Playwright dynamic portals | `active=false`, pending real-world verification |
| Muted exams (EXAM-02..06) | Configured and ready; unlock with `ALLOWED_ALERT_EXAM_IDS=["ALL"]` after 07 April 2027 |
| Future exam dates (GATE 2030/31, AFCAT/CGCAT/CDS 2031+) | **Never invented** — `dates=[]`, `confirmed=false` until official notification |
