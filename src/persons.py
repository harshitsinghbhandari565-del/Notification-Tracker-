# =============================================================================
# Candidate profile model & relevance matrix (PROJECT_HANDOFF.md §2).
# The user profile is data-driven (configurable via settings/CLI), never
# hard-coded inside business logic.
# =============================================================================
from __future__ import annotations

from datetime import date

from dateutil.relativedelta import relativedelta

# Handoff §2.2 relevance tiers
CURRENTLY_ELIGIBLE = "CURRENTLY_ELIGIBLE"
POTENTIALLY_ELIGIBLE_FUTURE = "POTENTIALLY_ELIGIBLE_FUTURE"
NOT_ELIGIBLE = "NOT_ELIGIBLE"
REQUIRES_VERIFICATION = "REQUIRES_VERIFICATION"

# Career categories (handoff "Career Category Classification" + §3.1 universe).
# Extensible: new categories simply get added here and mapped in sources.py.
CATEGORY_OFFICER = "OFFICER"
CATEGORY_AGNIVEER = "AGNIVEER_SERVICE"
CATEGORY_CIVILIAN_DEFENCE = "CIVILIAN_DEFENCE"
CATEGORY_DRDO_RESEARCH = "DRDO_RESEARCH"
CATEGORY_CAPF_SECURITY = "CAPF_SECURITY"
CATEGORY_INTEL_SECURITY = "INTELLIGENCE_SECURITY"
CATEGORY_TECHNICAL_IT_CYBER = "TECHNICAL_IT_CYBER"
CATEGORY_TESTING_AGENCY = "TESTING_AGENCY"
CATEGORY_OTHER = "OTHER"

# Standardized streams / education stages used by the rule engine (handoff §8.1)
STREAM_PCM = {"PHYSICS", "CHEMISTRY", "MATHEMATICS"}
STREAM_CS = {"COMPUTER_SCIENCE", "COMPUTER SC", "INFORMATICS"}
BTECH_KEYS = {
    "B.TECH", "BTECH", "B TECH", "B.E", "B.E.", "BE", "ENGINEERING",
    "COMPUTER SCIENCE", "CSE", "INFORMATION TECHNOLOGY", "IT",
}
CLASS12_KEYS = {
    "10+2", "10 + 2", "12TH", "CLASS 12", "CLASS XII", "INTERMEDIATE",
    "12 CLASS", "APP+2", "APPEARING", "PASSED",
}


class Person:
    """Immutable candidate profile snapshot used by the relevance engine."""

    def __init__(
        self,
        dob: str | date,
        gender: str = "MALE",
        nationality: str = "INDIAN",
        state_domicile: str = "UTTARAKHAND",
        regional_tribe: str = "KUMAONI",
        current_edu: str = "CLASS_12_ONGOING",
        stream: str = "PCM_CS",
        target_degree: str = "B_TECH_CSE",
        target_degree_year: int | None = None,
        height_cm: float = 155.0,
        category: str = "GENERAL",
        current_city_state: str = "LUCKNOW_UP",
        board_exam_finish_date: str = "2027-03-31",
    ) -> None:
        self.dob = date.fromisoformat(dob) if isinstance(dob, str) else dob
        self.gender = gender.upper()
        self.nationality = nationality.upper()
        self.state_domicile = state_domicile.upper()
        self.regional_tribe = regional_tribe.upper()
        self.current_edu = current_edu.upper()
        self.stream = stream.upper()
        self.target_degree = target_degree.upper()
        # Earliest year the candidate is expected to hold the target degree.
        self.target_degree_year = target_degree_year
        self.height_cm = float(height_cm)
        self.category = category.upper()
        self.current_city_state = current_city_state.upper()
        self.board_exam_finish_date = board_exam_finish_date

    @classmethod
    def from_settings(cls, settings) -> "Person":
        return cls(
            dob=settings.user_dob,
            gender=settings.user_gender,
            nationality=settings.user_nationality,
            state_domicile=settings.user_state_domicile,
            regional_tribe=settings.user_regional_tribe,
            current_edu=settings.user_current_edu,
            stream=settings.user_stream,
            target_degree=settings.user_target_degree,
            height_cm=getattr(settings, "user_height_cm", 155.0),
            category=getattr(settings, "user_category", "GENERAL"),
            current_city_state=getattr(settings, "user_current_city_state",
                                       "LUCKNOW_UP"),
            board_exam_finish_date=getattr(
                settings, "user_board_exam_finish_date", "2027-03-31"),
        )

    # -- computed helpers -----------------------------------------------------
    def age_on(self, on_date: date | None = None) -> float:
        """Age in (fractional) years on a given date."""
        rd = relativedelta(on_date or date.today(), self.dob)
        return rd.years + rd.months / 12.0 + rd.days / 365.0

    @property
    def has_class12(self) -> bool:
        """True if Class 12 is complete (i.e. not currently ongoing)."""
        return "ONGOING" not in self.current_edu

    @property
    def currently_in_class12(self) -> bool:
        return "CLASS_12" in self.current_edu

    @property
    def streams(self) -> set[str]:
        return {s.strip() for s in self.stream.split("_") if s.strip()}

    @property
    def has_pcm(self) -> bool:
        # "PCM" token (or expanded subject tokens) ⇒ Physics-Chemistry-Maths
        return "PCM" in self.stream or bool(self.streams & STREAM_PCM)

    @property
    def has_cs(self) -> bool:
        return "CS" in self.streams or any(
            k in self.stream for k in ("COMPUTER", "INFORMATICS")
        )

    @property
    def is_indian_citizen(self) -> bool:
        return self.nationality == "INDIAN"

    @property
    def is_height_relaxed(self) -> bool:
        """Kumaoni/Garhwali (Uttarakhand) domicile → statutory height relaxation."""
        return self.regional_tribe in {"KUMAONI", "GARHWALI"} or \
            self.state_domicile == "UTTARAKHAND"

    @property
    def is_btech_cse_target(self) -> bool:
        return self.target_degree == "B_TECH_CSE"


# Height-relaxation baselines used for candidate-specific messaging (handoff §2.1).
HEIGHT_BASELINES = {
    "ARMY_SOLDIER_STANDARD": 170,
    "ARMY_SOLDIER_RELAXED": 163,
    "CAPF_SI_GD_STANDARD": 170,
    "CAPF_SI_GD_RELAXED": 165,
}


def domicile_height_relaxation(person: Person, category: str) -> dict | None:
    """Return the height-relaxation fact for a candidate's category, or None."""
    if not person.is_height_relaxed:
        return None
    if category in {CATEGORY_AGNIVEER, CATEGORY_OFFICER}:
        return {"standard_cm": HEIGHT_BASELINES["ARMY_SOLDIER_STANDARD"],
                "relaxed_cm": HEIGHT_BASELINES["ARMY_SOLDIER_RELAXED"]}
    if category in {CATEGORY_CAPF_SECURITY, CATEGORY_INTEL_SECURITY}:
        return {"standard_cm": HEIGHT_BASELINES["CAPF_SI_GD_STANDARD"],
                "relaxed_cm": HEIGHT_BASELINES["CAPF_SI_GD_RELAXED"]}
    return None
