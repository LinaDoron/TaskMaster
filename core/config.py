from pathlib import Path
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
_TIME_RE = re.compile(r"^(\d{2}):(\d{2})$")
_PERSONA_RE = re.compile(r"^[a-zA-Z0-9_-]+$")


class Settings(BaseSettings):
    # Telegram
    TELEGRAM_TOKEN: str
    ADMIN_ID: int
    USER_NAME: str

    # Persona & Habits
    BOT_PERSONA: str = "neutral"
    HABITS_FILE: str = "habits.yaml"

    # Schedule
    TIMEZONE: str = "UTC"
    MORNING_TIME: str = "08:00"
    EVENING_TIME: str = "21:00"

    # Alerts
    ALERT_COOLDOWN_SEC: int = 300

    # Notion
    NOTION_API_KEY: str
    NOTION_HABITS_DB_ID: str
    NOTION_TASKS_DB_ID: str
    NOTION_VERSION: str = "2026-03-11"

    # Notion schema defaults (override in .env if your databases use different names)
    NOTION_HABIT_TITLE_PROP: str = "Name"
    NOTION_HABIT_DATE_PROP: str = "Date"
    NOTION_HABIT_RATE_PROP: str = "Completion Rate"
    NOTION_HABIT_NOTE_PROP: str = "Daily Note"
    NOTION_HABIT_VERDICT_PROP: str = "AI Verdict"

    NOTION_TASK_TITLE_PROP: str = "Task"
    NOTION_TASK_DATE_PROP: str = "Due Date"
    NOTION_TASK_STATUS_PROP: str = "Status"
    NOTION_TASK_SEVERITY_PROP: str = "Severity"
    NOTION_TASK_LOG_PROP: str = "AI Log"

    NOTION_STATUS_PENDING: str = "Pending"
    NOTION_STATUS_DONE: str = "Done"
    NOTION_STATUS_CANCELED: str = "Canceled"

    # LLM (OpenAI-compatible endpoint)
    LLM_API_KEY: str
    LLM_BASE_URL: str = "https://openrouter.ai/api/v1"
    LLM_MODEL: str = "deepseek/deepseek-chat"

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("TIMEZONE")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Invalid IANA timezone: {value!r}") from exc
        return value

    @field_validator("MORNING_TIME", "EVENING_TIME")
    @classmethod
    def validate_hhmm(cls, value: str) -> str:
        match = _TIME_RE.match(value.strip())
        if not match:
            raise ValueError(f"Time must use HH:MM 24-hour format, got {value!r}")
        hour, minute = int(match.group(1)), int(match.group(2))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError(f"Time out of range: {value!r}")
        return f"{hour:02d}:{minute:02d}"

    @field_validator("BOT_PERSONA")
    @classmethod
    def validate_persona_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not _PERSONA_RE.match(cleaned):
            raise ValueError(
                "BOT_PERSONA must contain only letters, digits, underscores, or hyphens"
            )
        return cleaned

    @field_validator("ALERT_COOLDOWN_SEC")
    @classmethod
    def validate_cooldown(cls, value: int) -> int:
        if value < 0:
            raise ValueError("ALERT_COOLDOWN_SEC must be >= 0")
        return value

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.TIMEZONE)

    @property
    def morning_hm(self) -> tuple[int, int]:
        hour, minute = self.MORNING_TIME.split(":")
        return int(hour), int(minute)

    @property
    def evening_hm(self) -> tuple[int, int]:
        hour, minute = self.EVENING_TIME.split(":")
        return int(hour), int(minute)


config = Settings()from pathlib import Path
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
_TIME_RE = re.compile(r"^(\d{2}):(\d{2})$")
_PERSONA_RE = re.compile(r"^[a-zA-Z0-9_-]+$")


class Settings(BaseSettings):
    # Telegram
    TELEGRAM_TOKEN: str
    ADMIN_ID: int
    USER_NAME: str

    # Persona & Habits
    BOT_PERSONA: str = "neutral"
    HABITS_FILE: str = "habits.yaml"

    # Schedule
    TIMEZONE: str = "UTC"
    MORNING_TIME: str = "08:00"
    EVENING_TIME: str = "21:00"

    # Alerts
    ALERT_COOLDOWN_SEC: int = 300

    # Notion
    NOTION_API_KEY: str
    NOTION_HABITS_DB_ID: str
    NOTION_TASKS_DB_ID: str
    NOTION_VERSION: str = "2026-03-11"

    # Notion schema defaults (override in .env if your databases use different names)
    NOTION_HABIT_TITLE_PROP: str = "Name"
    NOTION_HABIT_DATE_PROP: str = "Date"
    NOTION_HABIT_RATE_PROP: str = "Completion Rate"
    NOTION_HABIT_NOTE_PROP: str = "Daily Note"
    NOTION_HABIT_VERDICT_PROP: str = "AI Verdict"

    NOTION_TASK_TITLE_PROP: str = "Task"
    NOTION_TASK_DATE_PROP: str = "Due Date"
    NOTION_TASK_STATUS_PROP: str = "Status"
    NOTION_TASK_SEVERITY_PROP: str = "Severity"
    NOTION_TASK_LOG_PROP: str = "AI Log"

    NOTION_STATUS_PENDING: str = "Pending"
    NOTION_STATUS_DONE: str = "Done"
    NOTION_STATUS_CANCELED: str = "Canceled"

    # LLM (OpenAI-compatible endpoint)
    LLM_API_KEY: str
    LLM_BASE_URL: str = "https://openrouter.ai/api/v1"
    LLM_MODEL: str = "deepseek/deepseek-chat"

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("TIMEZONE")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Invalid IANA timezone: {value!r}") from exc
        return value

    @field_validator("MORNING_TIME", "EVENING_TIME")
    @classmethod
    def validate_hhmm(cls, value: str) -> str:
        match = _TIME_RE.match(value.strip())
        if not match:
            raise ValueError(f"Time must use HH:MM 24-hour format, got {value!r}")
        hour, minute = int(match.group(1)), int(match.group(2))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError(f"Time out of range: {value!r}")
        return f"{hour:02d}:{minute:02d}"

    @field_validator("BOT_PERSONA")
    @classmethod
    def validate_persona_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not _PERSONA_RE.match(cleaned):
            raise ValueError(
                "BOT_PERSONA must contain only letters, digits, underscores, or hyphens"
            )
        return cleaned

    @field_validator("ALERT_COOLDOWN_SEC")
    @classmethod
    def validate_cooldown(cls, value: int) -> int:
        if value < 0:
            raise ValueError("ALERT_COOLDOWN_SEC must be >= 0")
        return value

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.TIMEZONE)

    @property
    def morning_hm(self) -> tuple[int, int]:
        hour, minute = self.MORNING_TIME.split(":")
        return int(hour), int(minute)

    @property
    def evening_hm(self) -> tuple[int, int]:
        hour, minute = self.EVENING_TIME.split(":")
        return int(hour), int(minute)


config = Settings()
