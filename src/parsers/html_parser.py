# =============================================================================
# HTML parser (PROJECT_HANDOFF.md §6 ADR, traceability matrix).
# BeautifulSoup + lxml. Two outputs:
#   1) normalized text (for content-hash change detection)
#   2) discovered links (recruitment notices / PDFs), filtered to relevant
#      official hosts with recruitment-compatible anchor text
# =============================================================================
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from ..normalization import canonical_lines, clean_url
from ..sources import landmark_hosts_for
from .regex_engine import extract_dates

# Anchor-text keywords that suggest a recruitment-relevant link.
_ANCHOR_HINTS = re.compile(
    r"vacanc|recruit|advert|notification|notice|corrigendum|addendum|"
    r"admit|result|exam|application|apply|rally|enroll|schedule|prospectus|"
    r"information\s+brochure|advt|\\bpost\\b",
    re.IGNORECASE,
)
_RELEVANT_EXTENSIONS = (".pdf", ".htm", ".html", ".aspx", ".php", ".jsp", "")


@dataclass
class ParsedPage:
    url: str
    title: str
    normalized_lines: list[str] = field(default_factory=list)
    links: list[dict] = field(default_factory=list)
    text: str = ""
    raw_html: str = ""


def strip_tags_keep_text(html: str) -> str:
    """Extract visible text from HTML (no scripts/styles/nav/footer noise)."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "iframe", "svg", "form",
                     "input", "button", "nav", "footer", "header"]):
        tag.decompose()
    # Remove nodes whose class/id indicates boilerplate metadata/footers.
    for node in soup.find_all(True):
        marker = " ".join(filter(None, [
            str(node.get("class")) if node.get("class") else "",
            str(node.get("id")) if node.get("id") else "",
        ])).lower()
        if any(k in marker for k in ("footer", "header", "last-update",
                                     "last-updated", "site-meta", "disclaimer",
                                     "breadcrumb")):
            node.decompose()
    text = soup.get_text("\n")
    return text


def parse(html: bytes | str, url: str = "", link_landmarks: list[str] | None = None) -> ParsedPage:
    decoded = html.decode("utf-8", errors="ignore") if isinstance(html, bytes) else html
    soup = BeautifulSoup(decoded, "lxml")
    title = (soup.title.get_text(strip=True) if soup.title else "")[:300]
    text = strip_tags_keep_text(decoded)

    links: list[dict] = []
    landmark_hosts = link_landmarks or []
    seen = set()
    for a in soup.find_all("a", href=True):
        href = a.get("href", "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        absolute = clean_url(urljoin(url, href)) if url else clean_url(href)
        if not absolute.startswith(("http://", "https://")):
            continue
        parsed = urlparse(absolute)
        if landmark_hosts and parsed.hostname and not any(
            parsed.hostname == h or parsed.hostname.endswith("." + h)
            for h in landmark_hosts
        ):
            continue
        anchor = " ".join(a.get_text(" ", strip=True).split())[:200]
        if not anchor:
            # use nearby text as fallback anchor
            parent_text = " ".join(a.parent.get_text(" ", strip=True).split())[:200]
            anchor = parent_text or parsed.path.rsplit("/", 1)[-1]
        if absolute in seen:
            continue
        seen.add(absolute)
        links.append({
            "url": absolute,
            "anchor": anchor,
            "is_pdf": parsed.path.lower().endswith(".pdf"),
            "is_relevant": bool(_ANCHOR_HINTS.search(anchor))
                            or parsed.path.lower().endswith(".pdf"),
        })

    return ParsedPage(
        url=url,
        title=title,
        normalized_lines=canonical_lines(text),
        links=sorted(links, key=lambda l: (not l["is_relevant"], l["anchor"].lower())),
        text=text,
        raw_html=decoded,
    )


def extract_table_records(html: bytes | str, url: str = "",
                          landmark_hosts: list[str] | None = None) -> list[dict]:
    """Extract structured records from HTML tables (UPSC/DRDO/PSU style).

    Returns list of {title, date (iso|None), link (url|None), cells (list)}.
    Header rows are skipped. Row text of every non-empty cell is joined to
    form the record title; the first PDF/href in a row is the record link;
    the first extracted date is the record's deadline.
    """
    decoded = html.decode("utf-8", errors="ignore") if isinstance(html, bytes) else html
    soup = BeautifulSoup(decoded, "lxml")
    hosts = landmark_hosts or []
    records: list[dict] = []

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        header_idx = _find_header_index(rows)
        for r_i, row in enumerate(rows):
            if r_i == header_idx:
                continue
            cells = row.find_all(["td", "th"])
            cell_texts = []
            link = None
            for cell in cells:
                txt = " ".join(cell.get_text(" ", strip=True).split())
                if txt:
                    cell_texts.append(txt)
                if link is None:
                    a = cell.find("a", href=True)
                    if a:
                        href = a["href"].strip()
                        if href and not href.startswith(("#", "javascript:", "mailto:")):
                            absolute = clean_url(urljoin(url, href)) if url else clean_url(href)
                            if absolute.startswith(("http://", "https://")):
                                link = absolute
            if not cell_texts:
                continue
            title = " — ".join(cell_texts)[:300]
            row_dates = extract_dates(" ".join(cell_texts))
            record = {
                "title": title,
                "date": row_dates[0]["iso"] if row_dates else None,
                "link": link,
                "cells": cell_texts,
            }
            records.append(record)
    return records


def _find_header_index(rows) -> int:
    """Locate the header row (th-heavy or keyword-heavy)."""
    for i, row in enumerate(rows[:6]):
        th_count = len(row.find_all("th"))
        if th_count >= 2:
            return i
    # fallback: first row if it has fewer than 2 anchors and no dates
    first = rows[0]
    if first and not first.find("a") and not extract_dates(first.get_text()):
        return 0
    return -1
