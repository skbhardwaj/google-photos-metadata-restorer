import json
import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from takeout_metadata_restorer.worker import worker_process_batch

requires_exiftool = pytest.mark.skipif(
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
    @pytest.mark.parametrize(
        ("name", "header"),
        [("photo.dng", b"II*\x00"), ("photo.DNG", b"MM\x00*")],
    )
    def test_tiff_based_dng_is_written_directly(self, tmp_path, name, header):
        media, jf = _pair(tmp_path, name)
        media.write_bytes(header + b"\x00" * 20)
        helper = MagicMock()

        with (
            patch(
                "takeout_metadata_restorer.worker.exiftool.ExifToolHelper",
                return_value=helper,
            ),
            patch("takeout_metadata_restorer.worker.shutil.copyfile") as copyfile,
        ):
            updated, errors = worker_process_batch(
                [(media, jf)], overwrite_dates=True, sync_fs_time=False, dry_run=False
            )

        assert (updated, errors) == (1, [])
        assert helper.__enter__.return_value.set_tags.call_args.args[0] == [str(media)]
        copyfile.assert_not_called()

    def test_jpeg_mislabeled_as_dng_is_written_via_jpeg(self, tmp_path):
        media, jf = _pair(tmp_path, "photo.dng")
        temp = tmp_path / "photo.dng.tmp.jpg"
        helper = MagicMock()
        helper.__enter__.return_value.set_tags.side_effect = lambda files, **kwargs: (
            Path(files[0]).write_bytes(b"updated")
        )

        with patch(
            "takeout_metadata_restorer.worker.exiftool.ExifToolHelper",
            return_value=helper,
        ):
            updated, errors = worker_process_batch(
                [(media, jf)], overwrite_dates=True, sync_fs_time=False, dry_run=False
            )

        assert (updated, errors) == (1, [])
        assert helper.__enter__.return_value.set_tags.call_args.args[0] == [str(temp)]
        assert media.read_bytes() == b"updated"
        assert not temp.exists()

    def test_failed_existing_date_read_does_not_apply_json_dates(self, tmp_path):
        media, jf = _pair(tmp_path)
        helper = MagicMock()
        helper.__enter__.return_value.get_tags.side_effect = RuntimeError(
            "ExifTool read unavailable"
        )

        with (
            patch(
                "takeout_metadata_restorer.worker.exiftool.ExifToolHelper",
                return_value=helper,
            ),
            patch("takeout_metadata_restorer.worker.os.utime") as utime,
        ):
            updated, errors = worker_process_batch(
                [(media, jf)],
                overwrite_dates=False,
                sync_fs_time=True,
                dry_run=False,
            )

        exiftool_instance = helper.__enter__.return_value
        written_tags = exiftool_instance.set_tags.call_args.kwargs["tags"]
        assert "DateTimeOriginal" not in written_tags
        assert "CreateDate" not in written_tags
        assert "GPSLatitude" in written_tags
        utime.assert_not_called()
        assert updated == 1
        assert len(errors) == 1
        assert "Batch read error" in errors[0]

    @requires_exiftool
    def test_dry_run_counts_without_modifying(self, tmp_path):
        media, jf = _pair(tmp_path)
        before = media.read_bytes()

        updated, errors = worker_process_batch(
            [(media, jf)], overwrite_dates=True, sync_fs_time=False, dry_run=True
        )

        assert updated == 1
        assert errors == []
        assert media.read_bytes() == before  # untouched

    @requires_exiftool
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

    @requires_exiftool
    def test_empty_metadata_skipped(self, tmp_path):
        media, jf = _pair(tmp_path, payload={})

        updated, errors = worker_process_batch(
            [(media, jf)], overwrite_dates=True, sync_fs_time=False, dry_run=True
        )

        assert updated == 0
        assert errors == []

    @requires_exiftool
    def test_preserves_existing_date_by_default(self, tmp_path):
        """With overwrite_dates=False, worker batch-reads existing EXIF dates."""
        media, jf = _pair(tmp_path)

        updated, errors = worker_process_batch(
            [(media, jf)], overwrite_dates=False, sync_fs_time=False, dry_run=True
        )

        assert updated == 1
        assert errors == []
