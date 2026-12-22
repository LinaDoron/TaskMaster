import html
import logging
import time

from aiogram import Bot

from core.config import config

logger = logging.getLogger(__name__)
_MAX_TRACKED_KEYS = 500
_MAX_ALERT_CHARS = 3500


class AdminAlerter:
    """Logs errors via standard logging and sends throttled Telegram alerts to ADMIN_ID."""

    def __init__(self, admin_id: int, cooldown_sec: int = 300) -> None:
        self._admin_id = admin_id
        self._cooldown_sec = float(cooldown_sec)
        self._bot: Bot | None = None
        self._last_sent: dict[tuple[str, str], float] = {}

    def attach_bot(self, bot: Bot) -> None:
        self._bot = bot

    def detach_bot(self) -> None:
        self._bot = None

    def _should_send(self, level: str, key: str) -> bool:
        if self._cooldown_sec <= 0:
            return True

        now = time.monotonic()
        cache_key = (level, key)
        last = self._last_sent.get(cache_key)
        if last is not None and (now - last) < self._cooldown_sec:
            return False

        if len(self._last_sent) >= _MAX_TRACKED_KEYS:
            cutoff = now - self._cooldown_sec
            self._last_sent = {k: ts for k, ts in self._last_sent.items() if ts >= cutoff}
            if len(self._last_sent) >= _MAX_TRACKED_KEYS:
                self._last_sent.clear()

        self._last_sent[cache_key] = now
        return True

    async def notify(self, message: str, *, level: str = "ERROR", key: str | None = None) -> None:
        level_upper = level.upper()
        log_fn = {
            "WARNING": logger.warning,
            "ERROR": logger.error,
            "CRITICAL": logger.critical,
        }.get(level_upper, logger.error)
        log_fn("[%s] %s", level_upper, message)

        if self._bot is None:
            return

        dedupe_key = key or message[:120]
        if not self._should_send(level_upper, dedupe_key):
            logger.debug("Alert throttled (%s:%s)", level_upper, dedupe_key)
            return

        preview = message[:_MAX_ALERT_CHARS]
        if len(message) > _MAX_ALERT_CHARS:
            preview += "\n... [truncated]"

        icon = "🚨" if level_upper == "CRITICAL" else "⚠️"
        text = f"{icon} <b>[{html.escape(level_upper)}]</b>\n<pre>{html.escape(preview)}</pre>"
        try:
            await self._bot.send_message(
                chat_id=self._admin_id,
                text=text,
                parse_mode="HTML",
            )
        except Exception:
            logger.warning("Failed to deliver Telegram alert to ADMIN_ID", exc_info=True)

    async def error(self, message: str, *, key: str | None = None) -> None:
        await self.notify(message, level="ERROR", key=key)

    async def critical(self, message: str, *, key: str | None = None) -> None:
        await self.notify(message, level="CRITICAL", key=key)


alerter = AdminAlerter(
    admin_id=config.ADMIN_ID,
    cooldown_sec=config.ALERT_COOLDOWN_SEC,
)
