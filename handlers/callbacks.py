import html
import logging
import traceback

from aiogram import Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, Message

from core.alerts import alerter
from core.config import config
from keyboards.inline import TaskCallback
from services.notion_api import update_task_status

logger = logging.getLogger(__name__)
router = Router(name="taskmaster_callbacks")


@router.callback_query(TaskCallback.filter())
async def handle_task_callback(query: CallbackQuery, callback_data: TaskCallback) -> None:
    if callback_data.action not in ("done", "cancel"):
        await query.answer("Unknown action.", show_alert=True)
        return

    page_id = callback_data.page_id
    if callback_data.action == "done":
        status = config.NOTION_STATUS_DONE
        action_label = "done"
    else:
        status = config.NOTION_STATUS_CANCELED
        action_label = "canceled"

    try:
        await update_task_status(page_id, status)
    except Exception:
        logger.exception("Failed to update task status in Notion")
        await alerter.error(
            f"Callback task update failed:\n{traceback.format_exc()}",
            key="callback_update_error",
        )
        await query.answer("❌ Failed to update status in Notion.", show_alert=True)
        return

    if isinstance(query.message, Message):
        suffix_html = f"\n\n<i>[Status updated: {action_label}]</i>"
        base_html = query.message.html_text or html.escape(query.message.text or "")
        if len(base_html) + len(suffix_html) > 4096:
            base_html = base_html[: 4096 - len(suffix_html) - 3] + "..."
        updated_html = f"{base_html}{suffix_html}"
        try:
            await query.message.edit_text(updated_html, parse_mode="HTML", reply_markup=None)
        except TelegramBadRequest:
            try:
                suffix_plain = f"\n\n[Status updated: {action_label}]"
                plain_base = query.message.text or ""
                if len(plain_base) + len(suffix_plain) > 4096:
                    plain_base = plain_base[: 4096 - len(suffix_plain) - 3] + "..."
                await query.message.edit_text(
                    f"{plain_base}{suffix_plain}",
                    parse_mode=None,
                    reply_markup=None,
                )
            except TelegramBadRequest:
                pass

    await query.answer(f"Task marked as {action_label}!")
