from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from database import Base, Group, Material, MaterialStatus, MaterialType, Subject
from exceptions import DuplicateMaterialError
from handlers.load_file import _is_allowed_document
from services import LoadFileService
from utils import FileSizeMiddleware


@pytest.mark.parametrize(
    ("mime", "name", "expected"),
    [
        ("application/pdf", "file.pdf", True),
        ("application/msword", "file.doc", True),
        (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "file.docx",
            True,
        ),
        ("application/octet-stream", "file.DOCX", True),
        ("image/png", "file.png", False),
        ("application/pdf", None, True),
    ],
)
def test_allowed_document(mime: str, name: str | None, expected: bool) -> None:
    document = SimpleNamespace(mime_type=mime, file_name=name)
    assert _is_allowed_document(document) is expected


async def test_file_size_middleware() -> None:
    middleware = FileSizeMiddleware(max_size=10)
    called = False

    async def handler(event, data):
        nonlocal called
        called = True
        return "ok"

    assert await middleware(handler, SimpleNamespace(document=SimpleNamespace(file_size=11)), {}) is None
    assert called is False

    assert await middleware(handler, SimpleNamespace(document=SimpleNamespace(file_size=10)), {}) == "ok"
    assert called is True


async def test_set_status_only_for_pending() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        material = Material(
            group_id=1,
            subject="Математика",
            description="t",
            type=MaterialType.LAB,
            year=2026,
            status=MaterialStatus.PENDING,
            file_id="f",
            file_unique_id="u",
            file_hash="h",
            faculty="ИАИТ",
            course=1,
            loaded_by=1,
        )
        session.add(material)
        await session.commit()

        service = LoadFileService(session)
        assert await service.set_status(material.material_id, MaterialStatus.ACCEPTED) is True
        assert await service.set_status(material.material_id, MaterialStatus.DECLINED) is False

    await engine.dispose()


async def test_get_subjects_only_for_group() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        session.add(Group(group_id=1, group_name="ИАИТ108", faculty_id=1, course=1))
        session.add(Subject(group_id=1, subject="Математика"))
        session.add(Subject(group_id=1, subject="Физика"))
        await session.commit()

        subjects = await LoadFileService(session).get_subjects("ИАИТ", "108", 1)
        assert subjects == ["Математика", "Физика"]

    await engine.dispose()


async def test_get_groups_by_faculty_and_course() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        session.add(Group(group_id=1, group_name="ИАИТ108", faculty_id=1, course=1))
        session.add(Group(group_id=2, group_name="ИАИТ109", faculty_id=1, course=1))
        session.add(Group(group_id=3, group_name="ИАИТ208", faculty_id=1, course=2))
        session.add(Group(group_id=4, group_name="ВБШ104", faculty_id=2, course=1))
        await session.commit()

        groups = await LoadFileService(session).get_groups("ИАИТ", 1)
        assert groups == ["ИАИТ108", "ИАИТ109"]

    await engine.dispose()


async def test_duplicate_material_by_hash(monkeypatch) -> None:
    import services.load_file_service as file_service_module

    monkeypatch.setattr(file_service_module, "STORAGE_CHAT_ID", -100123)

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        session.add(Group(group_id=1, group_name="ИАИТ108", faculty_id=1, course=1))
        session.add(Group(group_id=2, group_name="ИАИТ109", faculty_id=1, course=1))
        session.add(Subject(group_id=1, subject="Математика"))
        await session.commit()

        async def fake_hash(bot, file_id):
            return "a" * 64

        monkeypatch.setattr(LoadFileService, "file_hash", staticmethod(fake_hash))
        bot = SimpleNamespace(
            send_document=AsyncMock(return_value=SimpleNamespace(message_id=10))
        )
        kwargs = dict(
            bot=bot,
            user_id=42,
            faculty="ИАИТ",
            group="ИАИТ108",
            course=1,
            subject="Математика",
            description="Лаба",
            doc_type="Лаба",
            year=2026,
            file_id="f",
            file_unique_id="u",
        )
        service = LoadFileService(session)
        await service.save_material(**kwargs)
        with pytest.raises(DuplicateMaterialError):
            await service.save_material(**{**kwargs, "group": "ИАИТ109"})

    await engine.dispose()
