import typing
from datetime import date, datetime
from enum import IntEnum, StrEnum

from sqlalchemy import (
    JSON,
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    SmallInteger,
    String,
    func,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from config import DATABASE_URL

engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(bind=engine, expire_on_commit=False)


class MaterialType(IntEnum):
    LAB = 0
    LECTURE = 1

    @property
    def label(self) -> str:
        return MATERIAL_TYPE_LABELS[self]


MATERIAL_TYPE_LABELS: dict[MaterialType, str] = {
    MaterialType.LAB: "Лаба",
    MaterialType.LECTURE: "Лекция",
}
MATERIAL_TYPE_BY_LABEL: dict[str, MaterialType] = {
    label: material_type for material_type, label in MATERIAL_TYPE_LABELS.items()
}


class MaterialStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"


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


class Material(Base):
    __tablename__ = "materials"
    __table_args__ = (
        ForeignKeyConstraint(
            ["group_id", "subject"],
            ["subjects.group_id", "subjects.subject"],
        ),
    )

    material_id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    subject: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[str] = mapped_column()
    type: Mapped[MaterialType] = mapped_column(
        SmallInteger, nullable=False
    )  # need ENUM  0 - lab, 1 - lecture
    year: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    # где лежит файл: chat_id канала-хранилища и id сообщения в нём
    channel_id: Mapped[int | None] = mapped_column(BigInteger)
    channel_message_id: Mapped[int | None] = mapped_column(BigInteger)

    status: Mapped[MaterialStatus] = mapped_column(
        SQLEnum(
            MaterialStatus,
            name="material_status_enum",
            values_callable=lambda enum: [e.value for e in enum],
        ),
        default=MaterialStatus.PENDING,
        server_default=MaterialStatus.PENDING.value,
        nullable=False,
    )

    file_id: Mapped[str] = mapped_column(nullable=False)
    file_unique_id: Mapped[str] = mapped_column(nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    faculty: Mapped[str] = mapped_column(nullable=False)
    course: Mapped[int] = mapped_column(nullable=False)
    loaded_by: Mapped[int] = mapped_column(BigInteger, nullable=False)


class Subject(Base):
    __tablename__ = "subjects"

    group_id: Mapped[int] = mapped_column(ForeignKey("all_groups.group_id"), primary_key=True)
    subject: Mapped[str] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class UserActivity(Base):
    __tablename__ = "user_activity"

    activity_date: Mapped[date] = mapped_column(Date, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
