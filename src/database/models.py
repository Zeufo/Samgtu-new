import typing

from sqlalchemy import JSON, BigInteger, ForeignKey
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from config import DATABASE_URL

engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(bind=engine, expire_on_commit=False)


async def close_db() -> None:
    await engine.dispose()


# DeclarativeBase in Alchemy 2.0+ is abc class, so we cant use it directly
class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)

    course: Mapped[int] = mapped_column(nullable=False)
    faculty: Mapped[str] = mapped_column(nullable=False)
    group_id: Mapped[int] = mapped_column(ForeignKey("all_groups.group_id"), nullable=False)
    registration_time: Mapped[str] = mapped_column()


class Schedule(Base):
    __tablename__ = "schedule"

    week_num: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(primary_key=True)

    schedule_json: Mapped[list[typing.Any]] = mapped_column(JSON, nullable=False)
    hash: Mapped[str] = mapped_column(nullable=False)
    last_updated: Mapped[int] = mapped_column(nullable=False)
    last_updated_formated: Mapped[str] = mapped_column(nullable=False)


class Group(Base):
    __tablename__ = "all_groups"

    group_id: Mapped[int] = mapped_column(primary_key=True)

    group_name: Mapped[str] = mapped_column(nullable=False)
    faculty_id: Mapped[int] = mapped_column(nullable=False)
    course: Mapped[int] = mapped_column(nullable=False)
