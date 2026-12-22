import abc
import typing

from loguru import logger
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import desc, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from config import DBNAME, HOST, PASSWORD, PORT, USER
from parse import pick_subjects_from_schedules

from .models import AsyncSessionLocal, Base, Schedule, Subject, engine


class DBConnect(abc.ABC):
    @staticmethod
    def get_conn() -> typing.Any:
        pass


class DBTablesCreator(abc.ABC):
    @staticmethod
    @abc.abstractmethod
    async def create(*args, **kwargs) -> None:
        pass


class DBFillTable(abc.ABC):
    @staticmethod
    @abc.abstractmethod
    async def fill(*args, **kwargs) -> None:
        pass


class DBCRUD(abc.ABC):
    pass


@typing.final
class PostgreConnect(DBConnect):
    @staticmethod
    async def get_alchemy_conn() -> AsyncSession:
        connection = AsyncSessionLocal()

        return connection

    @staticmethod
    async def get_async_pool():

        logger.info(f"trying to connect with {DBNAME}\t{USER}\t{HOST}\t{PORT}")
        pool = AsyncConnectionPool(
            conninfo=f"""
            dbname={DBNAME}
            user={USER}
            password={PASSWORD}
            host={HOST}
            port={PORT}
            sslmode=disable
            gssencmode=disable""",
            min_size=4,
            max_size=10,
        )

        logger.info("Succes connected")

        return pool


@typing.final
class PostgreDBTablesCreation(DBTablesCreator):
    @staticmethod
    async def create() -> None:
        try:
            logger.info("Creating the tables")
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
                #
                logger.info("Tables created")
                await conn.commit()
                await conn.close()

        except Exception as e:
            logger.opt(exception=e).critical("Database unavailable: cannot create tables")
            raise


@typing.final
class PostgreFillTablesCreation(DBFillTable):
    @staticmethod
    async def fill(to_insert: list) -> None:
        try:
            async with engine.begin() as conn:
                await conn.execute(
                    text("""
                        INSERT INTO all_groups(group_id, group_name, faculty_id, course)
                        VALUES (:group_id, :group_name, :faculty_id, :course)
                    """),
                    [
                        {
                            "group_id": row[0],
                            "group_name": row[1],
                            "faculty_id": row[2],
                            "course": row[3],
                        }
                        for row in to_insert
                    ],
                )

                await conn.commit()
                await conn.close()

        except Exception as e:
            logger.opt(exception=e).critical("Cant fill the tables")
            raise

    @staticmethod
    async def get_schedules_for_subject_query(session: AsyncSession) -> list[tuple[int, str]]:
        """Берёт последнее непустое расписание каждой группы для списка предметов."""
        query = select(Schedule.group_id, Schedule.schedule_json).order_by(
            Schedule.group_id, desc(Schedule.week_num)
        )

        result = await session.execute(query)
        formatted_data: list[tuple[int, str]] = []
        seen_groups: set[int] = set()

        for group_id, raw_schedule in result.all():
            if group_id in seen_groups or not isinstance(raw_schedule, list):
                continue

            group_subjects: list[tuple[int, str]] = []
            await pick_subjects_from_schedules(group_id, raw_schedule, group_subjects)
            if group_subjects:
                formatted_data.extend(group_subjects)
                seen_groups.add(group_id)

        return formatted_data

    @staticmethod
    async def fill_subjects(to_insert: list[tuple[int, str]]) -> None:
        """Вставляет уникальные предметы групп, существующие не трогает."""
        if not to_insert:
            return

        unique = list(dict.fromkeys(to_insert))
        params = [{"group_id": group_id, "subject": subject} for group_id, subject in unique]

        stmt = (
            insert(Subject)
            .values(params)
            .on_conflict_do_nothing(index_elements=["group_id", "subject"])
        )

        try:
            async with engine.begin() as conn:
                await conn.execute(stmt)
                await conn.commit()
            logger.info(f"Subjects filled: {len(params)}")
        except Exception as e:
            logger.opt(exception=e).critical("Cant fill subjects")
            raise
