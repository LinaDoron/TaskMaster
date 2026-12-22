from datetime import datetime
import html
import logging
import traceback

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from core.alerts import alerter
from core.config import config
from core.persona import get_persona
from services.llm import LLMBillingError, parse_user_intent
from services.notion_api import (
    create_task,
    create_today_habit_page,
    get_all_pending_tasks,
    get_today_habit,
    get_today_tasks,
    update_habit_checkboxes,
    update_task_status,
)

logger = logging.getLogger(__name__)
router = Router(name="taskmaster_tasks")


@router.message(Command("start", "help"))
async def cmd_start(message: Message) -> None:
    persona = get_persona()
    await message.answer(
        persona.format_welcome(config.USER_NAME),
        parse_mode="HTML",
    )


@router.message(Command("ping"))
async def cmd_ping(message: Message) -> None:
    persona = get_persona()
    await message.answer(
        f"<b>{html.escape(persona.name)}</b> is online.\n"
        f"Persona: <code>{html.escape(config.BOT_PERSONA)}</code>\n"
        f"Model: <code>{html.escape(config.LLM_MODEL)}</code>\n"
        f"Schedule: <code>{html.escape(config.MORNING_TIME)}</code> / "
        f"<code>{html.escape(config.EVENING_TIME)}</code> "
        f"({html.escape(config.TIMEZONE)})",
        parse_mode="HTML",
    )


@router.message(Command("today"))
async def cmd_today(message: Message) -> None:
    try:
        tasks = await get_today_tasks()
        habit = await get_today_habit()
    except Exception:
        logger.exception("Error while running /today")
        await message.answer("❌ Failed to fetch today's data from Notion. Check logs/alerts.")
        return

    today_str = datetime.now(config.tz).strftime("%Y-%m-%d")
    lines = [f"📅 <b>Daily Summary ({today_str})</b>\n"]

    if habit:
        pct = habit["rate"] * 100
        note_text = html.escape(habit["note"]) if habit["note"] else "none"
        lines.append(f"🔥 <b>Habits:</b> {pct:.0f}% (note: <i>{note_text}</i>)")
    else:
        lines.append("🔥 <b>Habits:</b> today's log has not been created yet")

    if tasks:
        lines.append(f"\n📌 <b>Pending tasks due today ({len(tasks)}):</b>")
        for task in tasks:
            sev = html.escape(str(task["severity"]))
            title = html.escape(str(task["title"]))
            lines.append(f"• [<b>{sev}</b>] {title}")
    else:
        lines.append("\n📌 <b>Pending tasks due today:</b> none")

    await message.answer("\n".join(lines), parse_mode="HTML")


# Always keep this handler AFTER all Command(...) handlers!
@router.message(F.text)
async def handle_text_message(message: Message) -> None:
    if not message.text or message.bot is None:
        return

    persona = get_persona()
    await message.bot.send_chat_action(chat_id=message.chat.id, action="typing")

    try:
        pending_tasks = await get_all_pending_tasks()
        intent_data = await parse_user_intent(message.text, pending_tasks)
        action = intent_data.get("action")

        if action == "create":
            task = intent_data["task"]
            date = intent_data["date"]
            severity = intent_data["severity"]
            await create_task(task, date, severity)
            await message.reply(
                f"Task saved to Notion.\n"
                f"Task: {html.escape(task)}\n"
                f"Due date: <code>{html.escape(date)}</code>\n"
                f"Severity: <b>{html.escape(severity)}</b>",
                parse_mode="HTML",
            )

        elif action == "close":
            page_id = intent_data.get("page_id")
            if page_id:
                await update_task_status(page_id, config.NOTION_STATUS_DONE)
                await message.reply(persona.format_user_reply(persona.task_closed_reply, config.USER_NAME))
            else:
                await message.reply(
                    persona.format_user_reply(persona.task_not_found_reply, config.USER_NAME)
                )

        elif action == "create_habit_page":
            _, is_new = await create_today_habit_page()
            template = persona.habit_page_created_reply if is_new else persona.habit_page_exists_reply
            await message.reply(persona.format_user_reply(template, config.USER_NAME))

        elif action == "update_habit":
            habits = intent_data.get("habits", [])
            page_id, _ = await create_today_habit_page()
            if habits:
                await update_habit_checkboxes(page_id, habits)
                await message.reply(persona.format_habits_updated(habits), parse_mode="HTML")
            else:
                await message.reply(
                    persona.format_user_reply(persona.habit_unrecognized_reply, config.USER_NAME)
                )

        else:
            await message.reply(
                persona.format_user_reply(persona.unknown_command_reply, config.USER_NAME)
            )

    except LLMBillingError:
        await message.reply(
            "⚠️ Could not reach the LLM provider (check your API key, quota, or balance)."
        )
    except Exception as exc:
        logger.exception("Error while processing text message")
        await alerter.error(
            f"Message handling failure:\n{traceback.format_exc()}",
            key=f"handler_{type(exc).__name__}",
        )
        await message.reply(f"⚠️ Request failed ({type(exc).__name__}). Details logged.")
