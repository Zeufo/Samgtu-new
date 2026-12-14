import pytest

from src.services.file_service import FileService


@pytest.mark.parametrize(
    ("faculty", "raw", "expected"),
    [
        ("ИАИТ", "108", "ИАИТ108"),
        ("ИАИТ", "иаит-108", "ИАИТ108"),
        ("ИНГТ", "211/ИС3", "ИНГТ211/ИС3"),
    ],
)
def test_normalize_group(faculty: str, raw: str, expected: str) -> None:
    assert FileService.normalize_group(faculty, raw) == expected
