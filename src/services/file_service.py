import typing
from datetime import datetime

from aiogram import Bot
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from config import STORAGE_CHAT_ID, TZ_SAMARA
from database import Material

from .service_classes import GroupService


class StorageNotConfigured(RuntimeError):
    """Не задан STORAGE_CHAT_ID — файлам некуда сохраняться."""

#TODO:
# enum here
DOC_TYPES = {"Лаба": 0, "Лекция": 1}


@typing.final
class FileService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.groups = GroupService(session)

    @staticmethod
    def normalize_group(faculty: str, group: str) -> str:
        """Приводит ввод к формату all_groups.group_name: '108' -> 'ИАИТ108'."""
        cleaned = group.upper().replace(" ", "").replace("-", "").replace("–", "")
        return cleaned if cleaned.startswith(faculty) else faculty + cleaned

    async def _resolve_group_ids(self, faculty: str, groups: str, course: int) -> list[int]:
        group_ids: list[int] = []
        for raw in groups.split(","):
            raw = raw.strip()
            if not raw:
                continue

            name = self.normalize_group(faculty, raw)
            group_id = await self.groups.get_id(name, course)
            if group_id is None:
                logger.warning("materials: группа {!r} не найдена (курс {})", name, course)
                continue
            group_ids.append(group_id)

        return group_ids

    async def save_material(
        self,
        *,
        bot: Bot,
        user_id: int,
        faculty: str,
        groups: str,
        course: int,
        title: str,
        doc_type: str,
        year: int,
        file_id: str,
        file_unique_id: str,
    ) -> int:
        """Пересылает файл в чат-хранилище и пишет по строке на каждую группу.

        Возвращает число сохранённых материалов (0 — ни одна группа не найдена).
        """
        if STORAGE_CHAT_ID is None:
            raise StorageNotConfigured

        group_ids = await self._resolve_group_ids(faculty, groups, course)
        if not group_ids:
            return 0

        sent = await bot.send_document(
            chat_id=STORAGE_CHAT_ID,
            document=file_id,
            caption=(
                f"{faculty} {groups} | {title[:300]} | {doc_type}, {year}\n"
                f"loaded_by={user_id}"
            ),
        )

        created_at = int(datetime.now(TZ_SAMARA).timestamp())
        for group_id in group_ids:
            self.session.add(
                Material(
                    group_id=group_id,
                    created_at=created_at,
                    title=title,
                    type=DOC_TYPES.get(doc_type, 0),
                    year=year,
                    channel_id=STORAGE_CHAT_ID,
                    channel_message_id=sent.message_id,
                    file_id=file_id,
                    file_unique_id=file_unique_id,
                    faculty=faculty,
                    course=course,
                    loaded_by=user_id,
                )
            )

        await self.session.commit()
        return len(group_ids)
