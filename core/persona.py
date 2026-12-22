from functools import lru_cache
import html
from pathlib import Path

from pydantic import BaseModel, Field
import yaml

from core.config import BASE_DIR, config

PERSONAS_DIR = (BASE_DIR / "personas").resolve()


class Persona(BaseModel):
    name: str = Field(min_length=1)
    description: str = ""

    welcome_message: str
    unauthorized_reply: str
    unknown_command_reply: str
    habit_page_created_reply: str
    habit_page_exists_reply: str
    habits_updated_reply: str
    habit_unrecognized_reply: str
    task_closed_reply: str
    task_not_found_reply: str
    no_tasks_today_reply: str
    missing_habit_log_reply: str

    habit_review_prompt: str
    morning_reminder_prompt: str

    def format_welcome(self, user_name: str) -> str:
        return self.welcome_message.strip().format(
            user_name=html.escape(user_name),
            bot_name=html.escape(self.name),
        )

    def format_user_reply(self, template: str, user_name: str) -> str:
        return template.strip().format(user_name=user_name)

    def format_habits_updated(self, habit_names: list[str]) -> str:
        return self.habits_updated_reply.strip().format(
            habits=html.escape(", ".join(habit_names)),
        )


def _persona_path(persona_name: str) -> Path:
    path = (PERSONAS_DIR / f"{persona_name}.yaml").resolve()
    try:
        path.relative_to(PERSONAS_DIR)
    except ValueError as exc:
        raise ValueError(f"Invalid persona path: {persona_name!r}") from exc
    if not path.is_file():
        available = sorted(p.stem for p in PERSONAS_DIR.glob("*.yaml"))
        raise FileNotFoundError(
            f"Persona {persona_name!r} not found in {PERSONAS_DIR}. "
            f"Available: {', '.join(available) or 'none'}"
        )
    return path


@lru_cache(maxsize=1)
def get_persona() -> Persona:
    path = _persona_path(config.BOT_PERSONA)
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Persona file {path.name} must contain a YAML mapping")
    return Persona.model_validate(data)
