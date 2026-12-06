# =============================================================================
# Indian Defence Exam & Career Intelligence System — Configuration
# Per PROJECT_HANDOFF.md §12. All secrets come from environment variables via
# pydantic-settings. Never hard-code or commit credentials.
# =============================================================================
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import (
    BaseSettings,
    EnvSettingsSource,
    SettingsConfigDict,
)

# Repository root = parent of src/
REPO_ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = REPO_ROOT / "state"
DATA_DIR = REPO_ROOT / "data"
LOGS_DIR = REPO_ROOT / "logs"
STATE_DIR_OVERRIDE: Path | None = None


def get_state_dir() -> Path:
    """Resolve the state directory (tests may point it at a tmp dir)."""
    return STATE_DIR_OVERRIDE or STATE_DIR


def parse_allowed_exam_ids(v: object) -> list[str]:
    """Parse ALLOWED_ALERT_EXAM_IDS: JSON list, comma-separated string,
    single id, or ALL.

    Format garbage (null/None/empty/non-list JSON/single-quoted lists) is
    treated as unset → default Focus Mode gate ``["EXAM-01"]`` so a bad
    repo secret cannot crash CI. Unknown exam ids (e.g. EXAM-99) still
    raise ValueError (fail loudly, no silent expansion of the alert set).
    """
    default = ["EXAM-01"]
    if v is None:
        return default
    if isinstance(v, (list, tuple)):
        items = [str(x).strip().upper() for x in v
                 if x is not None and str(x).strip()]
    elif isinstance(v, str):
        s = v.strip()
        if not s:
            return default
        # YAML/JSON null-ish literals mean "unset", not an exam id.
        if s.lower() in {"null", "none", "nan", "undefined", "~"}:
            return default
        if s.upper() == "ALL":
            return ["ALL"]
        # Strip one layer of wrapping quotes ("ALL" / 'ALL').
        if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
            s = s[1:-1].strip()
            if not s or s.lower() in {"null", "none"}:
                return default
            if s.upper() == "ALL":
                return ["ALL"]
        if s.startswith(("[", "{")):
            try:
                parsed = json.loads(s)
            except Exception:
                # Single-quoted Python list etc. — pull EXAM-xx / ALL tokens.
                import re as _re
                found = _re.findall(r"EXAM-\d+|ALL", s, flags=_re.I)
                if not found:
                    return default
                items = [x.upper() for x in found]
            else:
                if not isinstance(parsed, list):
                    # JSON null / object / number — not a list of exam ids.
                    return default
                items = [str(x).strip().upper() for x in parsed
                         if x is not None and str(x).strip()]
        else:
            # Bare non-id tokens like {} never reach here (handled above);
            # reject pure punctuation garbage instead of treating it as an id.
            if not any(ch.isalnum() for ch in s):
                return default
            items = [p.strip().upper() for p in s.split(",") if p.strip()]
    else:
        # Unexpected type from env — never crash the monitor on config shape.
        return default
    if not items:
        return default
    valid = {f"EXAM-0{i}" for i in range(1, 7)} | {"ALL"}
    for item in items:
        if item not in valid:
            raise ValueError(
                f"Unknown exam id in ALLOWED_ALERT_EXAM_IDS: {item!r} "
                f"(expected one of {sorted(valid)})")
    return items


class _LenientEnvSettingsSource(EnvSettingsSource):
    """Env source that does NOT JSON-decode ``allowed_alert_exam_ids``.

    pydantic-settings 2.5.x JSON-decodes complex fields (``list[str]``)
    before field validators run — so env values like ``ALL``, bare
    ``EXAM-01``, or ``""`` raised ``SettingsError`` (CI exit 1). Raw
    strings are handed to ``parse_allowed_exam_ids`` instead.
    """

    def prepare_field_value(self, field_name: str, field: Any,
                            value: Any, value_is_complex: bool) -> Any:
        if field_name == "allowed_alert_exam_ids":
            return value
        return super().prepare_field_value(
            field_name, field, value, value_is_complex)


class Settings(BaseSettings):
    """Runtime configuration. Secrets are populated only from env / .env."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings,
                                   env_settings, dotenv_settings,
                                   file_secret_settings):
        return (
            init_settings,
            _LenientEnvSettingsSource(settings_cls),
            dotenv_settings,
            file_secret_settings,
        )

    # ---- Notification configuration (Telegram requires BOT_TOKEN + CHAT_ID) ----
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None

    # ---- Execution profile ----
    app_env: str = "development"  # "production" (GitHub Actions) | "development"
    log_level: str = "INFO"  # DEBUG | INFO | WARNING | ERROR
    headless_browser: bool = True

    # ---- Candidate profile overrides (exact verified profile) ----
    # DOB 23 Sep 2010 | Class 12 PCM+CS (Lucknow) -> 4-yr B.Tech CSE (2027-2031)
    # | General Male | 155 cm Kumaoni Hill Cert. Strictly NO M.Tech / Ph.D.
    user_dob: str = "2010-09-23"  # YYYY-MM-DD
    user_gender: str = "MALE"
    user_category: str = "GENERAL"  # UR
    user_nationality: str = "INDIAN"
    user_state_domicile: str = "UTTARAKHAND"
    user_current_city_state: str = "LUCKNOW_UP"  # schooling city/state
    user_board_exam_finish_date: str = "2027-03-31"  # CBSE Class 12 boards end
    user_regional_tribe: str = "KUMAONI"  # triggers statutory height relaxation
    user_height_cm: float = 155.0
    user_current_edu: str = "CLASS_12_ONGOING"
    user_stream: str = "PCM_CS"
    user_target_degree: str = "B_TECH_CSE"

    # ---- JEE-Main-Only Focus Mode (silence until 07 April 2027) ----
    # Only EXAM-01 (NTA JEE Main) may alert right now. After Boards, set
    # ALLOWED_ALERT_EXAM_IDS='["ALL"]' (or ["EXAM-01",...,"EXAM-06"]) to
    # unlock all 6 locked exams with a one-line env change.
    allowed_alert_exam_ids: list[str] = Field(
        default_factory=lambda: ["EXAM-01"])
    # When True and --force-alert is NOT passed, Pipeline.run() must NOT
    # send any Telegram message if len(alerts) == 0 (no daily digest spam).
    dispatch_only_when_alerts: bool = True

    # ---- Optional relay/proxy for geo-fenced .gov.in portals (NTA etc.) ----
    # Plug in a Cloudflare Worker / Indian proxy with zero code changes.
    # Empty string (GitHub Actions sets missing secrets to "") → None.
    http_proxy_url: str | None = None
    nta_relay_url: str | None = None

    @field_validator("http_proxy_url", "nta_relay_url", mode="before")
    @classmethod
    def _empty_proxy_to_none(cls, v: object) -> object:
        if isinstance(v, str) and v.strip() == "":
            return None
        return v

    # ---- Storage ----
    use_sqlite_mirror: bool = True
    sqlite_db_path: str = "data/defence_history.db"

    # ---- Network politeness (handoff §17) ----
    max_concurrency: int = 3
    request_timeout_seconds: float = 30.0
    min_delay_between_domain_requests: float = 2.0
    max_delay_between_domain_requests: float = 4.5
    max_retries: int = 3
    retry_backoff_seconds: float = 2.0

    # ---- Deadline thresholds in days (handoff §7 STAGE 4: T-7, T-3, T-1, T-0) ----
    # T-0 included so APPLICATION_START (opening day) and APPLICATION_END
    # (last day) fire P0 alerts on the day itself.
    deadline_thresholds: list[int] = Field(default_factory=lambda: [7, 3, 1, 0])

    # ---- Telegram ----
    telegram_max_message_chars: int = 4000
    telegram_timeout_seconds: float = 30.0

    # ---- Optional AI post-processing (off by default, never a single point of failure) ----
    ai_enabled: bool = False
    ai_provider: str = "none"

    @field_validator("telegram_bot_token", "telegram_chat_id", mode="before")
    @classmethod
    def _strip_empties(cls, v: object) -> object:
        if isinstance(v, str) and v.strip() == "":
            return None
        return v

    @field_validator("allowed_alert_exam_ids", mode="before")
    @classmethod
    def _parse_allowed_exam_ids(cls, v: object) -> object:
        return parse_allowed_exam_ids(v)

    @property
    def telegram_configured(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)

    @property
    def telegram_api_base(self) -> str:
        token = self.telegram_bot_token or ""
        return f"https://api.telegram.org/bot{token}"


# Singleton (constructed lazily allowing env override in tests via get_settings).
_settings_singleton: Settings | None = None


def get_settings() -> Settings:
    global _settings_singleton
    if _settings_singleton is None:
        _settings_singleton = Settings()
    return _settings_singleton
