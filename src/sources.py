# =============================================================================
# Data-driven source registry + static-tracked recruitment registry
# (PROJECT_HANDOFF.md §4 Master Monitoring Registry, §5 Tracking Registry).
# Uses Python 3.11 stdlib tomllib → no extra dependency.
# =============================================================================
from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

_config_dir = (Path(__file__).resolve().parent.parent / "config").resolve()
SOURCES_TOML = _config_dir / "sources.toml"
CAMPAIGNS_TOML = _config_dir / "campaigns.toml"


class Source(BaseModel):
    id: str
    organization: str
    category: str
    name: str
    url: str
    strategy: str
    parser: str
    browser_required: bool = False
    pdf_capable: bool = False
    priority: str = "P2"
    check_frequency: str = "daily"
    active: bool = False
    health: str = "UNKNOWN"
    notes: str = ""

    @property
    def requires_verification(self) -> bool:
        return not self.active and "verify" in self.notes.lower()


_sources_cache: dict[Path, list[Source]] = {}


def load_sources(path: Optional[Path] = None) -> list[Source]:
    p = (path or SOURCES_TOML).resolve()
    if p in _sources_cache:
        return _sources_cache[p]
    with open(p, "rb") as fh:
        data = tomllib.load(fh)
    sources = [Source(**s) for s in data.get("sources", [])]
    # deterministic order
    sources.sort(key=lambda s: s.id)
    _sources_cache[p] = sources
    return sources


def load_active_sources(path: Optional[Path] = None) -> list[Source]:
    return [s for s in load_sources(path) if s.active]


# Exam pathway → canonical monitoring source (handoff §4 ↔ §5 cross-map).
EXAM_TO_SOURCE: dict[str, str] = {
    "EXAM-01": "SRC-01",  # UPSC NDA & NA → UPSC active exams
    "EXAM-02": "SRC-02",  # Army 10+2 TES → Join Indian Army officers
    "EXAM-03": "SRC-04",  # Navy 10+2 B.Tech → Join Indian Navy
    "EXAM-04": "SRC-01",  # UPSC CDS → UPSC active exams
    "EXAM-05": "SRC-05",  # IAF AFCAT → afcat.cdac.in
    "EXAM-06": "SRC-02",  # Army TGC → Join Indian Army officers
    "EXAM-07": "SRC-02",  # Army SSC(Tech) → Join Indian Army officers
    "EXAM-08": "SRC-04",  # Navy SSC(IT) → Join Indian Navy
    "EXAM-09": "SRC-07",  # ICG Asst Comdt → joinindiancoastguard
    "EXAM-10": "SRC-08",  # DRDO Scientist 'B' → RAC
    "EXAM-11": "SRC-01",  # UPSC CAPF(AC) → UPSC active exams
    "EXAM-12": "SRC-10",  # SSC CPO(SI) → ssc.gov.in
    "EXAM-13": "SRC-25",  # IB ACIO-II(Tech) → mha.gov.in
    "EXAM-14": "SRC-24",  # NTRO Scientist 'B' → ntro.gov.in
    "EXAM-15": "SRC-20",  # BEL Deputy Engr → bel-india.in
    "EXAM-16": "SRC-21",  # HAL Design Trainee → hal-india.co.in
    "EXAM-17": "SRC-03",  # Agniveer (Army) → Join Indian Army rallies
    "EXAM-18": "SRC-04",  # Agniveer Navy SSR → Join Indian Navy
    "EXAM-19": "SRC-06",  # Agniveervayu → agnipathvayu.cdac.in
    "EXAM-20": "SRC-07",  # ICG Navik(GD) → joinindiancoastguard
}


def load_campaigns(path: Optional[Path] = None) -> list[dict]:
    p = path or CAMPAIGNS_TOML
    with open(p, "rb") as fh:
        data = tomllib.load(fh)
    camps = data.get("campaigns", {})
    if isinstance(camps, dict):
        out = []
        for key, val in camps.items():
            rec = dict(val)
            rec.setdefault("campaign_id", key)
            rec.setdefault("source_id",
                           EXAM_TO_SOURCE.get(rec.get("exam_id"), "UNKNOWN"))
            out.append(rec)
        return out
    return list(camps)


# ---------------------------------------------------------------------------
# Seed-recruitment → official-source watch mapping
# ---------------------------------------------------------------------------
# Each entry attaches an official portal URL that the monitor polls for the
# recruitment lifecycle. These portals are the canonical public anchors.
_TRACK_MAP: dict[str, str] = {
    "EXAM-01": "https://www.upsc.gov.in/examinations/active-exams",
    "EXAM-02": "https://joinindianarmy.nic.in/officers-notifications.htm",
    "EXAM-03": "https://www.joinindiannavy.gov.in/en/page/current-events.html",
    "EXAM-04": "https://www.upsc.gov.in/examinations/active-exams",
    "EXAM-05": "https://afcat.cdac.in/AFCAT/",
    "EXAM-06": "https://joinindianarmy.nic.in/officers-notifications.htm",
    "EXAM-07": "https://joinindianarmy.nic.in/officers-notifications.htm",
    "EXAM-08": "https://www.joinindiannavy.gov.in/en/page/current-events.html",
    "EXAM-09": "https://joinindiancoastguard.cdac.in/cgcet/",
    "EXAM-10": "https://rac.gov.in/index.php?lang=en&id=0",
    "EXAM-11": "https://www.upsc.gov.in/examinations/active-exams",
    "EXAM-12": "https://ssc.gov.in/candidate-portal/notices",
    "EXAM-13": "https://www.mha.gov.in/en/notifications/vacancies",
    "EXAM-14": "https://ntro.gov.in/recruitment",
    "EXAM-15": "https://bel-india.in/careers/",
    "EXAM-16": "https://hal-india.co.in/Career_Opportunities",
    "EXAM-17": "https://joinindianarmy.nic.in/default.aspx",
    "EXAM-18": "https://www.joinindiannavy.gov.in/en/page/current-events.html",
    "EXAM-19": "https://agnipathvayu.cdac.in/av-recruitment/",
    "EXAM-20": "https://joinindiancoastguard.cdac.in/cgcet/",
}

# Landmarks (official recruitment entry side of each portal) used to anchor
# link scraping. Stored here so link discovery is transparent & auditable.
_PORTAL_LANDMARKS: dict[str, list[str]] = {
    "https://www.upsc.gov.in/examinations/active-exams": ["upsc.gov.in"],
    "https://joinindianarmy.nic.in/officers-notifications.htm": ["joinindianarmy.nic.in"],
    "https://www.joinindiannavy.gov.in/en/page/current-events.html": ["joinindiannavy.gov.in"],
    "https://rac.gov.in/index.php?lang=en&id=0": ["rac.gov.in"],
    "https://jeemain.nta.nic.in": ["jeemain.nta.nic.in", "nta.nic.in"],
    "https://ssc.gov.in/candidate-portal/notices": ["ssc.gov.in"],
    "https://afcat.cdac.in/AFCAT/": ["afcat.cdac.in"],
    "https://agnipathvayu.cdac.in/av-recruitment/": ["agnipathvayu.cdac.in"],
    "https://joinindiancoastguard.cdac.in/cgcet/": ["joinindiancoastguard.cdac.in"],
    "https://ntro.gov.in/recruitment": ["ntro.gov.in"],
    "https://www.mha.gov.in/en/notifications/vacancies": ["mha.gov.in"],
    "https://bel-india.in/careers/": ["bel-india.in"],
    "https://hal-india.co.in/Career_Opportunities": ["hal-india.co.in"],
    "https://ssbrectt.gov.in": ["ssbrectt.gov.in"],
    "https://rectt.bsf.gov.in": ["rectt.bsf.gov.in"],
    "https://rect.crpf.gov.in": ["rect.crpf.gov.in"],
    "https://cisfrectt.cisf.gov.in": ["cisfrectt.cisf.gov.in"],
    "https://recruitment.itbpolice.nic.in": ["recruitment.itbpolice.nic.in"],
    "https://assamrifles.gov.in/recruitment/": ["assamrifles.gov.in"],
    "https://www.bro.gov.in/contents/?lang=1&id=32": ["bro.gov.in"],
    "https://www.dgqadefence.gov.in/vacancies/": ["dgqadefence.gov.in"],
    "https://bdl-india.in/careers": ["bdl-india.in"],
    "https://mazagondock.in/Career-Executive.aspx": ["mazagondock.in"],
    "https://jointerritorialarmy.gov.in/home/notification": ["jointerritorialarmy.gov.in"],
    "https://cgda.nic.in/adm/": ["cgda.nic.in"],
    "https://www.drdo.gov.in/drdo/careers/ceptam-notice-board": ["drdo.gov.in"],
    "https://employmentnews.gov.in": ["employmentnews.gov.in"],
    "https://joinindianarmy.nic.in/default.aspx": ["joinindianarmy.nic.in"],
}


def track_url_for_exam(exam_id: str) -> Optional[str]:
    return _TRACK_MAP.get(exam_id)


def landmark_hosts_for(url: str) -> list[str]:
    return _PORTAL_LANDMARKS.get(url.rstrip("/"), _PORTAL_LANDMARKS.get(url, []))
