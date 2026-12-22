from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from database import Base, Schedule
from database.database import PostgreFillTablesCreation


async def test_subject_query_collects_all_weeks() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        session.add_all(
            [
                Schedule(
                    group_id=1,
                    week_num=1,
                    schedule_json=[
                        {
                            "day_name": "Понедельник",
                            "lessons": {"1": {"пара": "Физика (лекция) ауд. 101"}},
                        }
                    ],
                    hash="h1",
                    last_updated=1,
                    last_updated_formated="1",
                ),
                Schedule(
                    group_id=1,
                    week_num=2,
                    schedule_json=[
                        {
                            "day_name": "Вторник",
                            "lessons": {"1": {"пара": "Математика (лекция) ауд. 101"}},
                        }
                    ],
                    hash="h2",
                    last_updated=2,
                    last_updated_formated="2",
                ),
                Schedule(
                    group_id=1,
                    week_num=3,
                    schedule_json=[],
                    hash="h3",
                    last_updated=3,
                    last_updated_formated="3",
                ),
            ]
        )
        await session.commit()

        subjects = await PostgreFillTablesCreation.get_schedules_for_subject_query(session)
        assert subjects == [(1, "Математика"), (1, "Физика")]

    await engine.dispose()
