class ScheduleFetchError(Exception):
    """Не удалось получить ответ от сервера. Попробуй позже"""


class StorageNotConfigured(RuntimeError):
    """Не задан STORAGE_CHAT_ID — файлам некуда сохраняться."""


class GroupNotFoundError(Exception):
    """Не найдена группа в базе, нарушение Foreign Key"""
