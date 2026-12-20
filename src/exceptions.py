class ScheduleFetchError(Exception):
    """Не удалось получить ответ от сервера. Попробуй позже"""


class StorageNotConfigured(RuntimeError):
    """Не задан STORAGE_CHAT_ID — файлам некуда сохраняться."""


class GroupNotFoundError(Exception):
    """Не найдена группа в базе, нарушение Foreign Key"""


class SubjectNotFoundError(Exception):
    """Предмет не найден для выбранной группы"""


class FileHashError(Exception):
    """Не удалось скачать файл для расчёта хэша"""


class DuplicateMaterialError(Exception):
    """Материал с таким хэшем уже загружен для этой группы"""
