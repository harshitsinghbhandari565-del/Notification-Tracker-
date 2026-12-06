# =============================================================================
# Recruitment campaign/record data model (handoff §9.1 master_state.json schema).
# Source-traceability is preserved on every record.
# =============================================================================
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .models import CampaignStatus, LifecycleStage


class ImportantDate(BaseModel):
    """One date on a campaign (application open/close, exam, correction…)."""
    date_type: str  # e.g. APPLICATION_START / APPLICATION_END / EXAM_DATE
    event_date: date
    confirmed: bool = False  # is_confirmed in handoff schema


class Vacancy(BaseModel):
    total: Optional[int] = None
    branch: Optional[str] = None
    category_json: Optional[dict[str, int]] = None


class Campaign(BaseModel):
    """A single recruitment campaign / entry as tracked per §9.1 schema.

    Tolerates handoff-style keys (advt_number, flat application_start/end),
    mapping them into the structured `dates` list.
    """

    model_config = ConfigDict(extra="ignore")

    campaign_id: str
    advt_number: Optional[str] = None
    exam_id: Optional[str] = None
    source_id: str
    organization: Optional[str] = None
    title: str
    category: Optional[str] = None            # career category (see persons.py)
    lifecycle_stage: LifecycleStage = LifecycleStage.UNKNOWN
    notification_date: Optional[date] = None
    admission: bool = False                   # e.g. NDA attempt is an admission pathway
    total_vacancies: Optional[int] = None
    branch_vacancies: dict[str, int] = Field(default_factory=dict)

    min_academic_level: Optional[str] = None  # e.g. CLASS_12_APPEARING_OR_PASSED
    mandatory_subjects: list[str] = Field(default_factory=list)
    min_percentage: Optional[float] = None
    requires_class12_pcm: bool = False
    requires_btech_cse: bool = False   # specifically B.Tech/B.E. (engineering)
    requires_graduate_any: bool = False  # any bachelor's degree (e.g. CDS, SSC CPO)

    dob_range: Optional[dict[str, str]] = None  # {"start": ISO, "end": ISO}

    # Height eligibility (Kumaoni Hill Area Certificate: -5 cm statutory
    # relaxation for Army/Navy/IAF-Ground/ICG officer entries when allowed).
    min_height_cm_general: Optional[float] = None
    min_height_cm_kumaoni: Optional[float] = None
    hill_relaxation_allowed: bool = True

    # Focus-mode gate: only campaigns with notify_enabled=True AND
    # exam_id in Settings.allowed_alert_exam_ids may alert.
    notify_enabled: bool = False

    dates: list[ImportantDate] = Field(default_factory=list)
    status: CampaignStatus = CampaignStatus.ACTIVE
    user_relevance: Optional[str] = None
    relevance_details: dict[str, Any] = Field(default_factory=dict)

    official_pdf_url: Optional[str] = None
    application_url: Optional[str] = None
    related_links: list[str] = Field(default_factory=list)

    confirmed: bool = False                   # dates validated against an official doc
    notes: str = ""                           # provenance / human-audit notes
    last_verified_at: Optional[str] = None    # ISO timestamp
    info_status: str = "UNVERIFIED"           # OFFICIAL / INFERRED / UNCERTAIN

    @model_validator(mode="after")
    def _fill_organization(self) -> "Campaign":
        """Derive organization from the source registry when not provided
        (handoff §9.1 flat schema omits it)."""
        if not self.organization:
            try:
                from .sources import load_sources
                for s in load_sources():
                    if s.id == self.source_id:
                        self.organization = s.organization
                        break
            except Exception:  # pragma: no cover - registry should read cleanly
                pass
        return self

    def application_end_date(self) -> Optional[date]:
        for d in self.dates:
            if d.date_type == "APPLICATION_END":
                return d.event_date
        return None

    def exam_date(self) -> Optional[date]:
        for d in self.dates:
            if d.date_type == "EXAM_DATE":
                return d.event_date
        return None

    def next_actionable_date(self, today: date) -> Optional[date]:
        ends = self.application_end_date()
        exam = self.exam_date()
        if ends and ends >= today:
            return ends
        if exam and exam >= today:
            return exam
        return None

    def set_date(self, date_type: str, event_date: date, confirmed: bool = False) -> None:
        for d in self.dates:
            if d.date_type == date_type:
                d.event_date = event_date
                d.confirmed = confirmed
                return
        self.dates.append(ImportantDate(date_type=date_type, event_date=event_date, confirmed=confirmed))

    def merge_from(self, other: "Campaign") -> dict[str, Any]:
        """Merge observed fields from `other` into `self`; returns a diff summary."""
        changes: dict[str, Any] = {}
        for field in ("title", "organization", "official_pdf_url", "application_url",
                      "lifecycle_stage", "status", "total_vacancies",
                      "min_academic_level", "min_percentage", "notification_date",
                      "requires_class12_pcm", "requires_btech_cse",
                      "requires_graduate_any", "exam_id", "notify_enabled",
                      "min_height_cm_general", "min_height_cm_kumaoni",
                      "hill_relaxation_allowed"):
            old = getattr(self, field)
            new = getattr(other, field)
            if new is not None and new != old:
                changes[field] = {"old": str(old), "new": str(new)}
                setattr(self, field, new)
        if other.mandatory_subjects:
            if set(other.mandatory_subjects) != set(self.mandatory_subjects):
                changes["mandatory_subjects"] = {
                    "old": list(self.mandatory_subjects), "new": list(other.mandatory_subjects)
                }
                self.mandatory_subjects = other.mandatory_subjects
        if other.dob_range and other.dob_range != self.dob_range:
            changes["dob_range"] = {"old": self.dob_range, "new": other.dob_range}
            self.dob_range = other.dob_range
        if other.related_links:
            merged = list(dict.fromkeys([*self.related_links, *other.related_links]))
            if merged != self.related_links:
                changes["related_links"] = {"old": self.related_links, "new": merged}
                self.related_links = merged
        # Dates
        for od in other.dates:
            existing = next((d for d in self.dates if d.date_type == od.date_type), None)
            if existing is None:
                self.dates.append(od)
                changes[f"date:{od.date_type}"] = {"old": None, "new": od.event_date.isoformat()}
            elif existing.event_date != od.event_date:
                changes[f"date:{od.date_type}"] = {
                    "old": existing.event_date.isoformat(),
                    "new": od.event_date.isoformat(),
                }
                existing.event_date = od.event_date
                existing.confirmed = od.confirmed
        return changes

    def to_json_dict(self) -> dict:
        data = self.model_dump(mode="json")
        data["lifecycle_stage"] = self.lifecycle_stage.value
        data["status"] = self.status.value
        return data

    @classmethod
    def from_json_dict(cls, data: dict) -> "Campaign":
        # tolerate handoff-style keys, enums-as-strings, and flat date fields
        cleaned = dict(data)
        if "stage" in cleaned and "lifecycle_stage" not in cleaned:
            cleaned["lifecycle_stage"] = cleaned.pop("stage")
        if "source_id" not in cleaned:
            cleaned["source_id"] = cleaned.get("source", "UNKNOWN")
        if "source" in cleaned:
            cleaned.pop("source", None)
        # map min_pcm_percentage → min_percentage
        if "min_pcm_percentage" in cleaned and cleaned.get("min_percentage") is None:
            cleaned["min_percentage"] = cleaned.pop("min_pcm_percentage")
        else:
            cleaned.pop("min_pcm_percentage", None)
        # map flat date fields into the structured dates list
        dates = cleaned.pop("dates", None) or []
        take_dates = _coerce_dates(dates)
        existing_types = {d.date_type for d in take_dates}
        for flat in ("application_start", "application_end", "correction_end", "exam_date"):
            if flat in cleaned and cleaned[flat] and flat.upper() not in existing_types:
                take_dates.append(
                    ImportantDate(date_type=flat.upper(),
                                  event_date=_parse_iso(cleaned[flat]),
                                  confirmed=True))
        cleaned["dates"] = take_dates
        return cls(**cleaned)


def _parse_iso(value) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _coerce_dates(dates_raw) -> list[ImportantDate]:
    out: list[ImportantDate] = []
    for d in dates_raw or []:
        if not isinstance(d, dict):
            if isinstance(d, ImportantDate):
                out.append(d)
            continue
        dt = d.get("date_type")
        ev = d.get("event_date")
        if dt and ev:
            out.append(ImportantDate(date_type=dt,
                                     event_date=_parse_iso(ev),
                                     confirmed=bool(d.get("confirmed", False))))
    return out


def campaign_from_dict(data: dict) -> Campaign:
    """Build a Campaign from a seed/config dict (TOML/JSON) with dates mapping."""
    return Campaign.from_json_dict(data)
