import hashlib
from types import SimpleNamespace

import pytest

from services import LoadFileService


@pytest.mark.parametrize(
    ("faculty", "raw", "expected"),
    [
        ("ИАИТ", "108", "ИАИТ108"),
        ("ИАИТ", "иаит-108", "ИАИТ108"),
        ("ИНГТ", "211/ИС3", "ИНГТ211/ИС3"),
    ],
)
def test_normalize_group(faculty: str, raw: str, expected: str) -> None:
    assert LoadFileService.normalize_group(faculty, raw) == expected


async def test_file_hash_streams_chunks() -> None:
    class FakeBot:
        async def get_file(self, file_id: str) -> SimpleNamespace:
            return SimpleNamespace(file_path="path")

        async def download_file(self, file_path, destination=None, seek=True, **kwargs):
            for part in (b"ab", b"c"):
                destination.write(part)
            return destination

    expected = hashlib.sha256(b"abc").hexdigest()
    assert await LoadFileService.file_hash(FakeBot(), "file-id") == expected
