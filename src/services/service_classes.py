import typing

from loguru import logger
from sqlalchemy import Table, and_, bindparam, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from database import AsyncSessionLocal, Group, Schedule, User


class ScheduleSnapshot(typing.NamedTuple):
    hash: str
    schedule: list[typing.Any]


@typing.final
class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add_user(
        self,
        user_id: int,
        course: int,
        faculty: str,
        group_id: int,
        registration_time: str,
    ) -> User:

        new_user = User(
            user_id=user_id,
            course=course,
            faculty=faculty,
            group_id=group_id,
            registration_time=registration_time,
        )

        stmt = insert(User).values(
            user_id=user_id,
            course=course,
            faculty=faculty,
            group_id=group_id,
            registration_time=registration_time,
        )

        # if user exists set this values at...
        stmt = stmt.on_conflict_do_update(
            index_elements=["user_id"],
            set_={
                "course": stmt.excluded.course,
                "faculty": stmt.excluded.faculty,
                "group_id": stmt.excluded.group_id,
                "registration_time": stmt.excluded.registration_time,
            },
        )

        await self.session.execute(stmt)
        await self.session.commit()
        return new_user

    async def get_user_group(self, user_id: int) -> int | None:
        query = select(User.group_id).where(User.user_id == user_id)
        result = await self.session.execute(query)

        return result.scalar_one_or_none()

    @staticmethod
    async def get_user_full_study_info(
        session: AsyncSession, user_id: int
    ) -> tuple[str, int, str] | None:
        """Возвращает (факультет, курс, название группы) или None для незарегистрированного."""
        query = (
            select(User.faculty, User.course, Group.group_name)
            .join(Group, User.group_id == Group.group_id)
            .where(User.user_id == user_id)
        )
        result = await session.execute(query)
        row = result.one_or_none()
        if row is None:
            return None
        faculty, course, group_name = row
        return faculty, course, group_name

    async def get_all_users_in_group(self, group_id: int):
        query = select(User.user_id).where(User.group_id == group_id)
        result = await self.session.execute(query)
        users = tuple(row[0] for row in result.all())
        logger.debug(f"result is {result}")

        return users or None

    @staticmethod
    async def count_all_users() -> int:
        query = select(func.count()).select_from(User)
        async with AsyncSessionLocal() as session:
            result = await session.scalar(query)
            return result or 1

    @staticmethod
    async def delete_user(user_id: int) -> None:
        query = delete(User).where(User.user_id == user_id)
        async with AsyncSessionLocal() as session:
            await session.execute(query)
            await session.commit()

    @staticmethod
    async def get_all_users() -> tuple[int]:
        query = select(User.user_id)
        async with AsyncSessionLocal() as session:
            result = await session.scalars(query)
            return tuple(result.all())  # type: ignore


@typing.final
class GroupService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_id(self, group_name: str, course: int) -> int | None:  # for registration
        query = select(Group.group_id).where(
            and_(Group.group_name == group_name, Group.course == course)
        )
        result = await self.session.execute(query)

        return result.scalar_one_or_none()

    async def get_names(self, faculty: str, course: int) -> list[str]:
        query = (
            select(Group.group_name)
            .where(Group.course == course, Group.group_name.like(f"{faculty}%"))
            .order_by(Group.group_name)
        )
        result = await self.session.scalars(query)
        return list(result.all())


@typing.final
class ScheduleService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_schedule(self, week: int, group: int) -> list[typing.Any] | None:
        query = select(Schedule.schedule_json).where(
            and_(Schedule.group_id == group, Schedule.week_num == week)
        )
        result = await self.session.execute(query)

        return result.scalar_one_or_none()

    async def get_schedule_for_group_for_week(self, week: int, group: int) -> list[typing.Any]:
        query = select(Schedule.schedule_json).where(
            and_(Schedule.group_id == group, Schedule.week_num == week)
        )
        result = await self.session.execute(query)
        return list(result.all())

    async def get_every_groups_id_with_hashes_and_schedule_for_week(
        self, week: int
    ) -> dict[int, ScheduleSnapshot]:
        # returns dict {group_id: ScheduleSnapshot(hash, schedule)}

        query = select(Schedule.group_id, Schedule.hash, Schedule.schedule_json).where(
            Schedule.week_num == week
        )
        result = await self.session.execute(query)
        return {
            row[0]: ScheduleSnapshot(hash=row[1], schedule=row[2]) for row in result.all()
        }

    # to_insert = (group_id, WeekState.week, schd, "Not now", time_now_seconds, time_now.strftime('%d %B %H:%M'))#type:ignore
    async def insert_schedule(self, session: AsyncSession, to_insert: tuple) -> None:
        stmt = insert(Schedule).values(
            group_id=to_insert[0],
            week_num=to_insert[1],
            schedule_json=to_insert[2],
            hash=to_insert[3],
            last_updated=to_insert[4],
            last_updated_formated=to_insert[5],
        )
        await session.execute(stmt)
        await session.commit()

    async def update_schedule_in_monitoring(
        self, week: int, group_id: int, to_update: dict
    ) -> None:

        stmt = (
            update(Schedule)
            .where(and_(Schedule.group_id == group_id, Schedule.week_num == week))
            .values(**to_update)
            .execution_options(synchronize_session="fetch")
        )

        await self.session.execute(stmt)
        await self.session.commit()

    async def bulk_update_full_schedule(self, records: list[dict], commit: bool = True) -> None:
        """Обновляет расписания пачкой.

        commit=False нужен, когда транзакцией владеет вызывающий код.
        """
        if not records:
            return

        # Core-таблица, а не ORM-модель: executemany с произвольным WHERE
        # не должен уходить в ORM bulk-update по первичному ключу.
        schedule_table = typing.cast(Table, Schedule.__table__)

        stmt = (
            update(schedule_table)
            # 1. ГДЕ ИСКАТЬ:
            .where(
                schedule_table.c.group_id == bindparam("b_group_id"),
                schedule_table.c.week_num == bindparam("b_week_num"),
                # Оптимистичная блокировка: не перезаписываем строку,
                # если её уже обновили, пока мы парсили расписание.
                schedule_table.c.hash == bindparam("b_old_hash"),
            )
            # 2. ЧТО ОБНОВЛЯТЬ:
            .values(
                schedule_json=bindparam("b_schedule_json"),
                hash=bindparam("b_hash"),
                last_updated=bindparam("b_last_updated"),
                last_updated_formated=bindparam("b_last_updated_formated"),
            )
        )

        params = [
            {
                "b_group_id": record["group_id"],
                "b_week_num": record["week_num"],
                "b_old_hash": record["old_hash"],
                "b_schedule_json": record["schedule_json"],
                "b_hash": record["hash"],
                "b_last_updated": record["last_updated"],
                "b_last_updated_formated": record["last_updated_formated"],
            }
            for record in records
        ]

        # 3. Выполняем для всей пачки словарей сразу:
        result = await self.session.execute(stmt, params)
        rowcount = getattr(result, "rowcount", -1)

        if rowcount not in (-1, len(records)):
            logger.warning(
                "bulk_update_full_schedule: ожидали {} строк, обновили {}",
                len(records),
                rowcount,
            )

        if commit:
            await self.session.commit()

    async def bulk_update_only_time(self, records: list[dict], commit: bool = True) -> None:
        """Обновляет только время.

        commit=False нужен, когда транзакцией владеет вызывающий код.
        """
        if not records:
            return

        schedule_table = typing.cast(Table, Schedule.__table__)

        stmt = (
            update(schedule_table)
            # 1. ГДЕ ИСКАТЬ:
            .where(
                schedule_table.c.group_id == bindparam("b_group_id"),
                schedule_table.c.week_num == bindparam("b_week_num"),
            )
            # 2. ЧТО ОБНОВЛЯТЬ (только время):
            .values(
                last_updated=bindparam("b_last_updated"),
                last_updated_formated=bindparam("b_last_updated_formated"),
            )
        )

        params = [
            {
                "b_group_id": record["group_id"],
                "b_week_num": record["week_num"],
                "b_last_updated": record["last_updated"],
                "b_last_updated_formated": record["last_updated_formated"],
            }
            for record in records
        ]

        await self.session.execute(stmt, params)

        if commit:
            await self.session.commit()

    # this operation will be use in monitoring service so we take session from init
    async def get_groups_id(self, week: int):  # -> list |Result i guess
        # Im dumb. sry. its Get all id's for this week
        query = select(Schedule.group_id).where(Schedule.week_num == week)
        result = await self.session.execute(query)

        return result.all()
