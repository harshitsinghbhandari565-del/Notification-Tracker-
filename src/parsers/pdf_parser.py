# =============================================================================
# In-memory PDF parser (PROJECT_HANDOFF.md §6 ADR-06, task §10).
# PyMuPDF (import fitz). PDFs are never written to disk — text is extracted
# from the in-memory byte stream. Extraction failure is captured, never fatal.
# =============================================================================
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from ..fingerprint import sha256_text


@dataclass
class ParsedPDF:
    ok: bool
    page_count: int = 0
    text: str = ""
    title: str = ""
    metadata: dict = field(default_factory=dict)
    error: Optional[str] = None
    fingerprint: Optional[str] = None
    normalized_lines: list[str] = field(default_factory=list)


def parse(pdf_bytes: bytes, filename_hint: str = "") -> ParsedPDF:
    if not pdf_bytes:
        return ParsedPDF(ok=False, error="Empty PDF payload")
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:  # pragma: no cover
        return ParsedPDF(ok=False, error=f"PyMuPDF unavailable: {exc}")

    try:
        # Open from an in-memory stream (no temp files written).
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        if doc.needs_pass:
            return ParsedPDF(ok=False, error="PDF is password-protected")
        text_parts: list[str] = []
        for page in doc:
            text_parts.append(page.get_text("text"))
        text = "\n\n".join(text_parts)
        meta = dict(doc.metadata or {})
        title = meta.get("title") or _derive_title(text) or filename_hint or ""
        page_count = doc.page_count
        doc.close()
        fp = sha256_text(text) if text.strip() else sha256_text(str(pdf_bytes))
        from ..normalization import canonical_lines
        return ParsedPDF(
            ok=True,
            page_count=page_count,
            text=text,
            title=title.strip()[:300],
            metadata=meta,
            fingerprint=fp,
            normalized_lines=canonical_lines(text),
        )
    except Exception as exc:
        # fitz.FileDataError, corrupted streams, etc.
        return ParsedPDF(ok=False, error=f"PDF extraction failed: {type(exc).__name__}: {exc}")


_TITLE_RE = re.compile(
    r"(?:RECRUITMENT|RECRUIT|APPOINTMENT|VACANCY|NOTIFICATION)\b.{0,400}",
    re.IGNORECASE,
)


def _derive_title(text: str, max_chars: int = 300) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return ""
    for ln in lines[:8]:  # title usually in first lines
        if len(ln) > 20:
            return ln[:max_chars]
    return lines[0][:max_chars]
