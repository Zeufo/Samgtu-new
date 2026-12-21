from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from utils import normalize_button_text

router = Router(name=__name__)


def _is_archive_button(text: str | None) -> bool:
    return normalize_button_text(text) in {"АРХИВСТУДРАБОТ", "АРХИВРАБОТ"}


@router.message(Command("get", "getfile", ignore_case=True))
@router.message(F.text.func(_is_archive_button))
async def get_file(message: Message) -> None:
    await message.answer("Пока что не реализовано. Ожидайте.")
