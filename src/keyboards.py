from aiogram.types import KeyboardButton
from aiogram.utils.keyboard import ReplyKeyboardBuilder

schedule_kb = ReplyKeyboardBuilder()
admit_decline_kb = ReplyKeyboardBuilder()
settings_kb = ReplyKeyboardBuilder()

schedule_kb.add(KeyboardButton(text="На сегодня"))
schedule_kb.add(KeyboardButton(text="На завтра"))
schedule_kb.add(KeyboardButton(text="На неделю"))
schedule_kb.add(KeyboardButton(text="На след. неделю"))
schedule_kb.add(KeyboardButton(text="Дополнительно"))
schedule_kb.adjust(2, 2, 1)

admit_decline_kb.add(KeyboardButton(text="Да"))
admit_decline_kb.add(KeyboardButton(text="Нет"))


settings_kb.add(
    # Ряд 1: Главные функции (Core Value) — ради чего пришли
    KeyboardButton(text="📚 Архив работ"),
    KeyboardButton(text="📤 Загрузить файл"),

    # Ряд 2: Контекст пользователя и полезное
    KeyboardButton(text="👥 Изменить группу"),
    KeyboardButton(text="🔗 Полезные ссылки"),

    # Ряд 3: Обратная связь и информация (низкий приоритет)
    KeyboardButton(text="💬 Отзыв / идея"),
    KeyboardButton(text="ℹ️ О нас"),

    # Ряд 4: Безопасный выход
    KeyboardButton(text="⬅️ Назад"),
)

settings_kb.adjust(2, 2, 2, 1)
