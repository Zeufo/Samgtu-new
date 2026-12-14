from contextlib import suppress
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import CallbackQuery, TelegramObject, Update
from cachetools import TTLCache


class AlchemyMiddleware(BaseMiddleware):
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def __call__(self, handler, event, data):
        async with self.session_factory() as session:
            data["session"] = session
            return await handler(event, data)


class AntiSpamMiddleware(BaseMiddleware):
    def __init__(self, time_limit: int | float = 0.2):
        self.cache = TTLCache(maxsize=1000, ttl=time_limit)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:

        if isinstance(event, Update):
            inner = (
                event.message or event.edited_message or event.callback_query or event.inline_query
            )
        else:
            inner = event

        user = getattr(inner, "from_user", None) if inner else None
        if not user:
            return await handler(event, data)

        user_id = user.id

        if user_id in self.cache:
            return

        self.cache[user_id] = True
        return await handler(event, data)


class InaccessibleMessageMiddleware(BaseMiddleware):
    """Глушит ошибки редактирования карточки, которую удалили или нельзя менять."""

    _IGNORED = (
        "message is not modified",
        "message to edit not found",
        "message can't be edited",
        "message is too old",
    )

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except TelegramBadRequest as e:
            if not any(reason in e.message for reason in self._IGNORED):
                raise
            if isinstance(event, CallbackQuery):
                with suppress(TelegramAPIError):
                    await event.answer("Сообщение устарело или удалено", show_alert=True)
            return None
