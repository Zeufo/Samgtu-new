import abc
import typing

from loguru import logger
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import and_, bindparam, delete, desc, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from config import DBNAME, HOST, PASSWORD, PORT, USER
from database import AsyncSessionLocal, Group, Schedule, User
from database.models import AsyncSessionLocal, Base, Subject, engine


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
            logger.exception("Problem with creating tables", e)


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

        @staticmethod
        async def get_schedules_for_subject_query(session: AsyncSession) -> list[tuple[int, str]]:
            # return a list of schedule which nedded in fill_subjects func
            # sorted by DESC, LIMIT = 25. unique groups only

            query = (
                select(Schedule.group_id, Schedule.week_num)
                .distinct(
                    Schedule.group_id
                )  # AFTER Group, having and where BEFORE order_by and limit
                .order_by(Schedule.group_id, desc(Schedule.week_num))
                .limit(30)
            )

            result = await session.execute(query)

        @staticmethod
        async def fill_subjects(to_insert: list[tuple[int, str]]) -> None:
            query = insert(Subject)
