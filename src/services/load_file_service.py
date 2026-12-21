import asyncio
import hashlib
import typing
from contextlib import suppress

import aiohttp
from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.filters.callback_data import CallbackData
from aiogram.utils.keyboard import InlineKeyboardBuilder
from loguru import logger
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from config import STORAGE_CHAT_ID
from database import MATERIAL_TYPE_BY_LABEL, Material, MaterialStatus, MaterialType, Subject
from exceptions import (
    DuplicateMaterialError,
    FileHashError,
    GroupNotFoundError,
    StorageNotConfigured,
    SubjectNotFoundError,
)

from .service_classes import GroupService

_FILE_HASH_SEMAPHORE = asyncio.Semaphore(3)


class _HashSink:
    def __init__(self) -> None:
        self.hasher = hashlib.sha256()

    def write(self, chunk: bytes) -> int:
        self.hasher.update(chunk)
        return len(chunk)

    def flush(self) -> None:
        pass


class ModerationCB(CallbackData, prefix="mod"):
    material_id: int
    action: str


@typing.final
class LoadFileService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.groups = GroupService(session)

    @staticmethod
    def normalize_group(faculty: str, group: str) -> str:
        """Приводит ввод к формату all_groups.group_name: '108' -> 'ИАИТ108'."""
        formatted_group = group.upper().replace(" ", "").replace("-", "").replace("–", "")
        return formatted_group if formatted_group.startswith(faculty) else faculty + formatted_group

    @staticmethod
    async def file_hash(bot: Bot, file_id: str) -> str:
        try:
            file = await bot.get_file(file_id)
        except (TelegramAPIError, aiohttp.ClientError, OSError) as e:
            logger.warning("file_hash: get_file failed ({})", type(e).__name__)
            raise FileHashError("Не удалось получить файл") from None

        if file.file_path is None:
            raise FileHashError("Telegram не отдаёт файл для скачивания")

        sink = _HashSink()
        try:
            async with _FILE_HASH_SEMAPHORE:
                await bot.download_file(
                    file.file_path,
                    destination=typing.cast(typing.BinaryIO, sink),
                    timeout=60,
                    seek=False,
                )
        except (TelegramAPIError, aiohttp.ClientError, OSError) as e:
            logger.warning("file_hash: download failed ({})", type(e).__name__)
            raise FileHashError("Не удалось скачать файл") from None

        return sink.hasher.hexdigest()

    async def get_groups(self, faculty: str, course: int) -> list[str]:
        return await self.groups.get_names(faculty, course)

    async def get_subjects(self, faculty: str, group: str, course: int) -> list[str]:
        group_name = self.normalize_group(faculty, group)
        group_id = await self.groups.get_id(group_name, course)
        if group_id is None:
            raise GroupNotFoundError

        result = await self.session.scalars(
            select(Subject.subject).where(Subject.group_id == group_id).order_by(Subject.subject)
        )
        return list(result.all())

    async def save_material(
        self,
        *,
        bot: Bot,
        user_id: int,
        faculty: str,
        group: str,
        course: int,
        subject: str,
        description: str,
        doc_type: str,
        year: int,
        file_id: str,
        file_unique_id: str,
    ) -> Material:
        """Создаёт материал в статусе PENDING и отправляет файл в чат-хранилище."""
        if STORAGE_CHAT_ID is None:
            logger.warning("storage chat not found")
            raise StorageNotConfigured

        group_name = self.normalize_group(faculty, group)
        group_id = await self.groups.get_id(group_name, course)
        if group_id is None:
            raise GroupNotFoundError

        file_hash = await self.file_hash(bot, file_id)
        duplicate = await self.session.scalar(
            select(Material.material_id)
            .where(Material.file_hash == file_hash)
            .limit(1)
        )
        if duplicate is not None:
            logger.info("materials: duplicate file_hash={}", file_hash)
            raise DuplicateMaterialError

        material = Material(
            group_id=group_id,
            subject=subject,
            description=description,
            type=MATERIAL_TYPE_BY_LABEL.get(doc_type, MaterialType.LAB),
            year=year,
            status=MaterialStatus.PENDING,
            file_id=file_id,
            file_unique_id=file_unique_id,
            file_hash=file_hash,
            faculty=faculty,
            course=course,
            loaded_by=user_id,
        )

        try:
            self.session.add(material)
            await self.session.flush()
        except IntegrityError as e:
            await self.session.rollback()
            raise SubjectNotFoundError from e

        kb = InlineKeyboardBuilder()
        kb.button(
            text="✅ Принять",
            callback_data=ModerationCB(material_id=material.material_id, action="accept"),
        )
        kb.button(
            text="❌ Отклонить",
            callback_data=ModerationCB(material_id=material.material_id, action="decline"),
        )
        kb.adjust(2)

        sent = None
        try:
            sent = await bot.send_document(
                chat_id=STORAGE_CHAT_ID,
                document=file_id,
                caption=(
                    f"#{material.material_id} | {faculty} {group} | {description[:300]} | "
                    f"{doc_type}, {year}\nloaded_by={user_id}"
                ),
                reply_markup=kb.as_markup(),
            )
            material.channel_id = STORAGE_CHAT_ID
            material.channel_message_id = sent.message_id
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            if sent is not None:
                with suppress(Exception):
                    await bot.delete_message(STORAGE_CHAT_ID, sent.message_id)
            raise

        logger.info(
            "materials: submitted material_id={} user_id={}",
            material.material_id,
            user_id,
        )
        return material

    async def set_status(self, material_id: int, status: MaterialStatus) -> bool:
        """Меняет статус только у PENDING-материала. False — уже обработан/не найден."""
        stmt = (
            update(Material)
            .where(
                Material.material_id == material_id,
                Material.status == MaterialStatus.PENDING,
            )
            .values(status=status)
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        return getattr(result, "rowcount", 0) == 1
