import os
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from pprint import pp
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from loguru import logger

CURRENT_FILE_PATH = Path(__file__).resolve()
SRC_DIR = next(p for p in CURRENT_FILE_PATH.parents if p.name == "src")
DOTENV_PATH = SRC_DIR.parent / ".env"


@dataclass
class WeekState:
    week: int = 0


TZ_SAMARA = ZoneInfo("Europe/Samara")

FACULTIES = [
    "ИАИТ",
    "ВБШ",
    "ИИЭГО",
    "ИНГТ",
    "ИТФ",
    "СПО",
    "СТФ",
    "ТЭФ",
    "ФАД",
    "ФММТ",
    "ФПГС",
    "ХТФ",
    "ЭТФ",
]


USEFUL_LINKS: dict[str, str] = {
    # 📚 Учёба и официальные сервисы
    "https://lk.samgtu.ru": (
        "Личный кабинет студента — баллы, зачётки, долги и накопительная система."
    ),
    "https://samgtu.ru": ("Официальный сайт СамГТУ — приказы на стипендии, деканаты и документы."),
    "https://elib.samgtu.ru": (
        "Электронная библиотека (ЭБС) — методички к лабам, учебники и ГОСТы."
    ),
    # 🏛 Студенческая жизнь и помощь
    "https://samgtu.ru/social/social-politics-profkom": (
        "Профком студентов СамГТУ — матпомощь, путевки в лагеря, льготы и защита прав."
    ),
    "https://samgtu.ru/contacts": (
        "Контакты, карта и  адреса корпусов — чтобы не перепутать. "
        "Здесь же реквизиты для оплаты обучения."
    ),
    # ⚙️ Проект
    "https://t.me/Zeufo": (
        "Обратная связь — сообщить об ошибке в расписании или предложить фичу.\nМожно анонимно через /feedback"
    ),
    "https://t.me/pod_samgtu": ("Паблик ТГ с чатами факультетов. Вопросы об обучение и прочие"),
}


def spy(func):
    @wraps(func)
    async def wrapper(*args, **kwargs):
        print(f"\n>>> [CALL] {func.__name__}")
        if args:
            print("  ARGS:", args)
        if kwargs:
            print("  KWARGS:", kwargs)

        try:
            result = await func(*args, **kwargs)
            print(f"<<< [{func.__name__}] RETURNED ({type(result)}):")
            pp(result)
            return result
        except Exception as e:
            print(f"!!! [{func.__name__}] FAILED WITH ERROR: {type(e).__name__}: {e}")
            raise  # Пробрасываем ошибку дальше, чтобы не ломать логику

    return wrapper


try:
    load_dotenv(dotenv_path=DOTENV_PATH)

    DBNAME = os.getenv("DB_NAME")
    USER = os.getenv("DB_USER")
    PASSWORD = os.getenv("DB_PASSWORD")
    HOST = os.getenv("DB_HOST")
    PORT = os.getenv("DB_PORT", "5432")

    BOT_TOKEN = os.environ["TEST_BOT_TOKEN"]
    PROXY_LINK = os.environ["PROXY_LINK"]

    ALL_GROUPS_LINK = "https://samgtu.ru/students/getgrouplist?Course={course}&Faculty={faculty}"
    SITE_LINK = "https://samgtu.ru/students/schedule"
    SCHD_LINK = "https://samgtu.ru/students/getschedule?GroupID={groupid}&WeekNumber={weeknumber}"
    GITHUB_LINK = os.getenv("GITHUB_LINK", "неуказано")
    ADMIN_ID = int(os.getenv("ADMIN_ID"))  # type: ignore
    CONVERT_BOT_USERNAME = os.getenv("CONVERT_BOT_USERNAME", "не указан")

    # chat_id канала/чата, куда бот складывает присланные студентами файлы
    _storage_chat_id = os.getenv("STORAGE_CHAT_ID")
    STORAGE_CHAT_ID = int(_storage_chat_id) if _storage_chat_id else None

    # IPv6-адрес (::1) в URL должен быть в квадратных скобках
    _host_in_url = HOST or ""
    if ":" in _host_in_url and not _host_in_url.startswith("["):
        _host_in_url = f"[{_host_in_url}]"
    DATABASE_URL = f"postgresql+asyncpg://{USER}:{PASSWORD}@{_host_in_url}:{PORT}/{DBNAME}"

except Exception as e:
    logger.error(f"Cant load .env data {e}", exc_info=True)
    raise RuntimeError
