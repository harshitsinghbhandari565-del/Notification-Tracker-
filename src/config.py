# =============================================================================
# Indian Defence Exam & Career Intelligence System — Configuration
# Per PROJECT_HANDOFF.md §12. All secrets come from environment variables via
# pydantic-settings. Never hard-code or commit credentials.
# =============================================================================
from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repository root = parent of src/
REPO_ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = REPO_ROOT / "state"
DATA_DIR = REPO_ROOT / "data"
LOGS_DIR = REPO_ROOT / "logs"
STATE_DIR_OVERRIDE: Path | None = None


def get_state_dir() -> Path:
    """Resolve the state directory (tests may point it at a tmp dir)."""
    return STATE_DIR_OVERRIDE or STATE_DIR


class Settings(BaseSettings):
    """Runtime configuration. Secrets are populated only from env / .env."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # ---- Notification configuration (Telegram requires BOT_TOKEN + CHAT_ID) ----
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None

    # ---- Execution profile ----
    app_env: str = "development"  # "production" (GitHub Actions) | "development"
    log_level: str = "INFO"  # DEBUG | INFO | WARNING | ERROR
    headless_browser: bool = True

    # ---- Candidate profile overrides (defaults set to handoff §2.1 spec) ----
    user_dob: str = "2010-07-01"  # YYYY-MM-DD
    user_gender: str = "MALE"
    user_nationality: str = "INDIAN"
    user_state_domicile: str = "UTTARAKHAND"
    user_regional_tribe: str = "KUMAONI"  # triggers statutory height relaxation
    user_current_edu: str = "CLASS_12_ONGOING"
    user_stream: str = "PCM_CS"
    user_target_degree: str = "B_TECH_CSE"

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

    # ---- Deadline thresholds in days (handoff §7 STAGE 4: T-7, T-3, T-1) ----
    deadline_thresholds: list[int] = Field(default_factory=lambda: [7, 3, 1])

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
