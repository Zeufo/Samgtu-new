from types import SimpleNamespace
from unittest.mock import AsyncMock

from handlers.get_file import _is_archive_button, get_file
from utils import normalize_button_text


async def test_get_file_stub_answers_not_implemented() -> None:
    message = SimpleNamespace(answer=AsyncMock())
    await get_file(message)
    message.answer.assert_awaited_once_with("Пока что не реализовано. Ожидайте.")


def test_archive_button_matches() -> None:
    assert _is_archive_button("Архив студ. работ") is True
    assert _is_archive_button("📚 Архив работ") is True
    assert _is_archive_button("другое") is False


def test_normalize_settings_buttons() -> None:
    assert normalize_button_text("ℹ️ О нас") == "ОНАС"
    assert normalize_button_text("👥 Изменить группу") == "ИЗМЕНИТЬГРУППУ"
