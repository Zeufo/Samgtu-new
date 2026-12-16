import typing
from contextlib import suppress
from datetime import datetime

from aiogram import Bot
from loguru import logger
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from config import STORAGE_CHAT_ID, TZ_SAMARA
from database import Material
from exceptions import GroupNotFoundError, StorageNotConfigured

from .service_classes import GroupService

DOC_TYPES = {"Лаба": 0, "Лекция": 1}


@typing.final
class FileService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.groups = GroupService(session)

    @staticmethod
    def normalize_group(faculty: str, group: str) -> str:
        """Приводит ввод к формату all_groups.group_name: '108' -> 'ИАИТ108'."""
        formatted_group = group.upper().replace(" ", "").replace("-", "").replace("–", "")
        return formatted_group if formatted_group.startswith(faculty) else faculty + formatted_group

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
    ) -> None:
        """Пересылает файл в чат-хранилище и пишет по строке на каждую группу.

        Возвращает число сохранённых материалов (0 — ни одна группа не найдена).
        """
        if STORAGE_CHAT_ID is None:
            logger.warning("storage chat not found")
            raise StorageNotConfigured

        sent = await bot.send_document(
            chat_id=STORAGE_CHAT_ID,
            document=file_id,
            caption=(
                f"{faculty} {groups} | {title[:300]} | {doc_type}, {year}\nloaded_by={user_id}"
            ),
        )

        created_at = int(datetime.now(TZ_SAMARA).timestamp())

        try:
            self.session.add(
                Material(
                    group_id=groups,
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

        except IntegrityError as e:
            await self.session.rollback()
            raise GroupNotFoundError
