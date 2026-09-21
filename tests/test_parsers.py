# =============================================================================
# Parser + regex-engine tests (handoff §15 items 1-2).
# Fixtures are sanitized; no real facts are asserted as source of truth.
# =============================================================================
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from src.parsers.html_parser import parse as html_parse
from src.parsers.pdf_parser import parse as pdf_parse
from src.parsers.regex_engine import (
    classify_signals,
    detect_academic_requirements,
    extract_dates,
    extract_dob_range,
    extract_percentage,
    extract_vacancy_count,
    signal_present,
)

FIXTURES = Path(__file__).parent / "fixtures"


# ------------------------------------------------------------- date parsing --
def test_extract_dates_ddmmyyyy():
    out = extract_dates("Applications close on 09-01-2027.")
    assert out, "expected a date"
    assert out[0]["date"] == date(2027, 1, 9)


def test_extract_dates_dot_separated():
    out = extract_dates("Closing date: 31.12.2027")
    assert out and out[0]["date"] == date(2027, 12, 31)


def test_extract_dates_month_abbrev():
    out = extract_dates("Exam on 15-Jan-2027")
    assert out and out[0]["date"] == date(2027, 1, 15)


def test_dob_range_extraction():
    text = ("Candidates must be born not earlier than 02-07-2008 and not "
            "later than 01-07-2011.")
    rng = extract_dob_range(text)
    assert rng == {"start": "2008-07-02", "end": "2011-07-01"}


def test_dob_range_single_bound():
    rng = extract_dob_range("Born not earlier than 02-07-2008.")
    assert rng == {"start": "2008-07-02", "end": None}


# --------------------------------------------------- percentage / vacancies --
def test_percentage_extractor():
    assert extract_percentage("Minimum 60% aggregate marks") == 60.0
    assert extract_percentage("70% in PCM required") == 70.0
    assert extract_percentage("no percentage here") is None


def test_vacancy_extractor():
    assert extract_vacancy_count("Total Vacancies: 400 posts") == 400
    assert extract_vacancy_count("1,871 posts notified") == 1871
    assert extract_vacancy_count("nothing") is None


# ----------------------------------------------------- academic requirement --
def test_academic_requirements_pcm_cs():
    reqs = detect_academic_requirements(
        "Candidates with 10+2 (PCM) are eligible. B.Tech Computer Science for "
        "technical entries.")
    assert reqs["requires_class12_pcm"] is True
    assert reqs["requires_btech_cse"] is True


def test_academic_requirements_none():
    reqs = detect_academic_requirements("Applications invited from graduates.")
    assert reqs["requires_class12_pcm"] is False


# ------------------------------------------------------------- signal logic --
def test_signal_corrigendum():
    assert signal_present("Corrigendum issued for NDA 2027.", "CORRIGENDUM") is True
    assert signal_present("Latest circular", "CORRIGENDUM") is False


def test_signal_negation():
    # "no corrigendum" must NOT be treated as a corrigendum event
    sigs = classify_signals("There is no corrigendum for this exam.")
    corrigenda = [s for s in sigs if s["kind"] == "CORRIGENDUM" and not s["is_negative"]]
    assert corrigenda == []


def test_signal_postponed_admitcard_extension():
    assert signal_present("Examination is postponed until further notice.", "POSTPONED")
    assert signal_present("Admit card released for download.", "ADMIT_CARD")
    assert signal_present("Last date extended to 31-12-2027.", "EXTENSION")


# ------------------------------------------------------------- HTML parsing --
def test_html_parse_upsc_table():
    page = html_parse((FIXTURES / "upsc_active_exams.html").read_bytes(),
                      url="https://upsc.gov.in/examinations/active-exams",
                      link_landmarks=["upsc.gov.in"])
    assert "NDA" in page.title or "UPSC" in page.title
    pdfs = [l for l in page.links if l["is_pdf"]]
    assert pdfs, "expected at least one PDF link"
    assert all(l["url"].startswith("https://") for l in page.links)
    # footer timestamp noise must not appear as meaningful content
    assert "auto-generated" not in "\n".join(page.normalized_lines[:20])


def test_html_parse_corrigendum_links():
    page = html_parse((FIXTURES / "corrigendum_page.html").read_bytes(),
                      url="https://example.gov.in/notices")
    assert "Corrigendum" in page.text


def test_table_extraction_upsc():
    from src.parsers.html_parser import extract_table_records
    html = (FIXTURES / "upsc_active_exams.html").read_bytes()
    records = extract_table_records(html, url="https://upsc.gov.in/examinations/active-exams")
    assert records, "expected table records"
    # NDA row → contains title keywords and a PDF link
    nda = next((r for r in records if "NDA" in r["title"]), None)
    assert nda is not None
    assert nda["date"] == "2027-01-09"
    assert nda["link"] and nda["link"].endswith(".pdf")


# --------------------------------------------------------------- PDF parsing --
def make_pdf(draw_fn) -> bytes:
    import fitz  # PyMuPDF
    doc = fitz.open()
    page = doc.new_page()
    draw_fn(page)
    data = doc.tobytes()
    doc.close()
    return data


def test_pdf_parse_valid():
    pdf = make_pdf(lambda p: p.insert_text((72, 72),
        "RECRUITMENT NOTIFICATION\nTotal Vacancies: 400\nClose: 09-01-2027"))
    parsed = pdf_parse(pdf, filename_hint="notice.pdf")
    assert parsed.ok is True
    assert parsed.page_count > 0
    assert parsed.text
    assert parsed.fingerprint


def test_pdf_parse_in_memory_no_tmpfile(tmp_path):
    # ensure no temp file artifacts created in cwd during parse
    import os
    before = set(os.listdir(tmp_path))
    pdf = make_pdf(lambda p: p.insert_text((72, 72), "VACANCY 10 posts"))
    pdf_parse(pdf, filename_hint="x.pdf")
    after = set(os.listdir(tmp_path))
    assert before == after, "PDF parser must not write files"


def test_pdf_parse_failure_never_raises():
    parsed = pdf_parse(b"%PDF-1.4 garbage-not-a-real-pdf", filename_hint="bad.pdf")
    assert parsed.ok is False
    assert parsed.error
