from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


class TaskCallback(CallbackData, prefix="t"):
    action: str   # "done" or "cancel"
    page_id: str  # Notion page UUID without hyphens (32 chars; fits 64-byte limit)


def get_task_keyboard(page_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    short_id = page_id.replace("-", "")
    builder.button(
        text="✅ Done",
        callback_data=TaskCallback(action="done", page_id=short_id).pack(),
    )
    builder.button(
        text="❌ Cancel",
        callback_data=TaskCallback(action="cancel", page_id=short_id).pack(),
    )
    return builder.as_markup()
