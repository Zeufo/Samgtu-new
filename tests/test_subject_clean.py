from parse import pick_subjects_from_schedules
from parse.parser import subject_from_lesson


def test_subject_from_lesson_strips_junk() -> None:
    assert subject_from_lesson("Философия Moodle ауд. 101") == "Философия"
    assert (
        subject_from_lesson("Экономика Личный кабинет обучающегося ауд. 202")
        == "Экономика"
    )
    assert subject_from_lesson("Moodle ауд. 1") == ""
    assert subject_from_lesson("Личный кабинет обучающегося") == ""


async def test_pick_subjects_skips_junk() -> None:
    subjects: list[tuple[int, str]] = []
    schedule = [
        {
            "day_name": "Понедельник",
            "lessons": {
                "1": {"пара": "Философия Moodle ауд. 101"},
                "2": {"пара": "Moodle ауд. 102"},
            },
        }
    ]

    await pick_subjects_from_schedules(1, schedule, subjects)
    assert subjects == [(1, "Философия")]
