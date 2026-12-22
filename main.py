import asyncio
import html
import logging
import sys

from aiogram import Bot, Dispatcher
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from core.alerts import alerter
from core.config import config
from core.habits import get_habits
from core.persona import get_persona
from handlers import callbacks, tasks
from middlewares.auth import AuthMiddleware
from scheduler.jobs import daily_habit_check, morning_reminders
from services.llm import close_llm_client
from services.notion_api import close_notion_client


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


async def run_bot() -> None:
    setup_logging()
    logger = logging.getLogger(__name__)

    # Fail fast if persona or habits YAML is missing or invalid
    persona = get_persona()
    habits = get_habits()

    bot = Bot(token=config.TELEGRAM_TOKEN)
    alerter.attach_bot(bot)

    dp = Dispatcher()
    auth_mw = AuthMiddleware()
    dp.message.middleware(auth_mw)
    dp.callback_query.middleware(auth_mw)

    dp.include_router(callbacks.router)
    dp.include_router(tasks.router)  # Must remain last (catches any text message)

    morning_hour, morning_minute = config.morning_hm
    evening_hour, evening_minute = config.evening_hm

    scheduler = AsyncIOScheduler(
        timezone=config.tz,
        job_defaults={
            "misfire_grace_time": 300,
            "coalesce": True,
            "max_instances": 1,
        },
    )
    scheduler.add_job(
        morning_reminders,
        CronTrigger(hour=morning_hour, minute=morning_minute, timezone=config.tz),
        kwargs={"bot": bot},
    )
    scheduler.add_job(
        daily_habit_check,
        CronTrigger(hour=evening_hour, minute=evening_minute, timezone=config.tz),
        kwargs={"bot": bot},
    )
    scheduler.start()

    try:
        try:
            await bot.send_message(
                chat_id=config.ADMIN_ID,
                text=(
                    f"<b>{html.escape(persona.name)}</b> is online.\n"
                    f"Schedule: {config.MORNING_TIME} / {config.EVENING_TIME} "
                    f"({html.escape(config.TIMEZONE)}) | Habits: {len(habits)}"
                ),
                parse_mode="HTML",
            )
        except Exception as exc:
            logger.warning("Failed to send startup message: %s", exc)

        logger.info(
            "Taskmaster started | persona=%s | habits=%d | llm=%s (%s) | tz=%s | schedule=%s/%s",
            config.BOT_PERSONA,
            len(habits),
            config.LLM_MODEL,
            config.LLM_BASE_URL,
            config.TIMEZONE,
            config.MORNING_TIME,
            config.EVENING_TIME,
        )
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown(wait=False)
        await close_notion_client()
        await close_llm_client()
        alerter.detach_bot()
        await bot.session.close()
        logger.info("Taskmaster stopped cleanly.")


def main() -> None:
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        pass
    except Exception:
        logging.getLogger(__name__).critical("Fatal crash in Taskmaster", exc_info=True)
        raise


if __name__ == "__main__":
    main()
