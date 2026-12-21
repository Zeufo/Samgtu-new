from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from database import Base, Group, User
from handlers.load_file import cmd_upload
from handlers.schedule import make_and_send, schedule_this_week
from services import schedule_day_service, schedule_week_service


async def _sqlite_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine, factory


def _message(user_id: int) -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(id=user_id),
        from_user=SimpleNamespace(id=user_id),
        delete=AsyncMock(),
        answer=AsyncMock(return_value=SimpleNamespace(message_id=1)),
    )


@pytest.mark.parametrize("service_call", ["week", "day"])
async def test_schedule_service_unregistered_returns_none(service_call: str) -> None:
    engine, factory = await _sqlite_session()
    try:
        async with factory() as session:
            message = _message(999)
            if service_call == "week":
                result = await schedule_week_service(message, session, None, False)
            else:
                result = await schedule_day_service(message, session, None, False)
            assert result is None
    finally:
        await engine.dispose()


async def test_schedule_handler_unregistered_asks_registration() -> None:
    engine, factory = await _sqlite_session()
    try:
        async with factory() as session:
            message = _message(999)
            await schedule_this_week(message, session, None)
            message.answer.assert_awaited_once_with("Пожалуйста, пройдите регистрацию\n/start")
    finally:
        await engine.dispose()


async def test_make_and_send_unregistered_asks_registration() -> None:
    message = _message(999)
    await make_and_send(message, None)
    message.answer.assert_awaited_once_with("Пожалуйста, пройдите регистрацию\n/start")


async def test_cmd_upload_unregistered_asks_registration() -> None:
    engine, factory = await _sqlite_session()
    try:
        async with factory() as session:
            message = _message(999)
            state = SimpleNamespace(
                clear=AsyncMock(),
                set_state=AsyncMock(),
                update_data=AsyncMock(),
            )
            await cmd_upload(message, state, session)

            message.delete.assert_awaited_once()
            state.clear.assert_awaited_once()
            state.set_state.assert_not_awaited()
            state.update_data.assert_not_awaited()
            message.answer.assert_awaited_once_with("Пожалуйста, пройдите регистрацию\n/start")
    finally:
        await engine.dispose()


async def test_cmd_upload_registered_prefills_short_group() -> None:
    engine, factory = await _sqlite_session()
    try:
        async with factory() as session:
            session.add(Group(group_id=1, group_name="ИАИТ108", faculty_id=1, course=1))
            session.add(
                User(
                    user_id=42,
                    course=1,
                    faculty="ИАИТ",
                    group_id=1,
                    registration_time="now",
                )
            )
            await session.commit()

            message = _message(42)
            state = SimpleNamespace(
                clear=AsyncMock(),
                set_state=AsyncMock(),
                update_data=AsyncMock(),
            )
            await cmd_upload(message, state, session)

            form = state.update_data.await_args.kwargs["form"]
            assert form["faculty"] == "ИАИТ"
            assert form["course"] == "1"
            assert form["group"] == "108"
            state.set_state.assert_awaited_once()
            message.answer.assert_awaited_once()
    finally:
        await engine.dispose()
