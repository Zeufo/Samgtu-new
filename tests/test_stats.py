from datetime import date, timedelta

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from database import Base, Group, User, UserActivity
from services import get_usage_stats


async def test_usage_stats() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    today = date(2026, 12, 21)

    async with session_factory() as session:
        session.add(Group(group_id=1, group_name="ИАИТ108", faculty_id=1, course=1))
        session.add(
            User(
                user_id=1,
                course=1,
                faculty="ИАИТ",
                group_id=1,
                registration_time="now",
            )
        )
        session.add_all(
            [
                UserActivity(user_id=1, activity_date=today),
                UserActivity(user_id=2, activity_date=today),
                UserActivity(user_id=1, activity_date=today - timedelta(days=3)),
                UserActivity(user_id=3, activity_date=today - timedelta(days=10)),
                UserActivity(user_id=4, activity_date=today - timedelta(days=40)),
            ]
        )
        await session.commit()

        stats = await get_usage_stats(session, today=today)
        assert stats == {"dau": 2, "wau": 2, "mau": 3, "total_users": 1}

    await engine.dispose()
