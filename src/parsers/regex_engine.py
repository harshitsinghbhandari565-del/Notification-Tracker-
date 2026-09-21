# =============================================================================
# Deterministic extraction engine (PROJECT_HANDOFF.md §8.1)
#  - date / age-DOB / academic / percentage / vacancy extraction
#  - event-signal classification (corrigendum, postponed, result, admit card…)
# Regex & keyword rules only. Grounded strictly in source text — no invention.
# =============================================================================
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Optional

# --------------------------------------------------------------------------
# Date extraction (handoff §8.1 rule 1)
#   \b(\d{1,2}[-/.](?:0[1-9]|1[0-2]|[A-Za-z]{3})[-/.]20\d{2})\b
# --------------------------------------------------------------------------
_DATE_RE = re.compile(
    r"\b(\d{1,2})[-/.](0?[1-9]|1[0-2]|[A-Za-z]{3})[-/.]((?:19|20)\d{2})\b"
)
_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}


def parse_date_token(day: str, month: str, year: str) -> Optional[date]:
    try:
        if month.isdigit():
            m = int(month)
        else:
            m = _MONTHS.get(month.lower()[:3].lstrip("0") or month.lower())
            if m is None and month.lower().startswith("sept"):
                m = 9
            if m is None:
                key = month.lower()[:3]
                m = _MONTHS.get(key, _MONTHS.get(key + "t"))
        if not m or m > 12:
            return None
        return date(int(year), m, int(day))
    except ValueError:
        return None


def extract_dates(text: str, today: Optional[date] = None) -> list[dict]:
    """Return a list of {raw, iso, date} for every date found in `text`."""
    if not text:
        return []
    results = []
    seen = set()
    for m in _DATE_RE.finditer(text):
        d = parse_date_token(m.group(1), m.group(2), m.group(3))
        if d is None:
            continue
        key = (d.isoformat(), m.start())
        if key in seen:
            continue
        seen.add(key)
        results.append({
            "raw": m.group(0),
            "iso": d.isoformat(),
            "date": d,
            "index": m.start(),
        })
    return results


# --------------------------------------------------------------------------
# DOB-range extraction (handoff §8.1 rule 2)
# "born not earlier than 02-07-2008 and not later than 01-07-2011"
# --------------------------------------------------------------------------
_DOB_RE = re.compile(
    r"born\s+not\s+(?:earlier|before)\s+than\s+"
    r"(\d{1,2}[-/.][A-Za-z0-9]+[-/.]\d{4})"
    r".{0,120}?"
    r"(?:born\s+|and\s+)?not\s+(?:later|after)\s+than\s+"
    r"(\d{1,2}[-/.][A-Za-z0-9]+[-/.]\d{4})",
    re.IGNORECASE | re.DOTALL,
)
_DOB_SINGLE_RE = re.compile(
    r"(?:born|date of birth)\s+(?:not\s+)?(?:earlier|before)\s+than\s+"
    r"(\d{1,2}[-/.][A-Za-z0-9]+[-/.]\d{4})",
    re.IGNORECASE,
)


def extract_dob_range(text: str) -> Optional[dict]:
    """Extract a DOB eligibility range {'start': ISO, 'end': ISO}."""
    if not text:
        return None
    m = _DOB_RE.search(text)
    if m:
        s = _dob_bound_to_date(m.group(1))
        e = _dob_bound_to_date(m.group(2))
        if s and e:
            if s > e:
                s, e = e, s
            return {"start": s.isoformat(), "end": e.isoformat()}
    m = _DOB_SINGLE_RE.search(text)
    if m:
        s = _dob_bound_to_date(m.group(1))
        if s:
            return {"start": s.isoformat(), "end": None}
    return None


def _dob_bound_to_date(token: str) -> Optional[date]:
    m = _DATE_RE.search(token)
    if not m:
        return None
    return parse_date_token(m.group(1), m.group(2), m.group(3))


# --------------------------------------------------------------------------
# Academic prerequisite detection (handoff §8.1 rule 3)
# --------------------------------------------------------------------------
_CLASS12_TOKENS = ("10+2", "12th", "class 12", "class xii", "intermediate", "10 + 2")
_BTECH_TOKENS = ("b.tech", "b.e", "b.e.", "engineering", "bachelor of technology",
                 "bachelor of engineering")
_PCM_RE = re.compile(r"\bpcm\b|\bphysics\s*(?:,|&|and)\s*chemistry\s*(?:,|&|and)\s*mathematics\b", re.IGNORECASE)
_CS_RE = re.compile(r"\b(?:computer\s*science|cse|information\s*technology|informatics)\b", re.IGNORECASE)


def detect_academic_requirements(text: str) -> dict:
    lowered = (text or "").lower()
    return {
        "requires_class12_pcm": any(t in lowered for t in _CLASS12_TOKENS)
                                 and bool(_PCM_RE.search(lowered)),
        "requires_btech_cse": any(t in lowered for t in _BTECH_TOKENS)
                              and bool(_CS_RE.search(lowered)),
        "requires_btech_any": any(t in lowered for t in _BTECH_TOKENS),
    }


# --------------------------------------------------------------------------
# Percentage & vacancy extraction (handoff §8.1 rules 4-5)
# --------------------------------------------------------------------------
_VACANCY_RE = re.compile(
    r"(?:total\s+)?(?:number\s+of\s+)?(?:vacanc(?:y|ies)|posts?|positions?)"
    r"\s*(?::|is|are|of|–|-|approx\.?|about|upto|up to|stand[s]? at)?\s*"
    r"(\d{1,6}(?:,\d{3})*)\s*(?:posts?|vacanc(?:y|ies))?",
    re.IGNORECASE,
)
# Number-first form: "1,871 posts notified", "400 vacancies in ..."
_VACANCY_NUM_RE = re.compile(
    r"(\d{1,6}(?:,\d{3})*)\s*(?:posts?|vacanc(?:y|ies)|positions?)",
    re.IGNORECASE,
)
_PCT_RE = re.compile(
    r"(\d{1,2}(?:\.\d{1,2})?)\s*%\s*(?:aggregate|marks|score|in\s+pcm|in\s+aggregate|\b)",
    re.IGNORECASE,
)


def extract_vacancy_count(text: str) -> Optional[int]:
    if not text:
        return None
    matches = list(_VACANCY_RE.findall(text)) + list(_VACANCY_NUM_RE.findall(text))
    if not matches:
        return None
    return max(int(m.replace(",", "")) for m in matches)


def extract_percentage(text: str) -> Optional[float]:
    if not text:
        return None
    matches = _PCT_RE.findall(text)
    if not matches:
        return None
    return max(float(m) for m in matches)


# --------------------------------------------------------------------------
# Event-signal classification (handoff §7 STAGE 3 keyword rules)
# --------------------------------------------------------------------------
_SIGNAL_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("CORRIGENDUM", ("corrigendum", "corrigenda", "addendum", "amendment to", "errata")),
    ("POSTPONED", ("postpon", "deferred", "reschedul", "stands postponed", "put off")),
    ("CANCELLED", ("cancell", "withdrawn", "stand cancelled", "stands cancelled")),
    ("RESULT", ("result", "final answer key", "cut off marks", "final merit list",
                "written result", "final result")),
    ("ADMIT_CARD", ("admit card", "e-admit card", "call letter", "hall ticket",
                    "admission certificate")),
    ("INTERVIEW", ("interview", "ssb interview", "document verification")),
    ("EXTENSION", ("extended", "extension of", "closing date", "last date")),
]

_NEG_PREFIXES = ("no ", "not ", "without ", "nothing ", "neither ")
_NEG_RE = re.compile(r"(?:^|\s)(no|not|without|nothing|neither)\s*$", re.IGNORECASE)


def classify_signals(text: str) -> list[dict]:
    """Return ordered event signals with evidence snippets & negation flags."""
    if not text:
        return []
    results: list[dict] = []
    lowered = text.lower()
    for kind, keywords in _SIGNAL_KEYWORDS:
        for kw in keywords:
            idx = lowered.find(kw)
            while idx != -1:
                ctx_start = max(0, idx - 40)
                ctx_end = min(len(text), idx + len(kw) + 40)
                snippet = " ".join(text[ctx_start:ctx_end].split())
                before = lowered[max(0, idx - 12):idx]
                is_neg = bool(_NEG_RE.search(before))
                results.append({
                    "kind": kind,
                    "evidence": snippet,
                    "is_negative": is_neg,
                })
                idx = lowered.find(kw, idx + len(kw))
    return results


def signal_present(text: str, kind: str) -> bool:
    return any(s["kind"] == kind and not s["is_negative"] for s in classify_signals(text))
