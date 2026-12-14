from contextlib import suppress

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from config import FACULTIES
from services.file_service import FileService, StorageNotConfigured
from utils import InaccessibleMessageMiddleware

router = Router(name=__name__)
router.callback_query.middleware(InaccessibleMessageMiddleware())


class UploadFileStates(StatesGroup):
    waiting_input = State()


class EditFieldCB(CallbackData, prefix="edit"):
    field: str


class SetOptionCB(CallbackData, prefix="set"):
    field: str
    value: str


DEFAULT_DATA = {
    "faculty": "Не выбран",
    "group": "Не указана",
    "course": "1",
    "title": "Без названия",
    "doc_type": "Лаба",
    "year": "2026",
    "file_id": None,
    "file_unique_id": None,
}

PROMPTS = {
    "group": "Введите номера групп (например: 105, 106):",
    "title": "Введите название работы:",
    "year": "Введите год (например: 2026):",
    "file_id": "Пришлите файл (документом):",
}


def _is_upload_button(text: str | None) -> bool:
    return bool(text) and text.replace(" ", "").upper() == "ЗАГРУЗИТЬФАЙЛ"


def build_card(form: dict) -> tuple[str, InlineKeyboardMarkup]:
    file_status = "✅ Прикреплён" if form.get("file_id") else "❌ Не загружен"
    text = (
        "📄 <b>Загрузка материала</b>\n\n"
        f"🏛 <b>Факультет:</b> {form['faculty']}\n"
        f"👥 <b>Группы:</b> {form['group']}\n"
        f"🎓 <b>Курс:</b> {form['course']}\n"
        f"📝 <b>Название:</b> {form['title']}\n"
        f"📌 <b>Тип:</b> {form['doc_type']}\n"
        f"📅 <b>Год:</b> {form['year']}\n"
        f"📎 <b>Файл:</b> {file_status}"
    )

    kb = InlineKeyboardBuilder()
    kb.button(text="🏛 Факультет", callback_data=EditFieldCB(field="faculty"))
    kb.button(text="👥 Группы", callback_data=EditFieldCB(field="group"))
    kb.button(text="🎓 Курс", callback_data=EditFieldCB(field="course"))
    kb.button(text="📝 Название", callback_data=EditFieldCB(field="title"))
    kb.button(text=f"📌 Тип: {form['doc_type']}", callback_data=EditFieldCB(field="doc_type"))
    kb.button(text="📅 Год", callback_data=EditFieldCB(field="year"))
    kb.button(text="📎 Загрузить файл", callback_data=EditFieldCB(field="file_id"))
    kb.button(text="✅ Сохранить и отправить", callback_data="submit_form")
    kb.adjust(2, 2, 2, 1, 1)
    return text, kb.as_markup()


async def _render_card(message: Message, form: dict) -> None:
    text, markup = build_card(form)
    await message.edit_text(text, reply_markup=markup, parse_mode="HTML")


async def _render_options(
    message: Message,
    field: str,
    options: list[tuple[str, str]],
    prompt: str,
    adjust: tuple[int, ...],
) -> None:
    kb = InlineKeyboardBuilder()
    for value, label in options:
        kb.button(text=label, callback_data=SetOptionCB(field=field, value=value))
    kb.button(text="⬅️ Назад", callback_data="back_to_card")
    kb.adjust(*adjust)
    await message.edit_text(prompt, reply_markup=kb.as_markup())


async def _form_or_alert(callback: CallbackQuery, state: FSMContext) -> dict | None:
    form = (await state.get_data()).get("form")
    if form is None:
        await callback.answer("Форма устарела, начните заново: /upload", show_alert=True)
    return form


@router.message(Command("upload", ignore_case=True))
@router.message(F.text.func(_is_upload_button))
async def cmd_upload(message: Message, state: FSMContext) -> None:
    await state.clear()
    form = DEFAULT_DATA.copy()
    text, markup = build_card(form)
    sent = await message.answer(text, reply_markup=markup, parse_mode="HTML")
    await state.update_data(form=form, card_msg_id=sent.message_id)


@router.callback_query(EditFieldCB.filter())
async def on_edit_field(
    callback: CallbackQuery, callback_data: EditFieldCB, state: FSMContext
) -> None:
    if not isinstance(callback.message, Message):
        await callback.answer("Сообщение устарело или удалено", show_alert=True)
        return

    form = await _form_or_alert(callback, state)
    if form is None:
        return

    match callback_data.field:
        case "doc_type":
            form["doc_type"] = "Лекция" if form["doc_type"] == "Лаба" else "Лаба"
            await state.update_data(form=form)
            await _render_card(callback.message, form)
        case "course":
            options = [(str(c), f"{c} курс") for c in range(1, 7)]
            await _render_options(callback.message, "course", options, "Выберите курс:", (3, 3, 1))
        case "faculty":
            options = [(faculty, faculty) for faculty in FACULTIES]
            await _render_options(
                callback.message, "faculty", options, "Выберите факультет:", (2, 2, 1)
            )
        case ("group" | "title" | "year" | "file_id") as field:
            await state.set_state(UploadFileStates.waiting_input)
            await state.update_data(editing_field=field)

            kb = InlineKeyboardBuilder()
            kb.button(text="❌ Отмена", callback_data="back_to_card")
            await callback.message.edit_text(PROMPTS[field], reply_markup=kb.as_markup())
        case _:
            await callback.answer("Неизвестное поле", show_alert=True)
            return

    await callback.answer()


@router.callback_query(SetOptionCB.filter())
async def on_set_option(
    callback: CallbackQuery, callback_data: SetOptionCB, state: FSMContext
) -> None:
    if not isinstance(callback.message, Message):
        await callback.answer("Сообщение устарело или удалено", show_alert=True)
        return

    form = await _form_or_alert(callback, state)
    if form is None:
        return

    form[callback_data.field] = callback_data.value
    await state.update_data(form=form)
    await _render_card(callback.message, form)
    await callback.answer()


@router.callback_query(F.data == "back_to_card")
async def on_back(callback: CallbackQuery, state: FSMContext) -> None:
    if not isinstance(callback.message, Message):
        await callback.answer("Сообщение устарело или удалено", show_alert=True)
        return

    form = await _form_or_alert(callback, state)
    if form is None:
        return

    await state.set_state(None)
    await _render_card(callback.message, form)
    await callback.answer()


@router.message(UploadFileStates.waiting_input)
async def on_user_input(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    field = data.get("editing_field")
    form = data.get("form")
    card_msg_id = data.get("card_msg_id")

    #if field is None or form is None or card_msg_id is None:
    if None in (field, form, card_msg_id):
        await state.clear()
        await message.answer("Форма устарела, начните заново: /upload")
        return

    match field:
        case "file_id":
            document = message.document
            if document is None or document.mime_type != "application/pdf":
                await message.reply(f"Пожалуйста, отправьте именно файл PDF (документом).\nДля конвертации изображений используйте наш бот {CONVERT_BOT_USERNAME}")
                return
            form["file_id"] = document.file_id
            form["file_unique_id"] = document.file_unique_id
        case "year":
            value = (message.text or "").strip()
            if not value.isdigit():
                await message.reply("Введите год числом, например: 2026")
                return
            form["year"] = value
        case _:
            value = (message.text or "").strip()
            if not value:
                await message.reply("Пожалуйста, отправьте текстовое сообщение.")
                return
            form[field] = value

    # Убираем сообщение пользователя, чтобы чат оставался чистым.
    with suppress(Exception):
        await message.delete()

    await state.set_state(None)
    await state.update_data(form=form)

    text, markup = build_card(form)
    try:
        await message.bot.edit_message_text(
            chat_id=message.chat.id,
            message_id=card_msg_id,
            text=text,
            reply_markup=markup,
            parse_mode="HTML",
        )
    except TelegramBadRequest:
        # Карточку удалили — присылаем новую и запоминаем её id.
        sent = await message.answer(text, reply_markup=markup, parse_mode="HTML")
        await state.update_data(card_msg_id=sent.message_id)


@router.callback_query(F.data == "submit_form")
async def on_submit(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    if not isinstance(callback.message, Message):
        await callback.answer("Сообщение устарело или удалено", show_alert=True)
        return

    form = await _form_or_alert(callback, state)

    if not form.get("file_id"):
        await callback.answer("Сначала загрузите файл!", show_alert=True)
        return

    if callback.bot is None or form is None:
        return

    if None in (
        callback.bot,
        from_user.id,
        form["faculty"],
        form["group"],
        int(form["course"]),
        form["title"],
        form["doc_type"],
        int(form["year"]),
        form["file_id"],
        form["file_unique_id"]):
            return

    try:
        saved = await FileService(session).save_material(
            bot=callback.bot,
            user_id=callback.from_user.id,
            faculty=form["faculty"],
            groups=form["group"],
            course=int(form["course"]),
            title=form["title"],
            doc_type=form["doc_type"],
            year=int(form["year"]),
            file_id=form["file_id"],
            file_unique_id=form["file_unique_id"],
        )
    except StorageNotConfigured:
        await callback.answer("Хранилище не настроено: задайте STORAGE_CHAT_ID", show_alert=True)
        return
    except TelegramAPIError:
        logger.exception("materials: не удалось переслать файл в хранилище")
        await callback.answer(
            "Не удалось переслать файл в хранилище. Проверьте канал и права бота.",
            show_alert=True,
        )
        return
    except (KeyError, ValueError) as e:
        logger.warning("materials: некорректная форма — {}", e)
        await callback.answer("Форма заполнена неверно, начните заново: /upload", show_alert=True)
        return

    if saved == 0:
        await callback.answer(
            "Группы не найдены. Проверьте факультет, курс и номер группы.", show_alert=True
        )
        return

    await callback.message.edit_text(f"✅ Материал сохранён для групп: {saved}")
    await state.clear()
    await callback.answer()
