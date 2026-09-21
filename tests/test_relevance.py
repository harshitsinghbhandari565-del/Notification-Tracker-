# =============================================================================
# Relevance/eligibility tests (handoff §15 item 4).
# =============================================================================
from __future__ import annotations

from datetime import date

from src.campaign import campaign_from_dict
from src.core.relevance_filter import evaluate
from src.persons import (
    CURRENTLY_ELIGIBLE,
    NOT_ELIGIBLE,
    POTENTIALLY_ELIGIBLE_FUTURE,
    REQUIRES_VERIFICATION,
    domicile_height_relaxation,
)


def test_nda_currently_eligible(person):
    c = campaign_from_dict({
        "campaign_id": "NDA", "source_id": "SRC-01", "organization": "UPSC",
        "title": "NDA & NA (I) 2027", "category": "OFFICER",
        "min_academic_level": "CLASS_12_PCM",
        "mandatory_subjects": ["PHYSICS", "MATHEMATICS"],
        "requires_class12_pcm": True, "admission": True, "confirmed": True,
        "dob_range": {"start": "2008-07-02", "end": "2011-07-01"},
    })
    res = evaluate(c, person, when=date(2026, 9, 21))
    assert res["relevance"] == CURRENTLY_ELIGIBLE


def test_drdo_future_eligible(person):
    c = campaign_from_dict({
        "campaign_id": "DRDO", "source_id": "SRC-08", "organization": "DRDO RAC",
        "title": "Scientist B", "category": "DRDO_RESEARCH",
        "min_academic_level": "B_TECH_CSE", "requires_btech_cse": True,
        "confirmed": True,
    })
    res = evaluate(c, person, when=date(2026, 9, 21))
    assert res["relevance"] == POTENTIALLY_ELIGIBLE_FUTURE


def test_cds_future_eligible_any_graduate(person):
    c = campaign_from_dict({
        "campaign_id": "CDS", "source_id": "SRC-01", "organization": "UPSC",
        "title": "CDS (II) 2026", "category": "OFFICER",
        "min_academic_level": "GRADUATE", "requires_graduate_any": True,
        "confirmed": True,
    })
    res = evaluate(c, person, when=date(2026, 9,21))
    assert res["relevance"] == POTENTIALLY_ELIGIBLE_FUTURE


def test_not_eligible_non_pcm(person_not_pcm):
    c = campaign_from_dict({
        "campaign_id": "TES", "source_id": "SRC-02", "organization": "Indian Army",
        "title": "10+2 TES", "category": "OFFICER",
        "min_academic_level": "CLASS_12_PCM",
        "mandatory_subjects": ["PHYSICS", "MATHEMATICS"],
        "requires_class12_pcm": True, "admission": True, "confirmed": True,
    })
    res = evaluate(c, person_not_pcm, when=date(2026, 9, 21))
    assert res["relevance"] == NOT_ELIGIBLE


def test_not_eligible_non_indian(person_non_indian):
    c = campaign_from_dict({
        "campaign_id": "X", "source_id": "SRC-01", "organization": "UPSC",
        "title": "Any", "category": "OFFICER", "confirmed": True,
    })
    res = evaluate(c, person_non_indian, when=date(2026, 9, 21))
    assert res["relevance"] == NOT_ELIGIBLE


def test_uncertain_no_facts(person):
    c = campaign_from_dict({
        "campaign_id": "Y", "source_id": "SRC-09", "organization": "CEPTAM",
        "title": "Notice", "category": "OTHER", "confirmed": True,
    })
    # no structured eligibility facts → must not guess
    res = evaluate(c, person, when=date(2026, 9, 21))
    assert res["relevance"] == REQUIRES_VERIFICATION


def test_age_out_of_range(person):
    c = campaign_from_dict({
        "campaign_id": "Z", "source_id": "SRC-01", "organization": "UPSC",
        "title": "Aged out", "category": "OFFICER",
        "requires_class12_pcm": True, "admission": True, "confirmed": True,
        "dob_range": {"start": "2015-01-01", "end": "2016-01-01"},
    })
    res = evaluate(c, person, when=date(2026, 9, 21))
    assert res["relevance"] == NOT_ELIGIBLE


def test_height_relaxation_kumaoni(person):
    relax = domicile_height_relaxation(person, "AGNIVEER_SERVICE")
    assert relax and relax["relaxed_cm"] == 163
    capf = domicile_height_relaxation(person, "CAPF_SECURITY")
    assert capf and capf["relaxed_cm"] == 165
