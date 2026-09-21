# =============================================================================
# Normalization — strip dynamic tokens, whitespace noise, tracking params, and
# cosmetic differences so change detection compares MEANINGFUL content only
# (handoff §7 STAGE 2). Returns stable lowercase token lines for hashing.
# =============================================================================
from __future__ import annotations

import re

# Dynamic/throwaway tokens that must not trigger change detection.
_WS_RE = re.compile(r"\s+")

# csrf / nonce-ish names
_DYNAMIC_ATTRS_RE = re.compile(
    r"\b(?:csrf|csrfmiddlewaretoken|authenticity_token|nonce|_token|token|sid|"
    r"sessionid|jsessionid|phpsessid|viewstate|__viewstate|eventvalidation|"
    r"__eventvalidation|x-csrf-token)\b[=:][^\s;&\"']*",
    re.IGNORECASE,
)

# tracking query params we deliberately drop from links
_TRACKING_PARAMS_RE = re.compile(r"[?&](?:utm_[a-z]+|fbclid|gclid|ref|source|mc_[a-z]+|pk_[a-z]+|cmpid)=[^&\s\"'<>]*", re.IGNORECASE)

# timestamps that don't imply recruitment change (typical site metadata)
_TIMESTAMP_PATTERNS: list[re.Pattern] = [
    re.compile(r"\b(?:0?[1-9]|1[0-2])/(?:0?[1-9]|[12]\d|3[01])/\d{4},\s*at\s+\d{1,2}:\d{2}\s*(?:am|pm)\b", re.IGNORECASE),
    re.compile(r"\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})\b"),
    re.compile(r"\b\d{1,2}:\d{2}:\d{2}\s*(?:am|pm)\b", re.IGNORECASE),
    re.compile(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{1,2},\s+\d{4}\b", re.IGNORECASE),
]


def clean_url(url: str) -> str:
    """Drop tracking params; return a stable comparable URL."""
    if not url:
        return ""
    return _TRACKING_PARAMS_RE.sub("", url.strip()).rstrip("?&")


def strip_dynamic(html_or_text: str) -> str:
    """Remove dynamic tokens + timestamp noise + collapse whitespace."""
    if not html_or_text:
        return ""
    text = _DYNAMIC_ATTRS_RE.sub("", html_or_text)
    for pattern in _TIMESTAMP_PATTERNS:
        text = pattern.sub("", text)
    text = _WS_RE.sub(" ", text)
    return text.strip()


def normalize_tokens(html_or_text: str) -> list[str]:
    """Normalize to a sorted-ish, case-folded token list for hashing.

    Sorting is NOT applied here by default; the caller hashes the canonical
    order. We provide this token list for transparency/debug.
    """
    text = strip_dynamic(html_or_text)
    seen: list[str] = []
    for token in re.split(r"\s+", text.lower()):
        token = token.strip(".,;:!?()[]{}<>«»\"'")
        if token and token not in seen:
            seen.append(token)
    return seen


def canonical_lines(html_or_text: str) -> list[str]:
    """Canonical comparison form: unique non-empty lines, case-folded."""
    text = strip_dynamic(html_or_text)
    lines = []
    seen = set()
    for raw in re.split(r"[\r\n]+", text):
        line = " ".join(raw.split()).strip().lower()
        if line and line not in seen:
            seen.add(line)
            lines.append(line)
    return lines
