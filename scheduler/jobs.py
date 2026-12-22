import html
import logging
import re
import traceback

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest

from core.alerts import alerter
from core.config import config
from core.persona import get_persona
from keyboards.inline import get_task_keyboard
from services.llm import LLMBillingError, analyze_habits, generate_morning_reminder
from services.notion_api import (
    get_today_habit,
    get_today_tasks,
    update_habit_verdict,
    update_task_log,
)

logger = logging.getLogger(__name__)
_TAG_RE = re.compile(r"<[^>]+>")


def _split_text(text: str, limit: int = 4000) -> list[str]:
    if len(text) <= limit:
        return [text]
    return [text[i : i + limit] for i in range(0, len(text), limit)]


async def _send_safe_html(bot: Bot, text: str, reply_markup=None) -> None:
    chunks = _split_text(text)
    for idx, chunk in enumerate(chunks):
        kb = reply_markup if idx == len(chunks) - 1 else None
        try:
            await bot.send_message(
                config.ADMIN_ID,
                chunk,
                reply_markup=kb,
                parse_mode="HTML",
            )
        except TelegramBadRequest:
            # Fall back to plain text if the LLM produced malformed HTML tags
            stripped = _TAG_RE.sub("", chunk)
            await bot.send_message(
                config.ADMIN_ID,
                stripped,
                reply_markup=kb,
                parse_mode=None,
            )


async def daily_habit_check(bot: Bot) -> None:
    persona = get_persona()
    try:
        habit = await get_today_habit()
        if not habit:
            await bot.send_message(
                config.ADMIN_ID,
                persona.format_user_reply(persona.missing_habit_log_reply, config.USER_NAME),
            )
            return

        verdict = await analyze_habits(habit["rate"], habit["note"])
        # Send to Telegram first so a Notion write error doesn't drop the daily review
        await _send_safe_html(
            bot,
            f"<b>Daily Habit Review ({habit['rate'] * 100:.0f}%)</b>\n\n{verdict}",
        )
        await update_habit_verdict(habit["page_id"], verdict)
    except LLMBillingError:
        await bot.send_message(
            config.ADMIN_ID,
            "⚠️ Evening habit review skipped: LLM billing or API key error.",
        )
    except Exception:
        logger.exception("daily_habit_check failed")
        await alerter.error(
            f"daily_habit_check failed:\n{traceback.format_exc()}",
            key="job_daily_habit_check",
        )


async def morning_reminders(bot: Bot) -> None:
    persona = get_persona()
    try:
        tasks = await get_today_tasks()
        if not tasks:
            await bot.send_message(
                config.ADMIN_ID,
                persona.format_user_reply(persona.no_tasks_today_reply, config.USER_NAME),
            )
            return

        for task in tasks:
            try:
                reminder = await generate_morning_reminder(task["title"], task["severity"])
                kb = get_task_keyboard(task["page_id"])
                sev_safe = html.escape(str(task["severity"]))
                await _send_safe_html(
                    bot,
                    f"<b>{sev_safe} TASK</b>\n\n{reminder}",
                    reply_markup=kb,
                )
                await update_task_log(task["page_id"], reminder)
            except LLMBillingError:
                raise
            except Exception:
                logger.exception("Failed to send morning reminder for task %s", task.get("page_id"))
                await alerter.error(
                    f"morning_reminders task failure ({task.get('page_id')}):\n{traceback.format_exc()}",
                    key="job_morning_task",
                )
    except LLMBillingError:
        await bot.send_message(
            config.ADMIN_ID,
            "⚠️ Morning reminders skipped: LLM billing or API key error.",
        )
    except Exception:
        logger.exception("morning_reminders failed")
        await alerter.error(
            f"morning_reminders failed:\n{traceback.format_exc()}",
            key="job_morning_reminders",
        )
