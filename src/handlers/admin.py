from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from config import ADMIN_ID
from services import (
    NotifyUsers,
    UserService,
    count_active_users,
    get_usage_stats,
)

# /help and /github
router = Router(name=__name__)


class AdminCommands(StatesGroup):
    waiting_for_command = State()
    waiting_for_id = State()


async def is_user_admin(message: Message) -> bool:
    if message.chat.id == ADMIN_ID:
        return True
    else:
        await message.answer("Только для администратора.")
        return False


@router.message(Command("admin_count", ignore_case=True))
async def count_users(message: Message) -> None:
    if not await is_user_admin(message):
        return
    users = await count_active_users()
    await message.answer(str(users))


def _stats_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")]]
    )


def _format_stats(stats: dict[str, int]) -> str:
    return (
        "📊 <b>Статистика бота</b>\n\n"
        f"DAU (сегодня): {stats['dau']}\n"
        f"WAU (7 дней): {stats['wau']}\n"
        f"MAU (30 дней): {stats['mau']}\n"
        f"Всего зарегистрировано: {stats['total_users']}"
    )


@router.message(Command("admin_stats", ignore_case=True))
async def admin_stats(message: Message, session: AsyncSession) -> None:
    if not await is_user_admin(message):
        return
    stats = await get_usage_stats(session)
    await message.answer(_format_stats(stats), parse_mode="HTML", reply_markup=_stats_kb())


@router.callback_query(F.data == "admin_stats")
async def admin_stats_callback(callback: CallbackQuery, session: AsyncSession) -> None:
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Только для администратора.", show_alert=True)
        return
    stats = await get_usage_stats(session)
    if isinstance(callback.message, Message):
        await callback.message.answer(
            _format_stats(stats), parse_mode="HTML", reply_markup=_stats_kb()
        )
    await callback.answer()


admin_commands = """
1./admin_commands
2./admin_send_everyone
3./admin_count
4./admin_send_one
5./admin_stats
"""


@router.message(Command("admin_commands", ignore_case=True))
async def admin_commands_list(message: Message) -> None:
    if not await is_user_admin(message):
        return
    await message.answer(admin_commands, reply_markup=_stats_kb())


@router.message(Command("admin_send_everyone", ignore_case=True))
async def send_everyone(message: Message, state: FSMContext) -> None:
    if not await is_user_admin(message):
        return

    await message.answer("Введите сообщение (exit для отмены)")
    await state.set_state(AdminCommands.waiting_for_command)


@router.message(Command("admin_send_one", ignore_case=True))
async def send_one(message: Message, state: FSMContext) -> None:
    if not await is_user_admin(message):
        return

    await message.answer("Введите айди (exit для отмены)")
    await state.set_state(AdminCommands.waiting_for_id)


@router.message(AdminCommands.waiting_for_id)
async def get_target_id(message: Message, state: FSMContext) -> None:
    if message.text == "exit":
        await message.answer("Отменено")
        await state.clear()
        return

    if message.text:
        target_id = [int(message.text)]
        await state.update_data(target_id=target_id)
        await state.set_state(AdminCommands.waiting_for_command)


@router.message(AdminCommands.waiting_for_command)
async def send_message(message: Message, state: FSMContext, bot: Bot) -> None:
    if message.text == "exit":
        await message.answer("Отменено.")
        await state.clear()
        return

    data = await state.get_data()
    notify = NotifyUsers(bot)
    users = data.get("target_id", None)

    if not users:
        users = await UserService.get_all_users()

    await notify.send(users, message.text, bot)  # type:ignore
    await message.answer("Отправлено")
    await state.clear()


@router.message(Command("admin_send_specific", ignore_case=True))
async def info(message: Message) -> None:
    pass
