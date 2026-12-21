from datetime import date, datetime, timedelta

from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import TZ_SAMARA
from database import User, UserActivity


async def get_usage_stats(session: AsyncSession, today: date | None = None) -> dict[str, int]:
    """Возвращает DAU/WAU/MAU и общее число зарегистрированных пользователей."""
    today_date = today or datetime.now(TZ_SAMARA).date()
    week_start = today_date - timedelta(days=6)
    month_start = today_date - timedelta(days=29)

    dau = await session.scalar(
        select(func.count())
        .select_from(UserActivity)
        .where(UserActivity.activity_date == today_date)
    )
    wau = await session.scalar(
        select(func.count(distinct(UserActivity.user_id))).where(
            UserActivity.activity_date >= week_start
        )
    )
    mau = await session.scalar(
        select(func.count(distinct(UserActivity.user_id))).where(
            UserActivity.activity_date >= month_start
        )
    )
    total_users = await session.scalar(select(func.count()).select_from(User))

    return {
        "dau": dau or 0,
        "wau": wau or 0,
        "mau": mau or 0,
        "total_users": total_users or 0,
    }
