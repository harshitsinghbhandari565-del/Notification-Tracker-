# Implementation Notes & Decision Sync

> `PROJECT_HANDOFF.md` remains the authoritative specification. This file
> records where the implementation made a **documented, intentional** decision
> that differs from (or extends) the handoff, per "keep documentation
> synchronized" (handoff §28 / task §28). Each entry: what changed, why, and
> impact.

## 1. Source registry — active vs. registered (handoff §4 implementation)

- **What:** The 28-source registry is fully present (`config/sources.toml`)
  with the exact URLs from the handoff. Only **3** are `active=true` for live
  polling by default (UPSC `SRC-01`, DRDO RAC `SRC-08`, NTA JEE Main `SRC-11`).
  The other 25 are `active=false` and marked `health=UNKNOWN`, with strategy
  and notes recorded.
- **Why:** Several registrations require Playwright browser automation
  (`SRC-02`, `SRC-03`, `SRC-10`, `SRC-17`) or unverifiable JSON API routes
  (`SRC-04/05/06/07`). The handoff itself lists these as UNK/verification
  items. Enabling them blind would produce guaranteed run failures and
  aggressive polling of unverified endpoints.
- **Impact:** The deterministic MVP runs with a small, curated official set;
  the registry is data-driven so new sources can be flipped to `active=true`
  after local verification. **No URLs were invented;** every entry copies the
  handoff table verbatim.

## 2. Synchronous requests-based fetcher (not async httpx)

- **What:** The HTTP fetcher is polite, sequential, with per-domain backoff.
  It uses `requests` for its mature conditional-GET and retry ergonomics;
  `httpx` is pinned and used for the Telegram transport.
- **Why:** The handoff calls for ≤3 concurrent requests and 2–4.5s per-domain
  delays — a strictly sequential loop is simpler, debug-able, and *less*
  aggressive than async fan-out. `httpx` async added concurrency risk without
  benefit at 3-active-source scale.
- **Impact:** None on the monitored-outcome; slightly simpler failure model.

## 3. `state/` JSON schema keys

- **What:** `alert_ledger.json` uses `dispatched_fingerprints` (handoff
  §9.1 example); the reader tolerates a legacy `fingerprints` key.
  `master_state.json` uses `active_campaigns` as specified.
- **Why:** Aligning exactly with the §9.1 sample (single source of truth).
- **Impact:** State files are readable against the handoff schema.

## 4. Seed campaigns: dates are calendar templates, gated by `confirmed`

- **What:** `config/campaigns.toml` registers 20 pathways with **no dates**
  except one `STATIC-08` demo. All seeds have `confirmed=false`; the
  automation clamps deadline tracking to `confirmed=true` campaigns.
- **Why:** The handoff sample dates are illustrative future references, but an
  automation that books 05:00 IST alerts from hand-entered dates would
  fabricate deadlines. Real dates come from source extraction only.
- **Impact:** Daily reports label seeds `[EXPECTED CALENDAR — UNCONFIRMED]`;
  they cannot produce list warnings until an official source confirms dates.

## 5. Browser automation is isolated behind graceful degradation

- **What:** `BrowserFetcher` lazy-imports Playwright and returns a clean
  `FetchResult(ok=False, error="playwright unavailable")` when the runtime is
  missing. In the build sandbox Chromium could not be downloaded (Playwright
  CDN egress blocked); the pipeline kept running and reported
  `SOURCE UNAVAILABLE` for playwright sources.
- **Why:** The core must never crash because an optional browser is missing
  (handoff §16, task §10 'do not allow one broken source to terminate').
- **Impact:** `active=false` Playwright sources are pending verification and
  not polled. Enabling them requires `playwright install chromium --with-deps`
  and per-portal selector verification (handoff UNK-01/02).

## 6. Optional AI layer

- **What:** Config exposes `AI_ENABLED` / `AI_PROVIDER` (default `false` /
  `none`) with **no** implementation wired yet.
- **Why:** Handoff §8.2 makes AI strictly optional and post-deterministic;
  task §29 says do not implement AI before the deterministic core functions.
- **Impact:** Core is 100% deterministic; adding AI later cannot break it.

## 7. Retry schedule & message splitting

- **What:** Telegram retry backoff is `(2, 8, 30)` seconds per handoff §16;
  the schedule is injectable for tests. Report >4,000 chars is split at
  `--------------------------------` section boundaries (handoff §10.1).
- **Why/impact:** unchanged behavior; made testable.

---

## Known limitations (honest status)

| Area | Status |
| :--- | :--- |
| Live scrape of 3 active portals | **Not verified in sandbox** — egress allowlist blocks general HTTPS; the code path exercised with mocked transport; GitHub Actions will have full egress |
| Telegram delivery | Verified with **mocked** 200/429 responses only; no live token |
| GitHub Actions scheduled run | Workflow authored; cannot execute here (needs repo secrets) |
| Playwright dynamic portals | `active=false`, pending real-world verification |
| Real PDF from live portal | Parser unit-tested on generated PDF bytes; live PDFs untested |
