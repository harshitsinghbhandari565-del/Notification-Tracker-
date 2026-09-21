# PROJECT_HANDOFF.md: Indian Defence Exam & Career Intelligence System
**Authoritative Project Specification & Implementation Handoff for Agent 2**

* **Project Specification Version:** 1.0.0-PROD
* **Document Version:** 1.0.0
* **Date of Architecture Baselining:** September 21, 2026
* **Architecture Status:** Final / Approved / Complete
* **Implementation Status:** Pending (Repository is currently empty; Agent 2 to execute)
* **Author:** Lead Architect (Agent 1)
* **Target Implementer:** Implementation Agent (Agent 2)

---

## 1. Project Purpose & Executive Overview

### 1.1 Project Identity & Core Problem
The **Indian Defence Exam & Career Intelligence System** is an autonomous, scheduled, zero-cost intelligence pipeline. It continuously monitors official Government of India defence, military, research, paramilitary, and intelligence recruitment portals, detects state differences (new advertisements, corrigenda, deadline shifts, admit cards, and results), cross-references findings against a specific candidate profile, and dispatches a clean, non-redundant daily briefing via mobile notifications.

Government recruitment in India suffers from extreme information asymmetry:
* Notices are scattered across dozens of disconnected `.gov.in` and `.nic.in` domains.
* Critical corrigenda, age relaxations, and deadline extensions are published as unindexed, dynamic PDFs without central syndication.
* Commercial job aggregators and coaching blogs inject massive noise, outdated information, and speculative dates.
* Aspiring candidates frequently miss narrow application windows (often 10–20 days) or fail to leverage entries that do not involve written tests (e.g., direct SSB entries via JEE Main or GATE).

### 1.2 System Objective & Definition of Success
The system functions as an automated personal early-warning radar. It runs daily between 04:00 and 06:00 IST and answers five questions:
1. **What is NEW?** (New gazettes, recruitment drives, entry schemes).
2. **What CHANGED?** (Corrigenda, date extensions, revised vacancies, postponements).
3. **What DEADLINE is approaching?** (Alerts triggered at $T-7$, $T-3$, and $T-1$ days).
4. **Does this matter to the candidate?** (Evaluated against the candidate profile).
5. **Do I need to act today?** (If false: `"No immediate action required"`).

**Success Criteria:**
* **Zero Missing Deadlines:** Candidate never misses an eligible defence entry.
* **Zero Noise:** The user is never notified of unchanged content or cosmetic website edits.
* **Zero Cost:** The entire system operates at **₹0 recurring monetary cost forever** using legitimate, non-expiring free tiers and open-source tooling.
* **Zero Hallucination:** Facts are extracted strictly from primary `.gov.in`/`.nic.in` sources; no speculative LLM text is treated as authoritative recruitment policy.

---

## 2. Target User Profile & Relevance Architecture

The engine filters all ingested data against a configurable profile model. It must never hard-code rules as static logic if they can be expressed in data models.

### 2.1 Current Candidate Baseline Parameters
* **Nationality:** Citizen of India.
* **Gender:** Male.
* **Demographic / Regional Domicile:** Kumaoni (Uttarakhand / Western Himalayan Region). Under official Indian Army rally standards and SSC CPO/GD regulations, this grants statutory physical height relaxations (Army soldier baseline relaxed to 163 cm; CAPF SI/Constable baseline relaxed to 165 cm; Officer medical boards relax baseline to 152–152.5 cm upon producing a valid tehsil domicile certificate).
* **Current Educational Stage:** Ongoing Class 12 (Board examination year).
* **Current Academic Stream:** Physics, Chemistry, Mathematics (PCM) + Computer Science.
* **Target Degree:** Bachelor of Technology (B.Tech) in Computer Science & Engineering (CSE).
* **Sports Participation:** Badminton and Volleyball participation certificates (Biographical asset in SSB PIQ; applicable for specific CAPF/Agniveer sports quota rallies).
* **Geographic / Salary Restrictions:** None (All-India service liability accepted).

### 2.2 Profile Classification Engine (Deterministic Rule Tiers)
The system must categorize every opportunity into one of four mutually exclusive statuses:

```
                            PROFILE RELEVANCE MATRIX
┌────────────────────────────────────────────────────────────────────────┐
│ [CURRENTLY_ELIGIBLE]                                                  │
│ Candidate meets all educational, age, and gender criteria right now.   │
│ Target: Class 12 appearing/passed with PCM; Age within bounds.         │
│ Core Entries: UPSC NDA & NA, Army 10+2 TES, Navy 10+2 B.Tech Entry.     │
├────────────────────────────────────────────────────────────────────────┤
│ [POTENTIALLY_ELIGIBLE_FUTURE]                                          │
│ Candidate will become eligible upon reaching an age threshold or       │
│ completing B.Tech CSE. Must be tracked for long-term planning.        │
│ Core Entries: DRDO Scientist 'B', Army TGC, Navy Exec (IT), AFCAT Tech.│
├────────────────────────────────────────────────────────────────────────┤
│ [NOT_ELIGIBLE]                                                         │
│ Candidate can never qualify (e.g., permanent medical disqualification, │
│ non-Indian citizenship, or specialized non-engineering degrees).       │
│ Action: Suppress from morning report; retain in audit database only.   │
├────────────────────────────────────────────────────────────────────────┤
│ [REQUIRES_VERIFICATION]                                                │
│ Gazette parameters are ambiguous, fragmented, or poorly formatted.     │
│ Action: Highlight in morning brief with explicit human audit flag.     │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Career Universe & Monitored Domain Scope

The system monitors six distinct pillars. It must strictly distinguish Armed Forces (MoD military) from CAPFs (MHA police) and civilian research establishments.

```
                                  MONITORED UNIVERSE
                                          │
    ┌───────────────────┬─────────────────┼───────────────────┬───────────────────┐
    ▼                   ▼                 ▼                   ▼                   ▼
ARMED FORCES       CIVILIAN DEFENCE   DRDO & R&D          CAPFs (MHA)        INTEL & SECURITY
• Indian Army      • MoD Secretariats • DRDO DRDS         • BSF, CRPF, CISF  • IB ACIO (Tech/Exe)
• Indian Navy      • DGQA / DGAQA     • DRDO CEPTAM       • ITBP, SSB        • NTRO Sci 'B' / TA
• Indian Air Force • Border Roads     • ADA / SAMEER      • Assam Rifles     • Cabinet Secretariat
• Coast Guard      • Defence Accounts • Defence PSUs      (Distinguish from   (DFO-Tech via
• Territorial Army • MES (Civilian)   (BEL, HAL, BDL)     military cadre)     Employment News)
```

### Exclusions & Non-Goals:
* **Apprenticeships / Internships / Fellowships:** Excluded from primary career notifications unless explicitly tagged as a gateway to permanent cadre commissioning.
* **Classified / Non-Public Recruitment:** The system monitors only officially gazetted, public recruitment notices. It does not attempt to scrape classified or back-channel intelligence.
* **Private Defence Aggregation:** Monitored only when formal, verified public advertisements appear for graduate engineers (e.g., Tata Advanced Systems, L&T Defence).

---

## 4. Master Source Monitoring Registry

The system tracks 28 primary source endpoints. Agent 2 must implement scrapers matching the specific technical strategy indicated for each endpoint.

| Source ID | Organization | Category | Official Target URL | Scraping Strategy | Technical Consideration |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **SRC-01** | UPSC | Central Body | `https://upsc.gov.in/examinations/active-exams` | Static HTML / DOM Hash | Extract active exam table; direct PDF streaming. |
| **SRC-02** | Indian Army (Officers) | Armed Forces | `https://joinindianarmy.nic.in/officers-notifications.htm` | Headless Playwright | Arithmetic captcha & Cloudflare protection. Session cookies required. |
| **SRC-03** | Indian Army (JCO/OR) | Armed Forces | `https://joinindianarmy.nic.in/default.aspx` | Headless Playwright | Parse regional rally tables; handle session gates. |
| **SRC-04** | Indian Navy | Armed Forces | `https://www.joinindiannavy.gov.in/en/page/current-events.html`| REST API / JSON | Drupal backend. Intercept internal JSON API payload. |
| **SRC-05** | Indian Air Force (AFCAT)| Armed Forces | `https://afcat.cdac.in/AFCAT/` | REST API / C-DAC | Monitor C-DAC news JSON endpoint and marquee nodes. |
| **SRC-06** | IAF (Agniveervayu) | Armed Forces | `https://agnipathvayu.cdac.in/av-recruitment/` | REST API / C-DAC | C-DAC news banner parsing. |
| **SRC-07** | Indian Coast Guard | Armed Forces | `https://joinindiancoastguard.cdac.in/cgcet/` | REST API / C-DAC | CGCAT officer & Navik GD notices. |
| **SRC-08** | DRDO RAC | Defence R&D | `https://rac.gov.in/index.php?lang=en&id=0` | Static HTML Table | Clean HTML table. Extract Advt ID, discipline, deadline. |
| **SRC-09** | DRDO CEPTAM | Defence R&D | `https://www.drdo.gov.in/drdo/careers/ceptam-notice-board` | Static HTML / DOM Hash | Monitor CEPTAM notice board tables for STA-B notices. |
| **SRC-10** | SSC | Central Body | `https://ssc.gov.in/candidate-portal/notices` | Playwright / Intercept | React SPA. Must intercept internal API calls (`/api/...`). |
| **SRC-11** | NTA (JEE Main) | Testing Agency | `https://jeemain.nta.nic.in` | Static HTML | Public notices table (Prerequisite for Army TES & Navy B.Tech).|
| **SRC-12** | Border Roads (BRO) | Civilian MoD | `https://www.bro.gov.in/contents/?lang=1&id=32` | Static HTML Table | Legacy ASP. Parse table rows and attachment links. |
| **SRC-13** | DGQA (MoD) | Civilian MoD | `https://www.dgqadefence.gov.in/vacancies/` | Static HTML | Standard NIC CMS. Monitor vacancy listings. |
| **SRC-14** | BSF | CAPF | `https://rectt.bsf.gov.in` | Static HTML / Cards | Parse active recruitment cards and direct application links. |
| **SRC-15** | CRPF | CAPF | `https://rect.crpf.gov.in` | Static HTML / Cards | Monitor technical signal staff & combatised notices. |
| **SRC-16** | CISF | CAPF | `https://cisfrectt.cisf.gov.in` | Static HTML | Parse notice board marquee and active recruitment table. |
| **SRC-17** | ITBP | CAPF | `https://recruitment.itbpolice.nic.in` | Dynamic Portal | Check vacancy panel; parse SI Telecomm notices. |
| **SRC-18** | SSB | CAPF | `https://ssbrectt.gov.in` | ASPX Table | ASPX table. Monitor active circulars. |
| **SRC-19** | Assam Rifles | Paramilitary | `https://assamrifles.gov.in/recruitment/` | Static HTML | Technical & Tradesmen rally PDF lists. |
| **SRC-20** | Bharat Electronics (BEL)| Defence PSU | `https://bel-india.in/careers/` | Static HTML Table | Unit-wise career table (Ghaziabad, Kotdwara, Bangalore). |
| **SRC-21** | Hindustan Aero (HAL) | Defence PSU | `https://hal-india.co.in/Career_Opportunities` | ASPX Table | Management Trainee & Design Trainee circulars. |
| **SRC-22** | Bharat Dynamics (BDL) | Defence PSU | `https://bdl-india.in/careers` | Static HTML Table | Systems design & technical engineer posts. |
| **SRC-23** | Mazagon Dock (MDL) | Defence PSU | `https://mazagondock.in/Career-Executive.aspx` | Static HTML Table | Executive technical trainees & naval software engineers. |
| **SRC-24** | NTRO | Technical Intel | `https://ntro.gov.in/recruitment` | Static HTML Table | Scientist 'B' & Technical Assistant via GATE. |
| **SRC-25** | MHA (Intelligence Bureau)| Intelligence | `https://www.mha.gov.in/en/notifications/vacancies` | Static HTML / PDF | ACIO-II (Tech via GATE) and ACIO-II (Executive). |
| **SRC-26** | CGDA / DAD (MoD) | Civilian MoD | `https://cgda.nic.in/adm/` | Static HTML | Accounts department circulars. |
| **SRC-27** | Territorial Army | Military (Part)| `https://jointerritorialarmy.gov.in/home/notification` | Custom CMS | Civilian officer commissions; Cyber TA units. |
| **SRC-28** | Employment News Gazette| Central Gazette | `https://employmentnews.gov.in` | PDF Processing | Weekly e-Paper (Saturday). OCR/regex for Cabinet Sec / DFO. |

---

## 5. Master Recruitment Tracking Registry

The system tracks recurring career pathways through the recruitment lifecycle:
$$\text{ANNOUNCED} \longrightarrow \text{APPLICATION\_OPEN} \longrightarrow \text{CORRECTION\_WINDOW} \longrightarrow \text{EXAM\_SCHEDULED} \longrightarrow \text{ADMIT\_CARD} \longrightarrow \text{RESULT\_DECLARED} \longrightarrow \text{COMPLETED}$$

| Exam ID | Entry Name | Organization | Min Education | Age Window | B.Tech CSE Relevance | Recurrence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **EXAM-01** | **UPSC NDA & NA** | UPSC / Tri-Services | 10+2 (PCM for Navy/IAF) | 16.5–19.5 | Foundational (Math/Physics) | Biannual (April / Sept) |
| **EXAM-02** | **Army 10+2 TES** | Indian Army | 10+2 PCM (60%) + JEE Main | 16.5–19.5 | B.Tech Engineering Cadetship | Biannual (Jan / July) |
| **EXAM-03** | **Navy 10+2 B.Tech**| Indian Navy | 10+2 PCM (70%) + JEE Main | 16.5–19.5 | B.Tech Engineering at INA | Biannual (Jan / July) |
| **EXAM-04** | **UPSC CDS** | UPSC / Tri-Services | Graduation (B.Tech for INA)| 19.0–24.0 | Direct Graduate Officer Route | Biannual (April / Sept) |
| **EXAM-05** | **IAF AFCAT** | Indian Air Force | Graduation / B.Tech | 20.0–26.0 | Aero. Engg Electronics / Flying | Biannual (Feb / Aug) |
| **EXAM-06** | **Army TGC** | Indian Army | B.E. / B.Tech (CS/IT/ECE) | 20.0–27.0 | Direct Technical Commission | Biannual (Jan / July) |
| **EXAM-07** | **Army SSC (Tech)** | Indian Army | B.E. / B.Tech (CS/IT/ECE) | 20.0–27.0 | Direct Technical Short Service | Biannual (April / Oct) |
| **EXAM-08** | **Navy SSC (IT)** | Indian Navy | B.Tech CSE / IT (Min 60%) | 19.5–25.0 | 100% Core B.Tech CSE Direct | Annual / Biannual |
| **EXAM-09** | **ICG Asst Comdt** | Indian Coast Guard | B.Tech + 10+2 Math/Phys | 20.0–25.0 | Technical & C4ISR Branches | Biannual |
| **EXAM-10** | **DRDO Scientist 'B'**| DRDO RAC | First Class B.Tech + GATE | 21.0–28.0 | 100% Core R&D / Cyber / AI | Annual (Post-GATE) |
| **EXAM-11** | **UPSC CAPF (AC)** | UPSC / MHA | Bachelor's Degree | 20.0–25.0 | Paramilitary Command | Annual (August) |
| **EXAM-12** | **SSC CPO (SI)** | SSC / MHA | Bachelor's Degree | 20.0–25.0 | Sub-Inspector in CAPFs | Annual |
| **EXAM-13** | **IB ACIO-II (Tech)**| Intelligence Bureau | B.Tech CS/IT/ECE + GATE | 18.0–27.0 | Technical Intelligence / Cyber | Annual / Need-based |
| **EXAM-14** | **NTRO Scientist 'B'**| NTRO | B.Tech CS/IT + GATE | 21.0–30.0 | High-Level Cyber / Signals | Annual / Need-based |
| **EXAM-15** | **BEL Deputy Engr** | Bharat Electronics | First Class B.Tech CSE | Up to 28.0 | Radar / Military Software SBU | Need-based |
| **EXAM-16** | **HAL Design Trainee**| Hindustan Aero | First Class B.Tech CSE/Aero| Up to 28.0 | Mission Avionics / Simulation | Annual |
| **EXAM-17** | **Agniveer (Army)** | Indian Army | 10th (GD) / 10+2 PCM (Tech)| 17.5–21.0 | Military Enlisted (4 Years) | Continuous Rallies |
| **EXAM-18** | **Agniveer (Navy SSR)**| Indian Navy | 10+2 with Math/Phys/CS | 17.5–21.0 | Maritime Technical Enlisted | Biannual |
| **EXAM-19** | **Agniveervayu** | Indian Air Force | 10+2 with Math/Phys/Eng | 17.5–21.0 | Technical Airman (4 Years) | Biannual |
| **EXAM-20** | **ICG Navik (GD)** | Indian Coast Guard | 10+2 with Math & Physics | 18.0–22.0 | Permanent Regular Enlisted | Biannual |

---

## 6. Zero-Cost Architectural Blueprint

The system runs on **Architecture C (Hybrid Cloud/Local Engine)**. It operates at **strictly ₹0 recurring monetary cost**, avoiding subscriptions, temporary trials, paid scraping proxies, and paid AI APIs.

```
                              RUNTIME TOPOLOGY
┌────────────────────────────────────────────────────────────────────────┐
│ CLUSTER A: CLOUD PRIMARY (GitHub Actions Serverless Runner)            │
│ • Runs daily at 23:30 UTC = 05:00 IST via cron schedule.               │
│ • Consumes ~2 minutes/day (~60 mins/month out of 2,000 free mins).     │
│ • Executes HTTPX async fetching and Playwright Chromium automation.   │
│ • Normalizes payloads and compares hashes against `state/` files.      │
│ • Dispatches formatted Markdown morning brief via Telegram Bot API.    │
│ • Commits updated state files back to private repository: `[skip ci]`. │
├────────────────────────────────────────────────────────────────────────┤
│ CLUSTER B: LOCAL AUDIT & RECOVERY (Personal PC / Laptop)               │
│ • Stores offline mirror database in SQLite (`data/defence_history.db`).│
│ • Provides on-demand CLI to inspect tables, test scrapers, or rerun.   │
│ • Pulls latest state from GitHub via standard `git pull`.              │
└────────────────────────────────────────────────────────────────────────┘
```

### Component Technology Mapping
* **Language & Runtime:** Python 3.11+
* **Primary Cloud Execution:** GitHub Actions (`ubuntu-latest`)
* **Local Execution / CLI:** Local PC / Laptop (Windows/Linux/macOS)
* **Cloud Scheduler:** GitHub Actions POSIX Cron (`30 23 * * *`)
* **Local Scheduler:** OS Native (crontab on Linux/macOS or Task Scheduler on Windows)
* **Cloud Persistence:** Git-tracked JSON flat files in private repository (`state/master_state.json`)
* **Local Mirror Database:** SQLite 3 with WAL mode (`data/defence_history.db`)
* **Fast Network Client:** `httpx` (Async, HTTP/2 support, custom headers)
* **Browser Automation:** `playwright` (Chromium headless, used strictly for dynamic/captcha portals)
* **HTML Parsing:** `beautifulsoup4` + `lxml`
* **PDF Stream Extraction:** `PyMuPDF` (`import fitz` — in-memory C-level byte stream extraction)
* **Data Validation & Typing:** `pydantic` (v2)
* **Primary Notification:** Telegram Bot API (HTTPS requests to `api.telegram.org`)
* **Secondary Notification Archive:** Local log append + optional Gmail SMTP (via free App Password)
* **Structured Logging:** `loguru` (Rotating daily logs, structured JSON output)

---

## 7. Change-Detection & Differential Engine Specification

To ensure the user is notified only of genuine updates, change detection operates through a deterministic 4-stage pipeline:

```
                            CHANGE DETECTION FLOW
┌────────────────────────────────────────────────────────────────────────┐
│ STAGE 1: TRANSPORT HEADER CHECK (Zero Network/Compute Overhead)        │
│ Send HTTP `HEAD` / conditional `GET` with `If-None-Match` &            │
│ `If-Modified-Since`. If `304 Not Modified` -> Terminate check.         │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ Resource Changed or Headers Missing
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│ STAGE 2: NORMALIZED PAYLOAD HASHING (Coarse-Grained Filter)            │
│ Strip dynamic tokens, CSRF inputs, timestamps, and whitespace.         │
│ Compute `SHA-256(cleaned_text)`. Compare against `content_hashes.json`.│
│ If hashes match identically -> Terminate check (No-Op).                │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ Content Hash Diverged
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│ STAGE 3: STRUCTURED ENTITY DIFFING (Fine-Grained Semantic Check)       │
│ Extract specific entity attributes and evaluate differential rules:    │
│ • incoming_ad_id not in DB            -> Status: NEW_OPPORTUNITY       │
│ • new_end_date > old_end_date         -> Status: DEADLINE_EXTENDED     │
│ • current_date >= end_date            -> Status: DEADLINE_CLOSED       │
│ • title contains "Corrigendum"        -> Status: CORRIGENDUM_DETECTED  │
│ • title contains "Postponed/Deferred" -> Status: EXAM_POSTPONED        │
│ • text contains "Download Admit Card" -> Status: ADMIT_CARD_RELEASED   │
│ • text contains "Written/Final Result"-> Status: RESULT_RELEASED       │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│ STAGE 4: DEADLINE COUNTDOWN AUDIT                                      │
│ Scan all active database campaigns: `delta = target_date - today`.     │
│ Emit alerts strictly at milestone crossings: Day 7, Day 3, and Day 1.  │
└────────────────────────────────────────────────────────────────────────┘
```

### Fingerprint Deduplication Logic
Before any alert enters the dispatch queue, compute its unique hash:
$$\text{Alert Fingerprint} = \text{SHA-256}(\text{notification\_id} + \text{event\_type} + \text{event\_timestamp})$$
The system checks `state/alert_ledger.json`. If the fingerprint exists and `dispatched == true`, the alert is suppressed.

---

## 8. Deterministic Processing & No-Paid-AI Architecture

The system must run indefinitely without requiring paid LLM API keys. 

### 8.1 Deterministic Extraction Rules (Core Engine)
1. **Date & Time Extraction:**
   * Pattern: `\b(?:\d{1,2}[-/.](?:0[1-9]|1[0-2]|[A-Za-z]{3})[-/.](?:20\d{2}))\b`
   * Normalized via Python `datetime.strptime` to ISO format `YYYY-MM-DD`.
2. **Age Thresholds:**
   * Pattern: `(?:born\s+not\s+(?:earlier|before)\s+than\s+)(\d{1,2}[-/.][A-Za-z0-9]+[-/.]\d{4})`
   * Evaluated mathematically against candidate's birth date using `dateutil.relativedelta`.
3. **Academic Prerequisites:**
   * Tokenizer searches for `10+2`, `Intermediate`, `PCM`, `B.Tech`, `B.E.`, `Computer Science`, `Information Technology`.
4. **Percentage Requirements:**
   * Pattern: `(\d{2}(?:\.\d{1,2})?)\s*%\s*(?:aggregate|marks|in PCM)`
5. **Vacancy Counts:**
   * Pattern: `(?:Total\s+(?:Vacancies|Posts)[:\s]+)(\d+)`

### 8.2 Optional AI Fallback Protocol (Strictly Isolated)
If a PDF contains complex, multi-column unstructured text where regex yields incomplete data, the pipeline can optionally call a free-tier API (e.g., Google Gemini Flash free tier or a local SLM via Ollama if running on a PC).
* **Isolation Rule:** AI is an optional post-processor. If the AI model fails, times out, or exhausts free rate limits, **the pipeline must not crash**. It logs an `AI_EXTRACTION_FAILED` warning, falls back to the deterministic title and URL, and tags the entry as `REQUIRES_VERIFICATION`.

---

## 9. Data Model & Storage Specifications

Data is persisted in the cloud via Git-tracked JSON flat files, mirrored locally into SQLite.

### 9.1 Git-Tracked State Files (Cloud Schema)

#### `state/master_state.json`
```json
{
  "last_run_timestamp": "2026-09-21T05:32:10+05:30",
  "active_campaigns": {
    "UPSC_NDA_2027_I": {
      "campaign_id": "UPSC_NDA_2027_I",
      "exam_id": "EXAM-01",
      "source_id": "SRC-01",
      "title": "National Defence Academy and Naval Academy Examination (I), 2027",
      "advt_number": "01/2027-NDA-I",
      "lifecycle_stage": "ANNOUNCED",
      "notification_date": "2026-12-20",
      "application_start": "2026-12-20T10:00:00+05:30",
      "application_end": "2027-01-09T18:00:00+05:30",
      "correction_end": "2027-01-16T18:00:00+05:30",
      "exam_date": "2027-04-18",
      "total_vacancies": 400,
      "branch_vacancies": {"Army": 208, "Navy": 42, "AirForce": 120, "NavalAcademy": 30},
      "min_academic_level": "CLASS_12_APPEARING_OR_PASSED",
      "mandatory_subjects": ["PHYSICS", "MATHEMATICS"],
      "min_pcm_percentage": null,
      "dob_range": {"start": "2008-07-02", "end": "2011-07-01"},
      "user_relevance": "CURRENTLY_ELIGIBLE",
      "official_pdf_url": "https://upsc.gov.in/sites/default/files/Notice-NDA-I-2027.pdf",
      "application_url": "https://upsconline.nic.in",
      "last_verified_at": "2026-09-21T05:30:00+05:30"
    }
  }
}
```

#### `state/content_hashes.json`
```json
{
  "SRC-01": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "SRC-08": "4b227777d4dd1fc61c6f884f48641d02b4d121d3fd328cb08b5531fcacdabf8a"
}
```

#### `state/alert_ledger.json`
```json
{
  "dispatched_fingerprints": {
    "a1b2c3d4e5f6...": {
      "campaign_id": "UPSC_NDA_2027_I",
      "event_type": "DEADLINE_3_DAYS",
      "dispatched_at": "2027-01-06T06:30:00+05:30"
    }
  }
}
```

### 9.2 Local SQLite Schema (`data/defence_history.db`)
When running locally, Agent 2 must map these JSON objects into relational tables:
* `organizations` (`org_id`, `name`, `category`, `base_url`)
* `source_pages` (`page_id`, `org_id`, `url`, `scraping_strategy`, `last_checked_at`, `status_code`)
* `examinations` (`exam_id`, `org_id`, `name`, `career_category`, `is_relevant_to_btech_cse`)
* `recruitment_campaigns` (`campaign_id`, `exam_id`, `source_id`, `title`, `stage`, `pdf_url`)
* `important_dates` (`date_id`, `campaign_id`, `date_type`, `event_timestamp`, `is_confirmed`)
* `vacancies` (`vacancy_id`, `campaign_id`, `total`, `branch_name`, `category_json`)
* `eligibility_rules` (`rule_id`, `campaign_id`, `dob_start`, `dob_end`, `min_pcm_pct`)
* `detected_changes` (`change_id`, `campaign_id`, `detected_at`, `change_type`, `diff_summary`)
* `alert_history` (`alert_id`, `fingerprint`, `priority`, `content`, `dispatched_at`)

---

## 10. Daily Morning Report & Notification Delivery

### 10.1 Channel Implementation: Telegram Bot API
* **Why Telegram?** 100% free forever, no per-message charges, zero business verification gates, native mobile push notifications, full Markdown styling, and supports up to 4,096 characters per message.
* **Dispatch Protocol:**
  * HTTP POST request to: `https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/sendMessage`
  * Payload: `{"chat_id": "<TELEGRAM_CHAT_ID>", "text": "<MARKDOWN_TEXT>", "parse_mode": "Markdown", "disable_web_page_preview": true}`
* **Message Splitting:** If the compiled digest exceeds 4,000 characters, the dispatcher splits the text at structural section boundaries (`--------------------------------`) and sends sequential messages.

### 10.2 Final Standard Daily Notification Template

```
================================================================================
🇮🇳 DEFENCE CAREER DAILY BRIEF
Date: 2026-09-21 | Scan Time: 05:30 IST
Monitored Portals: 28 Official Endpoints Checked
================================================================================

🔴 ACTION REQUIRED
• Indian Army — 10+2 Technical Entry Scheme (TES-57)
  - What Happened: Application window closes in 48 hours.
  - Deadline: 2026-09-23 12:00 IST (2 days remaining).
  - Eligibility Relevance: [CURRENTLY ELIGIBLE — CLASS 12 PCM].
  - Required Action: Submit online application on Join Indian Army portal.
  - Official Link: https://joinindianarmy.nic.in

--------------------------------------------------------------------------------
🆕 NEW OPPORTUNITIES & NOTIFICATIONS
• Staff Selection Commission — SSC CPO Examination 2026
  - Notification Date: 2026-09-10 | Advt No: E/37/2026-C-2
  - Vacancies: 1,871 Sub-Inspector Posts in CAPFs (BSF, CRPF, CISF, ITBP, SSB).
  - Eligibility: Bachelor's Degree in any stream; Age: 20–25 years.
  - Relevance: [POTENTIALLY ELIGIBLE IN FUTURE — POST GRADUATION].
  - Application Window: 10 September 2026 to 30 September 2026.
  - Domicile Relaxation: Kumaoni/Garhwali height relaxed to 165 cm (vs 170 cm).
  - Official PDF: https://ssc.gov.in/notice-cpo-2026.pdf

--------------------------------------------------------------------------------
🔄 IMPORTANT CHANGES & CORRIGENDA
• None detected in today's scan.

--------------------------------------------------------------------------------
📅 DEADLINE WATCH (Next 7 Days)
• 2026-09-23: Indian Army TES-57 Registration Closes (2 days remaining).
• 2026-09-25: BEL Ghaziabad Diploma Trainee Closes (4 days remaining).
• 2026-09-30: SSC CPO 2026 Online Registration Closes (9 days remaining).

--------------------------------------------------------------------------------
💻 B.TECH CSE & ADVANCED DEFENCE TECH RADAR
• DRDO RAC — Scientist 'B' (Computer Science Cadre)
  - Status: Document Scrutiny & Interview Call Schedule in progress.
  - Relevance: [FUTURE TARGET — REQUIRES B.TECH CSE + GATE CS SCORE].
  - Portal Link: https://rac.gov.in

--------------------------------------------------------------------------------
🎖️ OFFICER CADRE (NDA / CDS / AFCAT / TES / NAVY B.TECH)
• UPSC NDA & NA (I) 2027: Expected notice date 2026-12-20. (Calendar tracked).

--------------------------------------------------------------------------------
🪖 AGNIVEER & SERVICE-BASED PATHWAYS
• No new rally updates for Western Himalayan / Uttarakhand zone.

--------------------------------------------------------------------------------
🏛️ CIVILIAN DEFENCE & RESEARCH (MoD / BRO / DGQA)
• No new gazette notices detected today.

--------------------------------------------------------------------------------
🛡️ CAPF & ALLIED SECURITY (BSF / CRPF / CISF / ITBP / SSB)
• SSC CPO 2026 registration window ongoing.

--------------------------------------------------------------------------------
🕵️ INTELLIGENCE & TECHNICAL SECURITY (IB / NTRO / CAB SEC)
• NTRO Scientist 'B' 2027: Awaiting official GATE-based notification release.

================================================================================
No immediate personal action required today: [NO - ACTION REQUIRED FOR TES-57]
Official Primary Portals Verified:
• UPSC: https://upsc.gov.in
• Indian Army: https://joinindianarmy.nic.in
• Indian Navy: https://joinindiannavy.gov.in
• DRDO RAC: https://rac.gov.in
• SSC: https://ssc.gov.in
================================================================================
```

---

## 11. Empty Repository Structure (Target Tree for Agent 2)

Agent 2 starts with an empty Git repository and must lay out the project directory as follows:

```
defence-career-monitor/
├── .github/
│   └── workflows/
│       └── daily_monitor.yml        # GitHub Actions cron workflow (05:00 IST daily)
├── data/
│   └── .gitkeep                     # Local SQLite DB location (ignored in Git)
├── logs/
│   └── .gitkeep                     # Local execution logs (ignored in Git)
├── state/
│   ├── master_state.json            # Active campaigns and lifecycle stages
│   ├── content_hashes.json          # SHA-256 hashes of tracked source payloads
│   └── alert_ledger.json            # Deduplication ledger of dispatched alerts
├── src/
│   ├── __init__.py
│   ├── config.py                    # Environment settings & Pydantic config
│   ├── runner.py                    # Main pipeline orchestrator (CLI entrypoint)
│   ├── fetchers/
│   │   ├── __init__.py
│   │   ├── base.py                  # Abstract Base Fetcher interface
│   │   ├── http_fetcher.py          # Async HTTPX client for static/REST endpoints
│   │   └── browser_fetcher.py       # Playwright Chromium client for dynamic/captcha
│   ├── parsers/
│   │   ├── __init__.py
│   │   ├── html_parser.py           # BeautifulSoup DOM table & text extractor
│   │   ├── pdf_parser.py            # PyMuPDF in-memory gazette & advertisement extractor
│   │   └── regex_engine.py          # Deterministic date, age, and metric extractors
│   ├── core/
│   │   ├── __init__.py
│   │   ├── change_detector.py       # Diff engine (hash and field-level comparisons)
│   │   ├── relevance_filter.py      # Rule engine (Class 12 PCM/CS vs B.Tech CSE)
│   │   └── deadline_tracker.py      # Dynamic countdown & threshold milestone auditor
│   ├── dispatchers/
│   │   ├── __init__.py
│   │   ├── base.py                  # Abstract Dispatcher interface
│   │   ├── telegram_bot.py          # Telegram Bot API client with markdown formatting
│   │   └── report_builder.py        # Jinja2 template renderer for daily briefs
│   └── storage/
│       ├── __init__.py
│       ├── json_store.py            # Git-backed JSON state reader & writer
│       └── sqlite_mirror.py         # Local SQLite database sync manager
├── tests/
│   ├── __init__.py
│   ├── test_fetchers.py             # Unit tests for HTTPX and Playwright mocks
│   ├── test_parsers.py              # Regex and PyMuPDF text parsing tests
│   ├── test_diff_engine.py          # State-diffing and alert trigger tests
│   ├── test_relevance.py            # Profile eligibility rule-matching tests
│   └── test_dispatch.py             # Telegram formatting and payload tests
├── .env.example                     # Example environment variables template
├── .gitignore                       # Strict ignore rules for secrets, DBs, and logs
├── PROJECT_HANDOFF.md               # This authoritative master document
├── README.md                        # User documentation and setup guide
└── requirements.txt                 # Pinned zero-cost dependencies
```

---

## 12. Configuration & Environment Variables

### 12.1 Environment Variables
All secrets are loaded via environment variables using `pydantic-settings`. **No secrets may be hard-coded or committed to version control.**

```bash
# Telegram Dispatch Configuration (Required)
TELEGRAM_BOT_TOKEN="123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"
TELEGRAM_CHAT_ID="987654321"

# Execution Profile
APP_ENV="production"                # "production" (GitHub Actions) or "development" (Local)
LOG_LEVEL="INFO"                    # "DEBUG", "INFO", "WARNING", "ERROR"
HEADLESS_BROWSER="true"             # "true" for headless Chromium

# Candidate Profile Overrides (Defaults set to spec)
USER_DOB="2010-07-01"               # Candidate Date of Birth (YYYY-MM-DD)
USER_STATE_DOMICILE="UTTARAKHAND"
USER_REGIONAL_TRIBE="KUMAONI"
USER_CURRENT_EDU="CLASS_12_ONGOING"
USER_STREAM="PCM_CS"
USER_TARGET_DEGREE="B_TECH_CSE"

# Optional Cloud DB (Default uses Git flat files)
USE_SQLITE_MIRROR="true"
SQLITE_DB_PATH="data/defence_history.db"
```

### 12.2 `.gitignore` File Requirements
Agent 2 must ensure the `.gitignore` file includes:
```
.env
*.db
*.sqlite3
data/*.db
logs/*.log
__pycache__/
*.pyc
.pytest_cache/
.playwright/
node_modules/
```

---

## 13. Step-by-Step Installation & Setup Guide

### 13.1 Local Environment Setup (Python 3.11+)
```bash
# 1. Clone repository and navigate to root
git clone <REPO_URL>
cd defence-career-monitor

# 2. Create isolated virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# 3. Install pinned dependencies
pip install --upgrade pip
pip install -r requirements.txt

# 4. Install Playwright Chromium dependencies only
playwright install chromium --with-deps

# 5. Configure local environment file
cp .env.example .env
# Edit .env with your TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID
```

### 13.2 Testing the Pipeline Locally
```bash
# Run complete test suite
pytest tests/ -v

# Run single manual execution cycle (Dry-run mode: prints brief without sending Telegram message)
python src/runner.py --dry-run

# Run full cycle and dispatch Telegram briefing
python src/runner.py
```

### 13.3 Configuring Cloud Automation (GitHub Actions)
1. In the GitHub repository, navigate to **Settings $\rightarrow$ Secrets and variables $\rightarrow$ Actions**.
2. Add the following **Repository Secrets**:
   * `TELEGRAM_BOT_TOKEN`: The token provided by `@BotFather`.
   * `TELEGRAM_CHAT_ID`: Your personal numeric Telegram user/chat ID.
3. Ensure workflow permissions allow committing state changes:
   * Navigate to **Settings $\rightarrow$ Actions $\rightarrow$ General $\rightarrow$ Workflow permissions**.
   * Select **"Read and write permissions"** and check **"Allow GitHub Actions to create and approve pull requests"**.
4. The `.github/workflows/daily_monitor.yml` workflow will automatically trigger every day at 23:30 UTC (05:00 IST).

---

## 14. GitHub Actions Scheduled Workflow Specification

Agent 2 must create `.github/workflows/daily_monitor.yml` with the following configuration:

```yaml
name: Indian Defence Intelligence Daily Monitor

on:
  schedule:
    # 23:30 UTC = 05:00 IST (Daily morning execution)
    - cron: '30 23 * * *'
  workflow_dispatch: # Allows manual trigger from GitHub UI

permissions:
  contents: write

jobs:
  run-monitor:
    runs-on: ubuntu-latest
    timeout-minutes: 15

    steps:
      - name: Check out repository
        uses: actions/checkout@v4
        with:
          fetch-depth: 1

      - name: Set up Python 3.11
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
          cache: 'pip'

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
          playwright install chromium --with-deps

      - name: Execute Defence Monitor Pipeline
        env:
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
          APP_ENV: "production"
          HEADLESS_BROWSER: "true"
        run: |
          python src/runner.py

      - name: Commit and Push State Updates
        run: |
          git config --global user.name "Defence Monitor Bot"
          git config --global user.email "bot@defence-monitor.local"
          git add state/
          git diff --quiet && git diff --staged --quiet || (git commit -m "chore(state): update monitoring ledger [skip ci]" && git push)
```

---

## 15. Testing & Verification Strategy

Agent 2 must write automated unit and integration tests using `pytest`:

1. **Parser Tests (`tests/test_parsers.py`):**
   * Feed raw HTML samples from UPSC and DRDO RAC into `HTMLParser`; assert extracted titles, dates, and PDF links match expected fixtures.
   * Feed mock PDF byte streams containing gazette tables into `PDFParser`; verify tabular column alignment and date parsing.
2. **Regex Engine Tests (`tests/test_parsers.py`):**
   * Assert DOB range extractor correctly extracts `"born not earlier than 02-07-2008 and not later than 01-07-2011"`.
   * Assert PCM percentage extractor correctly flags `60%` floor for TES and `70%` floor for Navy B.Tech.
3. **Change Detector Tests (`tests/test_diff_engine.py`):**
   * Pass identical payload hash; assert status is `NO_CHANGE` and no alerts are emitted.
   * Modify application closing date forward; assert status is `DEADLINE_EXTENDED`.
   * Pass text matching `"corrigendum"`; assert status is `CORRIGENDUM_DETECTED` with P0 priority.
4. **Relevance Filter Tests (`tests/test_relevance.py`):**
   * Input NDA/TES campaign with candidate profile; assert status is `CURRENTLY_ELIGIBLE`.
   * Input DRDO Scientist 'B' campaign; assert status is `POTENTIALLY_ELIGIBLE_FUTURE`.
   * Assert Kumaoni domicile correctly triggers height relaxation parameters (163 cm for Army, 165 cm for CAPF).
5. **Deduplication Tests (`tests/test_dispatch.py`):**
   * Inject alert with existing fingerprint in `state/alert_ledger.json`; assert dispatcher drops the duplicate.

---

## 16. Edge Cases, Failure Handling & Safe Degradation

Agent 2 must implement defensive exception handling across the pipeline:

| Failure Scenario | Immediate Operational Behavior | Fallback / Recovery Protocol |
| :--- | :--- | :--- |
| **Government Portal Offline (500 / 502 / 504)** | Log error; preserve existing state in `state/master_state.json`. | Mark endpoint as `SOURCE_UNAVAILABLE`. Append diagnostic warning note to daily brief. |
| **Portal Protected by Arithmetic Captcha (Army)** | Playwright isolates session; attempts DOM OCR text solve. | If unsolved, fail gracefully without crashing pipeline; log warning; fall back to public RSS/news notices. |
| **Website Structure Changed (DOM Selector Miss)** | Extraction returns empty array; hash diff triggers alert. | Log `DOM_PARSE_FAILURE`; preserve last valid state; flag entry as `REQUIRES_VERIFICATION`. |
| **Corrupted / Invalid PDF Download** | PyMuPDF raises `fitz.FileDataError`. | Log `CORRUPTED_PDF_ERROR`; fall back to anchor text snippet on the parent web page. |
| **GitHub Actions Infrastructure Delay / Failure** | Cron delayed due to Microsoft Azure cloud runner load. | Scheduled at 05:00 IST to ensure delivery before 06:30 IST. Local catch-up script runs on laptop as backup. |
| **Telegram API Rate Limit / Network Outage** | Telegram returns HTTP 429 or network timeout. | Tenacity retries up to 3 times with exponential backoff (2s, 8s, 30s). Write brief to `logs/fallback_brief.md`. |
| **Merge Conflict on State Commit** | GitHub Actions runner fails to push commit. | Fetch and rebase: `git pull --rebase origin main && git push`. |

---

## 17. Ethical, Legal & Operational Boundaries

* **Public Information Only:** The system monitors only publicly accessible, officially released government recruitment advertisements, gazette notifications, and examination notices.
* **No Authentication or Paywall Bypass:** Scrapers must not attempt to log into private user accounts, bypass authentication firewalls, or circumvent security systems.
* **Polite, Low-Frequency Polling:**
  * Maximum 3 concurrent requests across the entire execution run.
  * Enforce random delays of 2.0 to 4.5 seconds between consecutive requests to the same domain.
  * Full compliance with standard `User-Agent` identification headers.
* **No Automated Form Submission:** The system is an information intelligence tool only. It must **never** attempt to automatically fill or submit job applications on behalf of the user.

---

## 18. Explicit System Non-Goals

Agent 2 must not implement any of the following out-of-scope features:
1. **No Paid Cloud Infrastructure:** Do not integrate AWS RDS, paid VPS instances, paid scraping proxies, or paid notification gateways.
2. **No Paid LLM API Dependencies:** Do not add mandatory dependencies on paid OpenAI, Anthropic, or external proprietary AI endpoints.
3. **No Heavy Web Frameworks:** Do not build a React, Angular, or Django web application. Persistence is managed via Git flat files and local SQLite; notifications are delivered via Telegram.
4. **No Speculative Career Advice:** The engine reports verified facts from official gazettes. It does not rank careers, predict exam cutoffs without data, or offer subjective guidance.

---

## 19. Phased Implementation Roadmap for Agent 2

Agent 2 must execute implementation in the following strict chronological order:

```
                          AGENT 2 IMPLEMENTATION PHASES
┌────────────────────────────────────────────────────────────────────────┐
│ PHASE 1: REPOSITORY INITIALIZATION & CORE DEPENDENCIES                 │
│ • Establish directory structure, `.gitignore`, `.env.example`.         │
│ • Pin dependencies in `requirements.txt`.                              │
│ • Write `src/config.py` using Pydantic Settings.                       │
├────────────────────────────────────────────────────────────────────────┤
│ PHASE 2: MINIMUM VIABLE SYSTEM (MVP — 5 FOUNDATIONAL SOURCES)          │
│ • Implement `HTTPFetcher` and `HTMLParser` for 5 core sources:         │
│   UPSC (NDA/CDS), Army TES, Navy B.Tech, NTA JEE Main, DRDO RAC.       │
│ • Implement `PyMuPDF` in-memory gazette parser and regex extractors.   │
│ • Implement `JSONStore` to read/write `state/` files.                  │
│ • Implement `ChangeDetector` for hash diffing and deadline tracking.   │
│ • Implement `TelegramBot` dispatcher and render daily morning report.  │
│ • Verify end-to-end dry-run locally.                                   │
├────────────────────────────────────────────────────────────────────────┤
│ PHASE 3: PLAYWRIGHT INTEGRATION & DYNAMIC SOURCES                      │
│ • Implement `BrowserFetcher` using Playwright headless Chromium.       │
│ • Configure dynamic scraping for `ssc.gov.in` and Army Officer portal. │
│ • Implement captcha session isolation.                                 │
├────────────────────────────────────────────────────────────────────────┤
│ PHASE 4: FULL MONITORING REGISTRY EXPANSION                            │
│ • Expand coverage across all 28 sources detailed in Section 4.         │
│ • Implement weekly Saturday parser for e-Employment News gazette.      │
├────────────────────────────────────────────────────────────────────────┤
│ PHASE 5: GITHUB ACTIONS CLOUD AUTOMATION                               │
│ • Create `.github/workflows/daily_monitor.yml`.                       │
│ • Validate automated runs, secret injection, and Git commits.          │
├────────────────────────────────────────────────────────────────────────┤
│ PHASE 6: LOCAL SQLITE MIRROR & AUDIT CLI                               │
│ • Implement `SQLiteMirror` to populate local relational database.      │
│ • Add CLI flags: `--dry-run`, `--force-alert`, `--source <id>`.        │
├────────────────────────────────────────────────────────────────────────┤
│ PHASE 7: AUTOMATED TEST SUITE & DOCUMENTATION                          │
│ • Complete unit test coverage across parsers, regex, diff, and rules.  │
│ • Provide completed `README.md` with operational instructions.         │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 20. Definition of Done (DoD)

The implementation by Agent 2 is complete only when all the following conditions are verified:
1. **Clean Installation:** `pip install -r requirements.txt` and `playwright install chromium --with-deps` execute without errors on Python 3.11+.
2. **Automated Tests Pass:** Running `pytest tests/` passes 100% of unit and integration tests.
3. **Core MVP Scrapes Accurately:** Running `python src/runner.py --dry-run` successfully scrapes the 5 core portals (UPSC, Army TES, Navy B.Tech, JEE Main, DRDO RAC), extracts valid dates, and generates a formatted Markdown report.
4. **Change Detection Works:** Rerunning the script immediately produces a `NO_CHANGE` status and zero duplicate alerts.
5. **Telegram Integration Verified:** Running `python src/runner.py --force-alert` successfully delivers a test brief to the configured Telegram chat.
6. **Cloud Automation Active:** The `.github/workflows/daily_monitor.yml` workflow runs on schedule, detects changes, dispatches the Telegram brief, and commits updated state files to the repository.
7. **Secrets Protected:** No credentials or environment files exist in Git history.
8. **Documentation Complete:** `README.md` clearly explains local setup, environment configuration, and maintenance.

---

## 21. Architectural Decision Register (ADR)

| Decision ID | Decision Subject | Final Choice | Technical Justification | Alternatives Evaluated & Rejected |
| :--- | :--- | :--- | :--- | :--- |
| **ADR-01** | Primary Language | **Python 3.11+** | Industry standard for scrapers, rich async ecosystem, native C-level PDF parsing. | Node.js (poor PDF tooling), Golang (slow DOM parsing). |
| **ADR-02** | Primary Cloud Runtime| **GitHub Actions** | Free 2,000 Linux build mins/month, pre-installed Chromium, zero infrastructure maintenance. | Paid VPS (violates ₹0 constraint), AWS Lambda (size limits). |
| **ADR-03** | Primary Cloud Storage | **Git Flat-File JSON** | Zero monetary cost, version-controlled audit trail, zero risk of inactivity pausing. | Supabase / Neon (auto-pauses free DB after 7 days inactivity).|
| **ADR-04** | Primary Scheduler | **GitHub Actions Cron**| Cloud-native, runs independently of whether candidate's laptop is awake. | Local cron only (fails if computer is off at 05:00 IST). |
| **ADR-05** | Notification Channel | **Telegram Bot API** | 100% free forever, no per-message fees, instant push alerts, native Markdown support. | WhatsApp Cloud API (per-message fees), SendGrid (email delay). |
| **ADR-06** | PDF Extraction Tool | **PyMuPDF (`fitz`)** | 10x faster than pure-Python libraries, in-memory stream support, reliable table alignment. | pdfplumber (too slow), PyPDF2 (poor layout extraction). |
| **ADR-07** | Browser Automation | **Playwright** | Modern async API, auto-waiting selectors, isolated browser contexts. | Selenium (legacy overhead), Puppeteer (Node.js bound). |
| **ADR-08** | AI / LLM Strategy | **Deterministic Core**| Zero ongoing cost, zero hallucination, 100% grounded in primary text. | Mandatory OpenAI API (violates ₹0 rule, hallucination risk). |
| **ADR-09** | Anti-Spam Logic | **SHA-256 Fingerprint**| Dispatches alerts strictly on state change or at 7/3/1-day deadline milestones. | Unfiltered daily alerts (creates notification fatigue). |

---

## 22. Assumptions & Known Unknowns Register

### Assumptions
* **ASM-01:** Candidate maintains a personal computer capable of running Python 3.11 and an active internet connection for local development and backups.
* **ASM-02:** Candidate has a free personal GitHub account and a personal smartphone with Telegram installed.
* **ASM-03:** GitHub Actions free tier policies (2,000 Linux minutes per month for private repositories) remain active and stable.

### Known Unknowns & Technical Validation Items
* **UNK-01 (Join Indian Army Captcha):** Portal intermittently enforces an arithmetic captcha on `joinindianarmy.nic.in`. Agent 2 must write a Playwright fallback that parses DOM notification tables that remain accessible outside session-gated paths.
* **UNK-02 (SSC API Schema):** `ssc.gov.in` frequently updates its internal backend JSON routes. Agent 2 must verify network payload structure from browser DevTools when writing `src/fetchers/browser_fetcher.py`.
* **UNK-03 (Employment News e-Paper Link):** Weekly e-paper URLs change based on publication issue numbers. Agent 2 must scrape the root arrival page (`employmentnews.gov.in/NewArrivals.aspx`) to extract the latest PDF anchor dynamically.

---

## 23. Traceability Matrix

| Requirement from Specification | Architecture Component | Implementation Location | Test Verification File | Expected Verification Outcome |
| :--- | :--- | :--- | :--- | :--- |
| **Strict ₹0 Budget Constraint** | Zero-Cost Infrastructure | `requirements.txt`, `.github/` | CI workflow run | Zero billed services; 100% free-tier operation. |
| **28 Monitored Sources** | Source Scrapers | `src/fetchers/` | `tests/test_fetchers.py` | Accurate HTML, JSON, and PDF extraction. |
| **Deterministic Rule Extraction** | Regex & Parsing Engine | `src/parsers/regex_engine.py` | `tests/test_parsers.py` | Valid extraction of dates, ages, and vacancies. |
| **In-Memory PDF Parsing** | PyMuPDF Integration | `src/parsers/pdf_parser.py` | `tests/test_parsers.py` | Zero ephemeral PDF files written to disk. |
| **Stateful Change Detection** | Diffing & Hash Engine | `src/core/change_detector.py` | `tests/test_diff_engine.py` | Accurate emission of `NEW`, `EXTENDED`, `CORRIGENDUM`. |
| **Candidate Profile Filtering** | Relevance Filter | `src/core/relevance_filter.py` | `tests/test_relevance.py` | Correct mapping to `CURRENT` vs `FUTURE` eligibility. |
| **Deduplicated Telegram Alerts**| Dispatcher & Ledger | `src/dispatchers/telegram_bot.py`| `tests/test_dispatch.py` | Zero duplicate messages; proper Markdown styling. |
| **Scheduled Morning Execution** | GitHub Actions Cron | `.github/workflows/daily_monitor.yml`| GitHub Actions run log | Execution runs at 05:00 IST; state committed to Git. |

---

## 24. AGENT 2 — START HERE

Agent 2, you are starting with an **empty repository**. Follow this step-by-step sequence to begin implementation:

```
                               AGENT 2 EXECUTION SEQUENCE
┌────────────────────────────────────────────────────────────────────────┐
│ STEP 1: READ THIS SPECIFICATION                                        │
│ Confirm all requirements, data structures, and architectural decisions.│
│ Do not reopen settled architectural debates.                           │
├────────────────────────────────────────────────────────────────────────┤
│ STEP 2: SCAFFOLD DIRECTORY STRUCTURE                                   │
│ Create all directories and placeholder files as defined in Section 11: │
│ `.github/workflows/`, `src/`, `src/fetchers/`, `src/parsers/`,         │
│ `src/core/`, `src/dispatchers/`, `src/storage/`, `state/`, `tests/`.   │
├────────────────────────────────────────────────────────────────────────┤
│ STEP 3: INITIALIZE BASELINE FILES                                      │
│ • Write `requirements.txt` with pinned versions: `httpx`, `playwright`,│
│   `beautifulsoup4`, `lxml`, `PyMuPDF`, `pydantic`, `pydantic-settings`,│
│   `loguru`, `jinja2`, `python-dateutil`, `pytest`, `pytest-asyncio`.   │
│ • Write `.gitignore` and `.env.example`.                               │
│ • Write `state/master_state.json`, `state/content_hashes.json`, and    │
│   `state/alert_ledger.json` with initial empty JSON objects (`{}`).     │
├────────────────────────────────────────────────────────────────────────┤
│ STEP 4: IMPLEMENT MVP PIPELINE (PHASE 2 ROADMAP)                       │
│ • Implement `src/config.py` for settings management.                   │
│ • Implement `src/fetchers/http_fetcher.py` and `src/parsers/`.        │
│ • Implement core logic for the 5 foundational sources:                 │
│   UPSC (NDA/CDS), Army TES, Navy B.Tech, NTA JEE Main, DRDO RAC.       │
│ • Implement `src/core/change_detector.py` and `relevance_filter.py`.   │
│ • Implement `src/dispatchers/telegram_bot.py`.                         │
│ • Implement `src/runner.py` with CLI flags (`--dry-run`).              │
├────────────────────────────────────────────────────────────────────────┤
│ STEP 5: TEST LOCALLY                                                   │
│ Run: `pytest tests/` and `python src/runner.py --dry-run`.             │
│ Verify that clean, formatted Markdown output is printed to stdout.     │
├────────────────────────────────────────────────────────────────────────┤
│ STEP 6: DEPLOY GITHUB ACTIONS WORKFLOW                                 │
│ Write `.github/workflows/daily_monitor.yml`.                           │
│ Commit all files to the repository and push to GitHub.                 │
└────────────────────────────────────────────────────────────────────────┘
```

**Instruction:** Do not rewrite or modify the core architecture. Implement the components systematically, verify each phase with automated tests, and keep the system grounded strictly in primary official sources.
