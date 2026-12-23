import asyncio
from contextlib import suppress
from typing import cast

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramNetworkError
from aiogram.filters import Command
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Document, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from config import ADMIN_ID, CONVERT_BOT_USERNAME, FACULTIES
from database import MATERIAL_TYPE_BY_LABEL, MaterialStatus, MaterialType
from exceptions import (
    DuplicateMaterialError,
    FileHashError,
    GroupNotFoundError,
    StorageNotConfigured,
    SubjectNotFoundError,
)
from services import LoadFileService, ModerationCB, UserService
from utils import FileSizeMiddleware, InaccessibleMessageMiddleware, normalize_button_text

router = Router(name=__name__)
router.callback_query.middleware(InaccessibleMessageMiddleware())
router.message.middleware(FileSizeMiddleware())

class UploadFileStates(StatesGroup):
    card = State()
    waiting_input = State()


class EditFieldCB(CallbackData, prefix="edit"):
    field: str


class SetOptionCB(CallbackData, prefix="set"):
    field: str
    value: str


DEFAULT_DATA = {
    "group": "Не указана",
    "subject": "Не выбран",
    "description": "Без описания",
    "doc_type": MaterialType.LAB.label,
    "year": "2026",
    "file_id": None,
    "file_unique_id": None,
}

PROMPTS = {
    "description": "Введите описание работы:",
    "year": "Введите год (например: 2026):",
    "file_id": (
        "📌 Принимаются: готовые работы в формате PDF/Word (doc/docx)\n"
        "❌ Не нужно присылать: методички, учебники, пустые файлы, архивы и изображения"
    ),
}

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
ALLOWED_EXTENSIONS = (".pdf", ".doc", ".docx")


def _is_allowed_document(document: Document) -> bool:
    if document.mime_type in ALLOWED_MIME_TYPES:
        return True
    return (document.file_name or "").lower().endswith(ALLOWED_EXTENSIONS)


def _is_upload_button(text: str | None) -> bool:
    return normalize_button_text(text) == "ЗАГРУЗИТЬФАЙЛ"


def _shorten(text: str, limit: int = 40) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def build_card(form: dict) -> tuple[str, InlineKeyboardMarkup]:
    file_status = "✅ Прикреплён" if form.get("file_id") else "❌ Не загружен"
    text = (
        "📤 <b>Загрузка материала</b>\n\n"
        f"🏛 <b>Факультет:</b> {form['faculty']}\n"
        f"🎓 <b>Курс:</b> {form['course']}\n"
        f"👥 <b>Группа:</b> {form['group'].removeprefix(form['faculty'])}\n\n"
        f"📚 <b>Предмет:</b> {form['subject']}\n"
        f"📝 <b>Описание:</b> {form['description']}\n"
        f"📌 <b>Тип:</b> {form['doc_type']}\n"
        f"📅 <b>Год:</b> {form['year']}\n\n"
        f"📎 <b>Файл:</b> {file_status}\n"
    )

    kb = InlineKeyboardBuilder()
    kb.button(text="🏛 Факультет", callback_data=EditFieldCB(field="faculty"))
    kb.button(text="🎓 Курс", callback_data=EditFieldCB(field="course"))
    kb.button(text="👥 Группа", callback_data=EditFieldCB(field="group"))
    kb.button(text="📚 Предмет", callback_data=EditFieldCB(field="subject"))
    kb.button(text="📝 Описание", callback_data=EditFieldCB(field="description"))
    kb.button(text=f"📌 Тип: {form['doc_type']}", callback_data=EditFieldCB(field="doc_type"))
    kb.button(text="📅 Год", callback_data=EditFieldCB(field="year"))
    kb.button(text="📎 Загрузить файл", callback_data=EditFieldCB(field="file_id"))
    kb.button(text="✅ Сохранить и отправить", callback_data="submit_form")
    kb.button(text="❌ Отмена", callback_data="cancel_form")
    kb.adjust(2, 2, 2, 2, 1, 1)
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


async def _delete_later(message: Message, delay: int = 5) -> None:
    await asyncio.sleep(delay)
    with suppress(Exception):
        await message.delete()


async def _notify_user(message: Message, text: str, delay: int = 5) -> None:
    with suppress(Exception):
        await message.delete()
    warn = await message.answer(text)
    asyncio.create_task(_delete_later(warn, delay))


@router.message(UploadFileStates.card)
async def on_card_unexpected_message(message: Message) -> None:
    with suppress(Exception):
        await message.delete()


@router.message(UploadFileStates.waiting_input)
async def on_user_input(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    field = data.get("editing_field")
    form = data.get("form")
    card_msg_id = data.get("card_msg_id")

    if message.bot is None:
        return

    if None in (field, form, card_msg_id):
        await state.clear()
        await _notify_user(message, "Форма устарела, начните заново: /upload")
        return

    match field:
        case "file_id":
            document = message.document
            if document is None or not _is_allowed_document(document):
                await _notify_user(
                    message,
                    "Пожалуйста, отправьте файл PDF или Word (doc/docx).\n"
                    f"Для конвертации изображений используйте наш бот {CONVERT_BOT_USERNAME}",
                )
                return
            form["file_id"] = document.file_id  # type:ignore
            form["file_unique_id"] = document.file_unique_id  # type:ignore
        case "year":
            value = (message.text or "").strip()
            if not value.isdigit():
                await _notify_user(message, "Введите год числом, например: 2026")
                return
            form["year"] = value  # type:ignore
        case _:
            value = (message.text or "").strip()
            if not value or value.startswith("/"):
                await _notify_user(message, "Пожалуйста, отправьте текстовое сообщение.")
                return
            form[field] = value  # type:ignore

    # Убираем сообщение пользователя, чтобы чат оставался чистым.
    with suppress(Exception):
        await message.delete()

    await state.set_state(UploadFileStates.card)
    await state.update_data(form=form)

    text, markup = build_card(form)  # type:ignore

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


@router.message(Command("upload", ignore_case=True))
@router.message(F.text.func(_is_upload_button))
async def cmd_upload(message: Message, state: FSMContext, session: AsyncSession) -> None:
    """Начинает загрузку материала, подставляя данные студента из регистрации."""
    await state.clear()
    with suppress(Exception):
        await message.delete()
    logger.info(
        "materials: upload_started user_id={}",
        message.from_user.id if message.from_user else None,
    )

    user_data = await UserService.get_user_full_study_info(session, message.chat.id)
    if user_data is None:
        await message.answer("Пожалуйста, пройдите регистрацию\n/start")
        return

    faculty, course, group = user_data
    form = DEFAULT_DATA.copy()
    form["faculty"] = faculty
    form["course"] = str(course)
    form["group"] = group.removeprefix(faculty)

    text, markup = build_card(form)
    sent = await message.answer(text, reply_markup=markup, parse_mode="HTML")
    await state.set_state(UploadFileStates.card)
    await state.update_data(form=form, card_msg_id=sent.message_id)

@router.callback_query(EditFieldCB.filter())
async def on_edit_field(
    callback: CallbackQuery,
    callback_data: EditFieldCB,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    form = await _form_or_alert(callback, state)
    if form is None:
        return

    message = cast(Message, callback.message)

    match callback_data.field:
        case "doc_type":
            types = list(MaterialType)
            current = MATERIAL_TYPE_BY_LABEL.get(form["doc_type"], types[0])
            form["doc_type"] = types[(types.index(current) + 1) % len(types)].label
            await state.update_data(form=form)
            await _render_card(message, form)
        case "course":
            options = [(str(c), f"{c} курс") for c in range(1, 7)]
            await _render_options(message, "course", options, "Выберите курс:", (3, 3, 1))
        case "faculty":
            options = [(faculty, faculty) for faculty in FACULTIES]
            await _render_options(message, "faculty", options, "Выберите факультет:", (2,))
        case "group":
            groups = await LoadFileService(session).get_groups(
                form["faculty"], int(form["course"])
            )
            if not groups:
                await callback.answer(
                    "Для выбранного факультета и курса нет групп", show_alert=True
                )
                return

            options = [
                (str(index), group.removeprefix(form["faculty"]))
                for index, group in enumerate(groups)
            ]
            await _render_options(message, "group", options, "Выберите группу:", (2,))
        case "subject":
            if form["group"] == "Не указана":
                await callback.answer("Сначала выберите группу", show_alert=True)
                return

            try:
                subjects = await LoadFileService(session).get_subjects(
                    form["faculty"], form["group"], int(form["course"])
                )
            except GroupNotFoundError:
                await callback.answer(
                    "Группа не найдена. Проверьте факультет, курс и номер группы.",
                    show_alert=True,
                )
                return
            except ValueError:
                await callback.answer("Некорректные данные формы", show_alert=True)
                return

            if not subjects:
                await callback.answer(
                    "Для этой группы нет предметов.\n"
                    "Уверены, что они есть? Напишите администратору через /feedback",
                    show_alert=True,
                )
                return

            options = [(str(index), _shorten(subject)) for index, subject in enumerate(subjects)]
            await _render_options(message, "subject", options, "Выберите предмет:", (2,))
        case ("description" | "year" | "file_id") as field:
            kb = InlineKeyboardBuilder()
            kb.button(text="❌ Отмена", callback_data="back_to_card")
            await message.edit_text(PROMPTS[field], reply_markup=kb.as_markup())
            await state.set_state(UploadFileStates.waiting_input)
            await state.update_data(editing_field=field)
        case _:
            await callback.answer("Неизвестное поле", show_alert=True)
            return

    await callback.answer()


@router.callback_query(SetOptionCB.filter())
async def on_set_option(
    callback: CallbackQuery,
    callback_data: SetOptionCB,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    form = await _form_or_alert(callback, state)
    if form is None:
        return

    message = cast(Message, callback.message)

    if callback_data.field == "subject":
        try:
            subjects = await LoadFileService(session).get_subjects(
                form["faculty"], form["group"], int(form["course"])
            )
            form["subject"] = subjects[int(callback_data.value)]
        except (GroupNotFoundError, ValueError, IndexError):
            await callback.answer(
                "Не удалось выбрать предмет, откройте список заново",
                show_alert=True,
            )
            return
    elif callback_data.field == "group":
        groups = await LoadFileService(session).get_groups(form["faculty"], int(form["course"]))
        try:
            form["group"] = groups[int(callback_data.value)].removeprefix(form["faculty"])
        except (ValueError, IndexError):
            await callback.answer(
                "Не удалось выбрать группу, откройте список заново",
                show_alert=True,
            )
            return
        form["subject"] = DEFAULT_DATA["subject"]
    else:
        form[callback_data.field] = callback_data.value
        if callback_data.field in {"faculty", "course"}:
            form["group"] = DEFAULT_DATA["group"]
            form["subject"] = DEFAULT_DATA["subject"]

    await state.update_data(form=form)
    await _render_card(message, form)
    await callback.answer()


@router.callback_query(F.data == "cancel_form")
async def on_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    message = cast(Message, callback.message)
    await state.clear()
    await message.edit_text(
        "❌ Загрузка материала отменена",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[]),
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_card")
async def on_back(callback: CallbackQuery, state: FSMContext) -> None:
    form = await _form_or_alert(callback, state)
    if form is None:
        return

    message = cast(Message, callback.message)
    await state.set_state(UploadFileStates.card)
    await _render_card(message, form)
    await callback.answer()



@router.callback_query(F.data == "submit_form")
async def on_submit(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    form = await _form_or_alert(callback, state)
    if form is None or callback.bot is None:
        return

    # 1. Валидация обязательных полей (порядок сохраняем)
    validations = [
        (not form.get("file_id"), "Сначала загрузите файл!"),
        (form.get("group") in (None, "Не указана"), "Сначала выберите группу"),
        (form.get("subject") in (None, "Не выбран"), "Выберите предмет!"),
    ]
    for condition, alert_text in validations:
        if condition:
            await callback.answer(alert_text, show_alert=True)
            return

    # 2. Безопасное приведение типов и проверка целостности формы
    try:
        data = {
            "faculty": form["faculty"],
            "group": form["group"],
            "course": int(form["course"]),
            "subject": form["subject"],
            "description": form["description"],
            "doc_type": form["doc_type"],
            "year": int(form["year"]),
            "file_id": form["file_id"],
            "file_unique_id": form["file_unique_id"],
        }
        if any(v is None for v in data.values()):
            raise ValueError("Не все поля заполнены")
    except (KeyError, ValueError, TypeError) as e:
        logger.warning("materials: некорректная форма — {}", e)
        await callback.answer("Некорректная форма заполнения", show_alert=True)
        return

    # 3. Сохранение с компактным перехватом ошибок
    admin_error_msg = None
    try:
        await LoadFileService(session).save_material(
            bot=callback.bot,
            user_id=callback.from_user.id,
            **data,
        )
    except StorageNotConfigured:
        admin_error_msg = "Хранилище не настроено: задайте STORAGE_CHAT_ID"
    except TelegramAPIError as e:
        detail = type(e).__name__ if isinstance(e, TelegramNetworkError) else str(e)
        logger.warning("materials: не удалось переслать файл в хранилище ({})", type(e).__name__)
        admin_error_msg = f"Не удалось переслать файл в хранилище: {detail}"
    except FileHashError as e:
        logger.exception("materials: не удалось получить хэш файла")
        admin_error_msg = f"Не удалось скачать файл для хэша: {e}"
    except GroupNotFoundError:
        logger.exception("Нарушение FK, нельзя добавить группу")
        await callback.answer("Группа не найдена. Проверьте данные", show_alert=True)
        return
    except DuplicateMaterialError:
        await callback.answer("Такая работа уже загружена", show_alert=True)
        return
    except SubjectNotFoundError:
        logger.exception("materials: предмет не найден для группы")
        await callback.answer("Предмет не найден для выбранной группы", show_alert=True)
        return
    except Exception:
        logger.exception("materials: непредвиденная ошибка при сохранении")
        await callback.answer("Попробуйте позже, непредвиденная ошибка", show_alert=True)
        return

    # Обработка системных ошибок (пользователю — общее сообщение, админу — детали)
    if admin_error_msg:
        await callback.answer("Попробуйте позже, непредвиденная ошибка", show_alert=True)
        await callback.bot.send_message(chat_id=ADMIN_ID, text=admin_error_msg)
        return

    # 4. Успешный сценарий
    message = cast(Message, callback.message)
    await message.edit_text(
        "✅ Материал отправлен на модерацию",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[]),
    )
    await state.clear()
    await callback.answer()


@router.callback_query(ModerationCB.filter())
async def on_moderate(
    callback: CallbackQuery, callback_data: ModerationCB, session: AsyncSession
) -> None:
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Только для администратора", show_alert=True)
        return

    match callback_data.action:
        case "accept":
            status = MaterialStatus.ACCEPTED
            mark = "✅ Принято"
        case "decline":
            status = MaterialStatus.DECLINED
            mark = "❌ Отклонено"
        case _:
            await callback.answer("Неизвестное действие", show_alert=True)
            return

    if not await LoadFileService(session).set_status(callback_data.material_id, status):
        await callback.answer("Материал уже обработан или не найден", show_alert=True)
        return

    logger.info(
        "materials: moderated material_id={} action={}",
        callback_data.material_id,
        callback_data.action,
    )

    message = cast(Message, callback.message)
    caption = f"{message.caption or ''}\n\n{mark}".strip()[:1024]
    with suppress(TelegramBadRequest):
        await message.edit_caption(
            caption=caption, reply_markup=InlineKeyboardMarkup(inline_keyboard=[])
        )
    await callback.answer(mark)
