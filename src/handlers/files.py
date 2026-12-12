from threading import excepthook

import aiohttp
import bs4
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from loguru import logger

from config import FACULTIES, SITE_LINK, WeekState
from database import close_db


class UploadFileStates(StatesGroup):
    waiting = State()


router = Router(name=__name__)


async def get_current_week_int(session: aiohttp.ClientSession) -> None:
    try:
        ...
    except Exception:
        ...


@router.message(Command("Загрузить файл"), ignore_case=True)
@router.message(F.text.func(lambda t: t and t.replace(" ", "").upper() in {"ЗАГРУЗИТЬФАЙЛ"}))
async def upload_file(message: Message) -> None:
    try:
        ...

    except Exception as e:
        logger.warning(f"something went frong in upload_file handler {e}")
        await message.answer("Что-то пошло не так. попробуйте позже")


router = Router()


# CallbackData для навигации по карточке
class EditFieldCB(CallbackData, prefix="edit"):
    field: str


class SetOptionCB(CallbackData, prefix="set"):
    field: str
    value: str


# Значения по умолчанию
DEFAULT_DATA = {
    "faculty": "Не выбран",
    "subject": "Не выбран",
    "group": "Не указана",
    "course": "1",
    "title": "Без названия",
    "doc_type": "Лаба",
    "file_id": None,
}


# --- Генератор текста и клавиатуры главной карточки ---
def build_card(data: dict) -> tuple[str, InlineKeyboardMarkup]:
    file_status = "✅ Прикреплен" if data.get("file_id") else "❌ Не загружен"
    text = (
        f"📄 <b>Загрузка материала</b>\n\n"
        f"🏛 <b>Факультет:</b> {data['faculty']}\n"
        f"👥 <b>Группы:</b> {data['group']}\n"
        f"🎓 <b>Курс:</b> {data['course']}\n"
        f"📝 <b>Название:</b> {data['title']}\n"
        f"📌 <b>Тип:</b> {data['doc_type']}\n"
        f"📅 <b>Год:</b> {data['year']}\n"
        f"📎 <b>Файл:</b> {file_status}"
    )

    kb = InlineKeyboardBuilder()
    kb.button(text="🏛 Факультет", callback_data=EditFieldCB(field="faculty"))
    kb.button(text="👥 Группы", callback_data=EditFieldCB(field="group"))
    kb.button(text="🎓 Курс", callback_data=EditFieldCB(field="course"))
    kb.button(text="📝 Название", callback_data=EditFieldCB(field="title"))
    kb.button(text=f"📌 Тип: {data['doc_type']}", callback_data=EditFieldCB(field="doc_type"))
    kb.button(text="📅 Год", callback_data=EditFieldCB(field="year"))
    kb.button(text="📎 Загрузить файл", callback_data=EditFieldCB(field="file_id"))
    kb.button(text="✅ Сохранить и отправить", callback_data="submit_form")
    kb.adjust(2, 2, 2, 1, 1)  # Сетка кнопок

    return text, kb.as_markup()


# 1. Запуск формы
@router.message(Command("upload"))
async def cmd_upload(message: Message, state: FSMContext) -> None:
    await state.clear()
    data = DEFAULT_DATA.copy()
    text, markup = build_card(data)
    sent = await message.answer(text, reply_markup=markup, parse_mode="HTML")
    # Запоминаем ID сообщения карточки, чтобы потом его редактировать
    await state.update_data(form=data, card_msg_id=sent.message_id)


# 2. Обработка кликов по полям карточки
@router.callback_query(EditFieldCB.filter())
async def on_edit_field(callback: CallbackQuery, callback_data: EditFieldCB, state: FSMContext):

    if not isinstance(callback.message, Message):
        await callback.answer("сообщение устарело или удалено", show_alert=True)
        return

    field = callback_data.field
    state_data = await state.get_data()
    form = state_data["form"]

    match field:
        case "doc_type":
            ...

    # А) Переключатель в 1 клик (Тип)
    if field == "doc_type":
        form["doc_type"] = "Лекция" if form["doc_type"] == "Лаба" else "Лаба"
        await state.update_data(form=form)
        text, markup = build_card(form)
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
        await callback.answer()
        return

    # Б) Подменю выбора кнопками (например, Курс или Факультет)
    if field == "course":
        kb = InlineKeyboardBuilder()
        for c in ["1", "2", "3", "4", "5", "6"]:
            kb.button(text=f"{c} курс", callback_data=SetOptionCB(field="course", value=c))
        kb.button(text="⬅️ Назад", callback_data="back_to_card")
        kb.adjust(3, 3, 1)
        await callback.message.edit_text("Выберите курс:", reply_markup=kb.as_markup())
        await callback.answer()
        return

    if field == "faculty":
        kb = InlineKeyboardBuilder()
        for fac in FACULTIES:
            kb.button(text=fac, callback_data=SetOptionCB(field="faculty", value=fac))
        kb.button(text="⬅️ Назад", callback_data="back_to_card")
        kb.adjust(2, 2, 1)
        await callback.message.edit_text("Выберите факультет:", reply_markup=kb.as_markup())
        await callback.answer()
        return

    # В) Поля, где нужно ввести текст или отправить файл (title, group, year, file_id)
    prompts = {
        "group": "Введите номера групп (например: ИВТ-21, ИВТ-22):",
        "title": "Введите название работы:",
        "year": "Введите год (например: 2025):",
        "file_id": "Пришлите файл (документ):",
    }
    await state.set_state(FormState.waiting_input)
    await state.update_data(editing_field=field)

    kb = InlineKeyboardBuilder()
    kb.button(text="❌ Отмена", callback_data="back_to_card")
    await callback.message.edit_text(prompts[field], reply_markup=kb.as_markup())
    await callback.answer()


# 3. Выбор значения из подменю (курс / факультет)
@router.callback_query(SetOptionCB.filter())
async def on_set_option(callback: CallbackQuery, callback_data: SetOptionCB, state: FSMContext):
    state_data = await state.get_data()
    form = state_data["form"]
    form[callback_data.field] = callback_data.value
    await state.update_data(form=form)

    text, markup = build_card(form)
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


# 4. Кнопка "Назад" / "Отмена"
@router.callback_query(F.data == "back_to_card")
async def on_back(callback: CallbackQuery, state: FSMContext):
    await state.set_state(None)  # Сбрасываем ожидание ввода, но данные form остаются!
    state_data = await state.get_data()
    text, markup = build_card(state_data["form"])
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


# TODO:
# 1. вынеести логику в service
# 2. добавить middleware на Inaccess или deleted message
# 3. заменить конструкцию if на match case
# 4. подумать насчет сохранинения файлов и структуры базы
# 5. Прием текста или файла от пользователя


@router.message(FormState.waiting_input)
async def on_user_input(message: Message, state: FSMContext, bot: Bot):
    state_data = await state.get_data()
    field = state_data["editing_field"]
    form = state_data["form"]
    card_msg_id = state_data["card_msg_id"]

    if field == "file_id":
        if not message.document:
            await message.reply("Пожалуйста, отправьте именно файл (документом).")
            return
        form["file_id"] = message.document.file_id
    else:
        if not message.text:
            await message.reply("Пожалуйста, отправьте текстовое сообщение.")
            return
        form[field] = message.text

    # Удаляем сообщение юзера, чтобы чат оставался чистым
    try:
        await message.delete()
    except Exception:
        pass

    await state.set_state(None)
    await state.update_data(form=form)

    # Обновляем исходное сообщение с карточкой
    text, markup = build_card(form)
    await bot.edit_message_text(
        chat_id=message.chat.id,
        message_id=card_msg_id,
        text=text,
        reply_markup=markup,
        parse_mode="HTML",
    )


# 6. Финальная отправка
@router.callback_query(F.data == "submit_form")
async def on_submit(callback: CallbackQuery, state: FSMContext):
    state_data = await state.get_data()
    form = state_data["form"]

    if not form.get("file_id"):
        await callback.answer("Сначала загрузите файл!", show_alert=True)
        return

    # Здесь сохраняем form в БД...
    await callback.message.edit_text("✅ Материал успешно загружен!")
    await state.clear()
