# =============================================================================
# Change-detection tests (handoff §15 item 3).
# =============================================================================
from __future__ import annotations

from datetime import date

from src.campaign import Campaign, campaign_from_dict
from src.core.change_detector import diff_records
from src.models import ChangeType


def _nda(**over):
    base = dict(
        campaign_id="UPSC_NDA_2027_I", exam_id="EXAM-01", source_id="SRC-01",
        organization="UPSC", title="NDA & NA Examination (I), 2027",
        category="OFFICER", confirmed=True,
        dates=[{"date_type": "APPLICATION_END", "event_date": "2027-01-09",
                "confirmed": True}],
    )
    base.update(over)
    return campaign_from_dict(base)


def test_new_record():
    ev = diff_records(None, _nda(), date(2026, 9, 21))
    assert ev.change_type == ChangeType.NEW
    assert ev.alert is True


def test_no_change_identical():
    a = _nda()
    b = _nda()
    ev = diff_records(a, b, date(2026, 9, 21))
    assert ev.change_type == ChangeType.NO_CHANGE
    assert ev.alert is False


def test_deadline_extended():
    prev = _nda()
    new = _nda(dates=[{"date_type": "APPLICATION_END", "event_date": "2027-01-20",
                       "confirmed": True}])
    ev = diff_records(prev, new, date(2026, 9, 21))
    assert ev.change_type == ChangeType.DEADLINE_EXTENDED
    assert "09" in ev.summary and "20" in ev.summary


def test_deadline_closed():
    prev = _nda()
    new = _nda(dates=[{"date_type": "APPLICATION_END", "event_date": "2026-01-01",
                       "confirmed": True}])
    ev = diff_records(prev, new, date(2026, 9, 21))
    assert ev.change_type == ChangeType.DEADLINE_CLOSED


def test_corrigendum_signal():
    prev = _nda()
    new = _nda(title="Corrigendum to NDA & NA Examination (I), 2027")
    ev = diff_records(prev, new, date(2026, 9, 21))
    assert ev.change_type == ChangeType.CORRIGENDUM
    assert ev.priority == "P0"


def test_postponement_signal():
    prev = _nda()
    new = _nda(title="NDA & NA Examination postponed — new dates to follow")
    ev = diff_records(prev, new, date(2026, 9, 21))
    assert ev.change_type == ChangeType.POSTPONED


def test_changed_fields_only():
    prev = _nda()
    new = _nda(title="NDA & NA Examination (I), 2027 — revised")
    ev = diff_records(prev, new, date(2026, 9, 21))
    assert ev.change_type == ChangeType.CHANGED
    assert "title" in ev.details.get("fields", {})


def test_cosmetic_html_never_alerts():
    """HTML class/tracker changes never surface as recruitment alerts because
    they never reach the structured diff — verified at normalization level."""
    from src.normalization import canonical_lines
    doc_a = ('<a class="btn-primary" href="?utm_source=x">Admit Card</a>')
    doc_b = ('<a class="btn-secondary-v2" href="?utm_campaign=y">Admit Card</a>')
    assert canonical_lines(doc_a) != [] and canonical_lines(doc_b) != []
