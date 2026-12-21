import asyncio

import aiohttp
from aiogram import Bot, Dispatcher
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import BOT_TOKEN
from database import (
    AsyncSessionLocal,
    Group,
    PostgreDBTablesCreation,
    PostgreFillTablesCreation,
)
from handlers import get_main_router
from parse import HTTPFacultyParser, HTTPGroupParser
from utils import ActivityMiddleware, AlchemyMiddleware, AntiSpamMiddleware, ChangesProcess


async def is_groups_table_empty(session: AsyncSession) -> bool:
    result = await session.execute(select(Group.group_id).limit(1))
    return result.first() is None


class ProgrammProcess:
    async def preparation(self) -> None:
        try:
            await PostgreDBTablesCreation.create()

            async with AsyncSessionLocal() as session:
                groups_empty = await is_groups_table_empty(session)

            if groups_empty:
                logger.info("Groups table is empty, starting filling process...")
                async with aiohttp.ClientSession() as http_session:
                    faculties = await HTTPFacultyParser.parse(http_session)
                    groups = await HTTPGroupParser.parse(http_session, faculties)
                await PostgreFillTablesCreation.fill(groups)

            async with AsyncSessionLocal() as session:
                subjects = await PostgreFillTablesCreation.get_schedules_for_subject_query(session)
            await PostgreFillTablesCreation.fill_subjects(subjects)

        except Exception as e:
            logger.exception(f"Something went wrong in preparation... {e}")
            raise

    async def main_process(self) -> None:
        bot = Bot(token=BOT_TOKEN)
        dp = Dispatcher()

        logger.info("Process started!")

        PreparationProcess = ProgrammProcess()
        await PreparationProcess.preparation()
        logger.info("Preparation passed")

        dp.include_router(get_main_router())
        dp.update.middleware(AlchemyMiddleware(session_factory=AsyncSessionLocal))
        dp.update.middleware(ActivityMiddleware(session_factory=AsyncSessionLocal))
        dp.update.outer_middleware(AntiSpamMiddleware(0.3))

        logger.info("Starting bot...")

        async with aiohttp.ClientSession() as httpsession:
            dp["http_session"] = httpsession

            changes_process = ChangesProcess(
                httpsession,
                AsyncSessionLocal,
                bot,
                notifications_enabled=True,
            )

            try:
                task1 = asyncio.create_task(dp.start_polling(bot))
                task2 = asyncio.create_task(changes_process.start_checking())
                await asyncio.gather(task1, task2)

            except asyncio.CancelledError:
                logger.info("Stop signal recived")
                raise

            finally:
                task1.cancel()  # type:ignore
                task2.cancel()  # type:ignore

                await asyncio.gather(task1, return_exceptions=True)  # type:ignore ADD TASK TWO HERE
                logger.info("Tasks are closed")
