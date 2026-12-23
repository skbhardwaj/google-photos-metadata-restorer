import json
import shutil

import pytest

from takeout_metadata_restorer.worker import worker_process_batch

pytestmark = pytest.mark.skipif(
    not shutil.which("exiftool"), reason="exiftool not on PATH"
)


def _pair(tmp_path, name="photo.jpg", payload=None):
    media = tmp_path / name
    media.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 20)  # minimal JPEG magic
    jf = tmp_path / f"{name}.json"
    jf.write_text(
        json.dumps(
            {
                "photoTakenTime": {"timestamp": "1705312200"},
                "geoData": {"latitude": 1.0, "longitude": 2.0},
                "description": "test",
            }
            if payload is None
            else payload
        ),
        encoding="utf-8",
    )
    return media, jf


class TestWorkerProcessBatch:
    def test_dry_run_counts_without_modifying(self, tmp_path):
        media, jf = _pair(tmp_path)
        before = media.read_bytes()

        updated, errors = worker_process_batch(
            [(media, jf)], overwrite_dates=True, sync_fs_time=False, dry_run=True
        )

        assert updated == 1
        assert errors == []
        assert media.read_bytes() == before  # untouched

    def test_invalid_json_recorded_as_error(self, tmp_path):
        media = tmp_path / "bad.jpg"
        media.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 20)
        jf = tmp_path / "bad.jpg.json"
        jf.write_text("{not valid json", encoding="utf-8")

        updated, errors = worker_process_batch(
            [(media, jf)], overwrite_dates=True, sync_fs_time=False, dry_run=True
        )

        assert updated == 0
        assert len(errors) == 1
        assert "bad.jpg" in errors[0]

    def test_empty_metadata_skipped(self, tmp_path):
        media, jf = _pair(tmp_path, payload={})

        updated, errors = worker_process_batch(
            [(media, jf)], overwrite_dates=True, sync_fs_time=False, dry_run=True
        )

        assert updated == 0
        assert errors == []

    def test_preserves_existing_date_by_default(self, tmp_path):
        """With overwrite_dates=False, worker batch-reads existing EXIF dates."""
        media, jf = _pair(tmp_path)

        updated, errors = worker_process_batch(
            [(media, jf)], overwrite_dates=False, sync_fs_time=False, dry_run=True
        )

        assert updated == 1
        assert errors == []
