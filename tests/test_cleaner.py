import pytest

from parse import clean_schedule, faculties_formatter, pick_subjects_from_schedules


def test_faculties_formatter():
    with pytest.raises(RuntimeError):
        assert faculties_formatter("")


async def test_pick_subjects_from_schedules() -> None:
    result: list[tuple[int, str]] = []
    schedule = [
        {
            "lessons": {
                "1": {"пара": "Физика (ЛАБ) ауд. 205"},
                "2": {"пара": "Физика (лекция) ауд. 101"},
                "3": {"пара": "Высшая математика (практика) ауд. 12"},
                "4": {"пара": "Выходной"},
            }
        }
    ]

    await pick_subjects_from_schedules(7, schedule, result)

    assert result == [(7, "Физика"), (7, "Физика"), (7, "Высшая математика")]


async def test_clean_schedule():
    assert await clean_schedule(None) == []
    assert await clean_schedule("") == []
