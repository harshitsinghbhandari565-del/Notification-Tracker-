# =============================================================================
# Shared pytest fixtures (sanitized — no real candidate data, all value
# placeholders clearly synthetic and marked as such in comments).
# =============================================================================
from __future__ import annotations

from pathlib import Path

import pytest

from src.campaign import Campaign, ImportantDate, campaign_from_dict
from src.config import get_state_dir, STATE_DIR_OVERRIDE
from src.persons import Person


# ------------------------------------------------------------------ profile --
# Exact verified profile (never invent): DOB 23 Sep 2010 | Class 12 PCM+CS
# (Lucknow) -> 4-yr B.Tech CSE | General Male | 155 cm Kumaoni Hill Cert.
@pytest.fixture
def person() -> Person:
    return Person(dob="2010-09-23", gender="MALE", category="GENERAL",
                  nationality="INDIAN", state_domicile="UTTARAKHAND",
                  current_city_state="LUCKNOW_UP",
                  board_exam_finish_date="2027-03-31",
                  regional_tribe="KUMAONI", height_cm=155.0,
                  current_edu="CLASS_12_ONGOING", stream="PCM_CS",
                  target_degree="B_TECH_CSE")


@pytest.fixture
def person_not_pcm() -> Person:
    return Person(dob="2010-09-23", gender="MALE", category="GENERAL",
                  nationality="INDIAN", state_domicile="UTTARAKHAND",
                  current_city_state="LUCKNOW_UP",
                  board_exam_finish_date="2027-03-31",
                  regional_tribe="KUMAONI", height_cm=155.0,
                  current_edu="CLASS_12_ONGOING", stream="COMMERCE",
                  target_degree="B_TECH_CSE")


@pytest.fixture
def person_non_indian() -> Person:
    return Person(dob="2010-09-23", gender="MALE", category="GENERAL",
                  nationality="NEPALI", state_domicile="UTTARAKHAND",
                  current_city_state="LUCKNOW_UP",
                  board_exam_finish_date="2027-03-31",
                  regional_tribe="KUMAONI", height_cm=155.0,
                  current_edu="CLASS_12_ONGOING", stream="PCM_CS",
                  target_degree="B_TECH_CSE")


# ---------------------------------------------------------------- campaigns --
@pytest.fixture
def nda_campaign() -> Campaign:
    return campaign_from_dict({
        "campaign_id": "UPSC_NDA_2027_I",
        "exam_id": "EXAM-01",
        "source_id": "SRC-01",
        "organization": "UPSC",
        "title": "National Defence Academy and Naval Academy Examination (I), 2027",
        "category": "OFFICER",
        "lifecycle_stage": "ANNOUNCED",
        "min_academic_level": "CLASS_12_PCM",
        "mandatory_subjects": ["PHYSICS", "MATHEMATICS"],
        "requires_class12_pcm": True,
        "admission": True,
        "dob_range": {"start": "2008-07-02", "end": "2011-07-01"},
        "official_pdf_url": "https://upsc.gov.in/nda-notice-2027.pdf",
        "application_url": "https://upsconline.nic.in",
        "confirmed": True,
        "dates": [{"date_type": "APPLICATION_END",
                   "event_date": "2027-01-09", "confirmed": True}],
    })


@pytest.fixture
def drdo_campaign() -> Campaign:
    return campaign_from_dict({
        "campaign_id": "DRDO_SCIB_2026",
        "exam_id": "EXAM-10",
        "source_id": "SRC-08",
        "organization": "DRDO RAC",
        "title": "DRDO Scientist 'B' Recruitment (Computer Science)",
        "category": "DRDO_RESEARCH",
        "lifecycle_stage": "ANNOUNCED",
        "min_academic_level": "B_TECH_CSE",
        "requires_btech_cse": True,
        "official_pdf_url": "https://rac.gov.in/scientist-b-2026.pdf",
        "application_url": "https://rac.gov.in",
        "confirmed": True,
    })


@pytest.fixture
def cds_campaign() -> Campaign:
    return campaign_from_dict({
        "campaign_id": "UPSC_CDS_2026_II",
        "exam_id": "EXAM-04",
        "source_id": "SRC-01",
        "organization": "UPSC",
        "title": "Combined Defence Services Examination (II), 2026",
        "category": "OFFICER",
        "lifecycle_stage": "ANNOUNCED",
        "min_academic_level": "GRADUATE",
        "requires_graduate_any": True,
        "official_pdf_url": "https://upsc.gov.in/cds-2026-ii.pdf",
        "application_url": "https://upsconline.nic.in",
        "confirmed": True,
    })
