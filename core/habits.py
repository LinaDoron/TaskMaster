from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
import yaml

from core.config import BASE_DIR, config


class HabitItem(BaseModel):
    name: str = Field(min_length=1)
    hint: str = ""


def _resolve_habits_path(filename: str) -> Path:
    path = (BASE_DIR / filename).resolve()
    try:
        path.relative_to(BASE_DIR.resolve())
    except ValueError as exc:
        raise ValueError(f"HABITS_FILE must stay inside the project directory: {filename}") from exc
    if not path.is_file():
        raise FileNotFoundError(f"Habits config file not found: {path}")
    return path


def _parse_habits_data(raw: Any) -> tuple[HabitItem, ...]:
    if not isinstance(raw, dict) or not isinstance(raw.get("habits"), list):
        raise ValueError("habits.yaml must contain a top-level 'habits' list")

    items: list[HabitItem] = []
    seen_lower: set[str] = set()

    for entry in raw["habits"]:
        if isinstance(entry, str):
            item = HabitItem(name=entry.strip())
        elif isinstance(entry, dict):
            item = HabitItem(
                name=str(entry.get("name") or "").strip(),
                hint=str(entry.get("hint") or "").strip(),
            )
        else:
            raise ValueError(f"Invalid habit entry in habits.yaml: {entry!r}")

        if not item.name:
            raise ValueError("Habit names in habits.yaml cannot be empty")
        key = item.name.lower()
        if key in seen_lower:
            continue
        seen_lower.add(key)
        items.append(item)

    if not items:
        raise ValueError("habits.yaml must define at least one habit")
    return tuple(items)


@lru_cache(maxsize=1)
def get_habits() -> tuple[HabitItem, ...]:
    path = _resolve_habits_path(config.HABITS_FILE)
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return _parse_habits_data(data)


def get_habit_lookup() -> dict[str, str]:
    """Maps lowercase habit names to exact Notion column names."""
    return {item.name.lower(): item.name for item in get_habits()}
