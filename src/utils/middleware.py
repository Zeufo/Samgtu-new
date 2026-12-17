from contextlib import suppress
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import CallbackQuery, Message, TelegramObject, Update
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


class FileSizeMiddleware(BaseMiddleware):
    """Не пропускает документы больше заданного размера."""

    def __init__(self, max_size: int = 50 * 1024 * 1024) -> None:
        self.max_size = max_size

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        message = event.message if isinstance(event, Update) else event
        document = getattr(message, "document", None)

        if document is not None and document.file_size and document.file_size > self.max_size:
            if isinstance(message, Message):
                await message.reply(
                    f"Файл слишком большой. Максимум — {self.max_size // (1024 * 1024)} МБ."
                )
            return None

        return await handler(event, data)


class InaccessibleMessageMiddleware(BaseMiddleware):
    """Не даёт упасть хендлерам callback'ов на удалённой/недоступной карточке."""

    _NOT_MODIFIED = "message is not modified"
    _GONE = (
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
        if isinstance(event, CallbackQuery) and not isinstance(event.message, Message):
            await self._drop(event, data.get("state"))
            return None

        try:
            return await handler(event, data)
        except TelegramBadRequest as e:
            if self._NOT_MODIFIED in e.message:
                return None
            if not any(reason in e.message for reason in self._GONE):
                raise
            await self._drop(event, data.get("state"))
            return None

    @staticmethod
    async def _drop(event: TelegramObject, state: Any) -> None:
        if state is not None:
            with suppress(Exception):
                await state.clear()
        if isinstance(event, CallbackQuery):
            with suppress(TelegramAPIError):
                await event.answer("Сообщение устарело или удалено", show_alert=True)
