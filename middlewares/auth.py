import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message

from core.config import config
from core.persona import get_persona

_STRANGER_COOLDOWN_SEC = 3600.0
_MAX_STRANGER_CACHE = 1000


class AuthMiddleware(BaseMiddleware):
    """Restricts access to ADMIN_ID and rate-limits replies to unknown users."""

    def __init__(self) -> None:
        self._stranger_last_reply: dict[int, float] = {}

    def _can_reply_stranger(self, user_id: int) -> bool:
        now = time.monotonic()
        last = self._stranger_last_reply.get(user_id)
        if last is not None and (now - last) < _STRANGER_COOLDOWN_SEC:
            return False

        # Prevent unbounded memory growth from spam across many accounts
        if len(self._stranger_last_reply) >= _MAX_STRANGER_CACHE:
            cutoff = now - _STRANGER_COOLDOWN_SEC
            self._stranger_last_reply = {
                uid: ts for uid, ts in self._stranger_last_reply.items() if ts >= cutoff
            }
            if len(self._stranger_last_reply) >= _MAX_STRANGER_CACHE:
                self._stranger_last_reply.clear()

        self._stranger_last_reply[user_id] = now
        return True

    async def __call__(
        self,
        handler: Callable[[Message | CallbackQuery, dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: dict[str, Any],
    ) -> Any:
        if event.from_user is None:
            return None

        user_id = event.from_user.id
        if user_id != config.ADMIN_ID:
            persona = get_persona()
            if isinstance(event, Message) and self._can_reply_stranger(user_id):
                await event.answer(persona.unauthorized_reply)
            elif isinstance(event, CallbackQuery):
                await event.answer("Access denied.", show_alert=True)
            return None

        return await handler(event, data)
