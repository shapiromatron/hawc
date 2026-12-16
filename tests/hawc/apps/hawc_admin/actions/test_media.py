from hashlib import blake2b

import pandas as pd
import pytest
from django.urls import reverse

from hawc.apps.hawc_admin.actions import media_metadata_report

ROOT_URI = "https://example.com"
COLUMNS = [
    "name",
    "extension",
    "full_path",
    "hash",
    "uri",
    "media_preview",
    "size_mb",
    "created",
    "modified",
]


@pytest.fixture
def media_files(media_root):
    """A few files, including one in a nested directory, and an empty directory."""
    (media_root / "empty-dir").mkdir()
    nested = media_root / "assessment" / "images"
    nested.mkdir(parents=True)
    first = media_root / "first.txt"
    first.write_text("hello\n")
    second = nested / "second.PNG"
    second.write_bytes(b"x" * 2048)
    return first, second


class TestMediaMetadataReport:
    def test_empty(self, media_root):
        df = media_metadata_report(ROOT_URI)
        assert isinstance(df, pd.DataFrame)
        assert df.empty

    def test_report(self, media_files):
        first, _ = media_files
        df = media_metadata_report(ROOT_URI)
        assert list(df.columns) == COLUMNS
        # directories are not included
        assert sorted(df.name) == ["first.txt", "second.PNG"]

        row = df[df.name == "first.txt"].iloc[0]
        assert row.extension == ".txt"
        assert row.full_path == str(first)
        assert row.hash == blake2b(b"hello\n").hexdigest()
        assert row.uri == f"{ROOT_URI}/media/first.txt"
        assert row.size_mb == pytest.approx(6 / 1024 / 1024)
        stat = first.stat()
        assert row.created == pd.Timestamp(stat.st_ctime, unit="s")
        assert row.modified == pd.Timestamp(stat.st_mtime, unit="s")

    def test_nested(self, media_files):
        second = media_files[1]
        df = media_metadata_report(ROOT_URI)
        row = df[df.name == "second.PNG"].iloc[0]
        assert row.extension == ".PNG"
        assert row.full_path == str(second)
        assert row.uri == f"{ROOT_URI}/media/assessment/images/second.PNG"
        assert row.size_mb == pytest.approx(2048 / 1024 / 1024)

    def test_media_preview(self, media_files):
        df = media_metadata_report(ROOT_URI)
        preview = ROOT_URI + reverse("admin_media_preview")
        row = df[df.name == "first.txt"].iloc[0]
        assert row.media_preview == f"{preview}?item=first.txt"
        # paths are relative to the media root, and escaped
        row = df[df.name == "second.PNG"].iloc[0]
        assert row.media_preview == f"{preview}?item=assessment%2Fimages%2Fsecond.PNG"

    def test_sorted_newest_first(self, media_files):
        df = media_metadata_report(ROOT_URI)
        assert df.created.is_monotonic_decreasing
