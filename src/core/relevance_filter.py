# =============================================================================
# Relevance / eligibility filter (PROJECT_HANDOFF.md §2.2).
#
# Maps every campaign into one of:
#   CURRENTLY_ELIGIBLE | POTENTIALLY_ELIGIBLE_FUTURE | NOT_ELIGIBLE |
#   REQUIRES_VERIFICATION
#
# The official notification is ALWAYS authoritative. This engine only states
# whether, according to the extracted parameters, the candidate appears to
# satisfy / will satisfy / cannot satisfy the listed requirements. It never
# invents eligibility facts.
# =============================================================================
from __future__ import annotations

from datetime import date
from typing import Optional

from dateutil.relativedelta import relativedelta

from ..campaign import Campaign
from ..persons import (
    CURRENTLY_ELIGIBLE,
    NOT_ELIGIBLE,
    POTENTIALLY_ELIGIBLE_FUTURE,
    REQUIRES_VERIFICATION,
    Person,
)

_LEVEL_GRAD_REQUIRED = ("GRADUATE", "POST_GRADUATE", "B_TECH", "BTECH", "B.E", "B.E.", "BACHELOR")
_LEVEL_CLASS12 = "CLASS_12"


def evaluate(campaign: Campaign, person: Person, when: Optional[date] = None) -> dict:
    """Return {relevance, reasons, authoritative_source} for a campaign."""
    when = when or date.today()
    reasons: list[str] = []

    # 1. Permanent exclusion: non-Indian citizenship (handoff §2.2 NOT_ELIGIBLE).
    if not person.is_indian_citizen:
        return _result(NOT_ELIGIBLE, ["Candidate profile is not an Indian citizen."])

    # 1b. Height gate (Kumaoni Hill Area Certificate: statutory -5 cm
    # relaxation for Army Officer [152.5 cm min], Navy Officer [152 cm min],
    # IAF Ground Duty / Weapon Systems [152 cm min], ICG Asst Comdt GD
    # [152 cm min] — but NOT for Flying/Pilot [162-162.5 cm] or CAPF/Police
    # [163-165 cm] where hill_relaxation_allowed=False).
    height_verdict = _height_gate(campaign, person)
    if height_verdict is not None:
        return height_verdict

    min_level = (campaign.min_academic_level or "").upper()
    needs_btech = bool(campaign.requires_btech_cse)
    needs_graduate_any = bool(campaign.requires_graduate_any)
    needs_class12_pcm = bool(campaign.requires_class12_pcm)
    is_btech_admission_pathway = bool(campaign.admission)

    # 2. Normalize structured requirement flags.
    if is_btech_admission_pathway:
        # Cadetship pathways (NDA/TES/Navy B.Tech): Class-12 PCM + service B.Tech.
        needs_btech = False
        needs_class12_pcm = True
    else:
        if _LEVEL_CLASS12 in min_level and not needs_class12_pcm:
            needs_class12_pcm = bool(
                {"PHYSICS", "MATHEMATICS"}
                & {s.upper() for s in campaign.mandatory_subjects}
            ) or "PCM" in min_level
        if any(k in min_level for k in _LEVEL_GRAD_REQUIRED):
            if "GRADUATE" in min_level and "B_TECH" not in min_level and "BTECH" not in min_level \
                    and "B.E" not in min_level and "BACHELOR" not in min_level:
                # generic "GRADUATE" → any degree (CDS, SSC CPO)
                if not needs_btech:
                    needs_graduate_any = True
            else:
                needs_btech = True

    # 3. Decision over education gates.
    # 3a. B.Tech-specific requirement.
    if needs_btech:
        if person.currently_in_class12 or not person.has_class12:
            reason = ("Requires B.Tech CSE (candidate is at Class 12 stage, targeting "
                      "B.Tech CSE). Tracked as future target.")
            if campaign.min_percentage is not None:
                reason += f" Notified minimum: {campaign.min_percentage}%."
            return _result(POTENTIALLY_ELIGIBLE_FUTURE, [reason])
        # Past Class 12 (assumed on/des completed degree track): allow with note.
        reasons.append("B.Tech requirement — candidate is post Class 12 on CSE track.")

    # 3b. Any-graduate requirement (CDS / SSC CPO).
    elif needs_graduate_any:
        if person.currently_in_class12 or not person.has_class12:
            return _result(POTENTIALLY_ELIGIBLE_FUTURE,
                           ["Requires any Bachelor's degree; candidate is still at "
                            "Class 12 stage. Eligibility applies after graduation."])
        reasons.append("Graduate-degree requirement satisfied (post Class 12).")

    # 3c. Class 12 PCM gate.
    if needs_class12_pcm:
        if not person.has_pcm:
            return _result(NOT_ELIGIBLE,
                           ["Requires Class 12 with Physics/Chemistry/Mathematics; "
                            "profile stream is not PCM."])
        reasons.append("Class 12 PCM requirement satisfied by profile.")
        if campaign.min_percentage is not None:
            reasons.append(f"Minimum {campaign.min_percentage}% noted — candidate marks "
                           f"must be verified against the official notification.")

    # 3d. Class 12 appearing/passed gate without PCM requirement.
    if not needs_btech and not needs_graduate_any and not needs_class12_pcm \
            and _LEVEL_CLASS12 in min_level:
        if person.currently_in_class12 or person.has_class12:
            reasons.append("Class 12-level entry; candidate stage compatible.")
        else:
            return _result(POTENTIALLY_ELIGIBLE_FUTURE,
                           ["Class 12 stage not yet reached."])

    # 4. DOB age gate.
    if campaign.dob_range and (campaign.dob_range.get("start") or campaign.dob_range.get("end")):
        ok = _age_within(person.dob, campaign.dob_range, when)
        if ok is False:
            return _result(NOT_ELIGIBLE,
                           [f"Candidate DOB {person.dob.isoformat()} outside notified "
                            f"range {campaign.dob_range}."])
        if ok is None:
            return _result(REQUIRES_VERIFICATION,
                           ["DOB range partially parsed from source; confirm against "
                            "official PDF."], uncertain=True)
        reasons.append("Candidate DOB lies within the notified range.")

    # 5. No eligibility facts at all → do not guess.
    if not min_level and not needs_btech and not needs_graduate_any \
            and not needs_class12_pcm and not campaign.dob_range and not campaign.admission:
        return _result(REQUIRES_VERIFICATION,
                       ["Eligibility parameters could not be reliably extracted from "
                        "the source. Confirm against the official notification."],
                       uncertain=True)

    reasons.append("No structured disqualifier found for the candidate profile.")
    return _result(CURRENTLY_ELIGIBLE, reasons)


def _height_gate(campaign: Campaign, person: Person) -> dict | None:
    """Return a NOT_ELIGIBLE result if height fails, else None.

    Effective minimum = min_height_cm_kumaoni when the candidate is
    height-relaxed (Kumaoni/Garhwali) and the campaign allows hill
    relaxation; otherwise min_height_cm_general (with a -5 cm statutory
    fallback when only the general minimum is known and relaxation is
    allowed). No height fields -> no gate (backward compatible).
    """
    general = getattr(campaign, "min_height_cm_general", None)
    kumaoni = getattr(campaign, "min_height_cm_kumaoni", None)
    allowed = getattr(campaign, "hill_relaxation_allowed", True)
    if general is None and kumaoni is None:
        return None
    relaxed = bool(person.is_height_relaxed and allowed)
    if relaxed and kumaoni is not None:
        effective = float(kumaoni)
    elif relaxed and general is not None:
        effective = float(general) - 5.0
    elif general is not None:
        effective = float(general)
    else:
        effective = float(kumaoni)  # type: ignore[arg-type]
    height = float(getattr(person, "height_cm", 155.0))
    if height < effective:
        relax_note = (
            " (Kumaoni Hill Certificate relaxation applied)" if relaxed
            else " (no hill relaxation allowed for this entry)")
        return _result(
            NOT_ELIGIBLE,
            [f"Height {height:.1f} cm is below the effective minimum "
             f"{effective:.1f} cm{relax_note}; general minimum "
             f"{general if general is not None else '—'} cm."],
        )
    return None


def _result(verdict: str, reasons: list[str], uncertain: bool = False) -> dict:
    if uncertain and verdict != REQUIRES_VERIFICATION:
        verdict = REQUIRES_VERIFICATION
    return {
        "relevance": verdict,
        "reasons": reasons,
        "authoritative_source": "OFFICIAL NOTIFICATION",
    }


def _iso_to_date(iso: Optional[str]) -> Optional[date]:
    if not iso:
        return None
    try:
        return date.fromisoformat(iso)
    except ValueError:
        return None


def _years(to_date: date, from_date: date) -> float:
    rd = relativedelta(to_date, from_date)
    return rd.years + rd.months / 12.0 + rd.days / 365.0


def _age_within(dob: date, dob_range: dict, when: date) -> Optional[bool]:
    """True if candidate age (yrs, at `when`) fits [start, end] DOB bounds.

    Range semantics (handoff §8.1): "born not earlier than <start> and not
    later than <end>".
      - start = earliest permissible DOB → oldest candidate → upper age limit
      - end   = latest permissible DOB   → youngest candidate → lower age limit
    """
    start = _iso_to_date(dob_range.get("start"))
    end = _iso_to_date(dob_range.get("end"))
    if start is None and end is None:
        return None

    age = _years(when, dob)
    if start and age > _years(when, start):
        return False
    if end and age < _years(when, end):
        return False
    return True
