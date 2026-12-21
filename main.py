import asyncio
import logging
import sys
import traceback
from zoneinfo import ZoneInfo

from aiogram import Bot, Dispatcher
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from core.config import config
from core.smoke import smoke
from handlers import callbacks, tasks
from middlewares.auth import AuthMiddleware
from scheduler.jobs import daily_habit_check, morning_reminders
from services.notion_api import close_notion_client


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
    )


async def run_bot() -> None:
    setup_logging()
    logger = logging.getLogger(__name__)

    bot = Bot(token=config.TELEGRAM_TOKEN)
    dp = Dispatcher()

    auth_mw = AuthMiddleware()
    dp.message.middleware(auth_mw)
    dp.callback_query.middleware(auth_mw)

    dp.include_router(callbacks.router)
    dp.include_router(tasks.router)  # tasks всегда последним, там ловится любой текст

    msk_tz = ZoneInfo("Europe/Moscow")
    scheduler = AsyncIOScheduler(
        timezone=msk_tz,
        job_defaults={
            "misfire_grace_time": 300,
            "coalesce": True,
            "max_instances": 1,
        },
    )

    # 08:00 Утренние задачи
    scheduler.add_job(morning_reminders, CronTrigger(hour=8, minute=0), kwargs={"bot": bot})
    # 21:00 Вечерний чек привычек
    scheduler.add_job(daily_habit_check, CronTrigger(hour=21, minute=0), kwargs={"bot": bot})

    scheduler.start()
    hb_task = asyncio.create_task(smoke.heartbeat_loop(interval_sec=300), name="heartbeat")

    try:
        try:
            await bot.send_message(
                chat_id=config.ADMIN_ID,
                text="Bot активирован. Корпус готов к контролю.",
            )
        except Exception as e:
            logger.warning("Не удалось отправить стартовое сообщение: %s", e)
            await smoke.awarning(f"Bot стартовал, но не смог отправить приветствие: {e}")

        logger.info("Би-Хан запущен. LLM: %s (%s)", config.LLM_MODEL, config.LLM_BASE_URL)
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        hb_task.cancel()
        await asyncio.gather(hb_task, return_exceptions=True)
        scheduler.shutdown(wait=False)
        await close_notion_client()
        await bot.session.close()
        logger.info("Bot корректно остановлен.")


def main() -> None:
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        pass
    except Exception:
        smoke.critical(f"Аварийное падение Bot:\n{traceback.format_exc()}")
        raise


if __name__ == "__main__":
    main()
