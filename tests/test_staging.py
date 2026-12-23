import zipfile

import pytest

from takeout_metadata_restorer.staging import (
    copy_folder_to_staging,
    extract_and_merge_zips,
    finalize_clean_output,
)


def _make_zip(path, members):
    with zipfile.ZipFile(path, "w") as zf:
        for name, content in members.items():
            zf.writestr(name, content)
    return path


class TestExtractAndMergeZips:
    def test_rejects_staging_inside_zip_folder(self, tmp_path):
        zdir = tmp_path / "zips"
        zdir.mkdir()
        _make_zip(zdir / "a.zip", {"new.jpg": "new"})
        staging = zdir / "_takeout_staging"

        with pytest.raises(ValueError, match="must not overlap"):
            extract_and_merge_zips(zdir, staging)

    def test_replaces_stale_staging_content(self, tmp_path):
        zdir = tmp_path / "zips"
        zdir.mkdir()
        _make_zip(zdir / "a.zip", {"new.jpg": "new"})
        staging = tmp_path / "staging"
        (staging / "old").mkdir(parents=True)
        (staging / "old" / "stale.jpg").write_text("stale")

        extract_and_merge_zips(zdir, staging)

        assert (staging / "new.jpg").exists()
        assert not (staging / "old").exists()

    def test_replaces_staging_file(self, tmp_path):
        zdir = tmp_path / "zips"
        zdir.mkdir()
        _make_zip(zdir / "a.zip", {"new.jpg": "new"})
        staging = tmp_path / "staging"
        staging.write_text("stale")

        extract_and_merge_zips(zdir, staging)

        assert (staging / "new.jpg").read_text() == "new"

    def test_extracts_all_zips_merged(self, tmp_path):
        zdir = tmp_path / "zips"
        zdir.mkdir()
        _make_zip(zdir / "a.zip", {"one.jpg": "1", "sub/two.jpg": "2"})
        _make_zip(zdir / "b.zip", {"three.jpg": "3"})
        staging = tmp_path / "staging"

        count = extract_and_merge_zips(zdir, staging)

        assert count == 2
        assert (staging / "one.jpg").read_text() == "1"
        assert (staging / "sub" / "two.jpg").read_text() == "2"
        assert (staging / "three.jpg").read_text() == "3"

    def test_no_zips_raises(self, tmp_path):
        with pytest.raises(ValueError, match=r"No \.zip files"):
            extract_and_merge_zips(tmp_path, tmp_path / "staging")

    def test_corrupt_zip_skipped(self, tmp_path, capsys):
        zdir = tmp_path / "zips"
        zdir.mkdir()
        _make_zip(zdir / "good.zip", {"ok.jpg": "x"})
        (zdir / "bad.zip").write_bytes(b"not a zip")
        staging = tmp_path / "staging"

        count = extract_and_merge_zips(zdir, staging)

        assert count == 2
        assert (staging / "ok.jpg").exists()
        assert "bad.zip" in capsys.readouterr().err

    def test_zip_slip_blocked(self, tmp_path):
        zdir = tmp_path / "zips"
        zdir.mkdir()
        _make_zip(zdir / "evil.zip", {"../escape.txt": "pwned", "safe.jpg": "ok"})
        staging = tmp_path / "staging"

        extract_and_merge_zips(zdir, staging)

        assert (staging / "safe.jpg").exists()
        assert not (tmp_path / "escape.txt").exists()
        assert not (staging.parent / "escape.txt").exists()

    def test_sibling_prefix_traversal_blocked(self, tmp_path):
        zdir = tmp_path / "zips"
        zdir.mkdir()
        staging = tmp_path / "_takeout_staging"
        escaped = tmp_path / "_takeout_staging_evil" / "escape.txt"
        _make_zip(
            zdir / "evil.zip",
            {"../_takeout_staging_evil/escape.txt": "pwned", "safe.jpg": "ok"},
        )

        extract_and_merge_zips(zdir, staging)

        assert (staging / "safe.jpg").exists()
        assert not escaped.exists()


class TestCopyFolderToStaging:
    def test_rejects_staging_inside_source_folder(self, tmp_path):
        src = tmp_path / "src"
        src.mkdir()
        (src / "photo.jpg").write_text("photo")
        staging = src / "_takeout_staging"

        with pytest.raises(ValueError, match="must not overlap"):
            copy_folder_to_staging(src, staging)

    def test_rejects_source_inside_staging_folder(self, tmp_path):
        staging = tmp_path / "_takeout_staging"
        src = staging / "src"
        src.mkdir(parents=True)
        (src / "photo.jpg").write_text("photo")

        with pytest.raises(ValueError, match="must not overlap"):
            copy_folder_to_staging(src, staging)

    def test_replaces_stale_staging_content(self, tmp_path):
        src = tmp_path / "src"
        src.mkdir()
        (src / "new.jpg").write_text("new")
        staging = tmp_path / "staging"
        (staging / "old").mkdir(parents=True)
        (staging / "old" / "stale.jpg").write_text("stale")

        copy_folder_to_staging(src, staging)

        assert (staging / "new.jpg").exists()
        assert not (staging / "old").exists()

    def test_replaces_staging_file(self, tmp_path):
        src = tmp_path / "src"
        src.mkdir()
        (src / "new.jpg").write_text("new")
        staging = tmp_path / "staging"
        staging.write_text("stale")

        copy_folder_to_staging(src, staging)

        assert (staging / "new.jpg").read_text() == "new"

    def test_copies_tree(self, tmp_path):
        src = tmp_path / "src"
        (src / "sub").mkdir(parents=True)
        (src / "a.jpg").write_text("x")
        (src / "sub" / "b.jpg").write_text("y")
        staging = tmp_path / "staging"

        copy_folder_to_staging(src, staging)

        assert (staging / "a.jpg").exists()
        assert (staging / "sub" / "b.jpg").exists()


class TestFinalizeCleanOutput:
    def _seed_staging(self, staging):
        (staging / "photos" / "2020").mkdir(parents=True)
        (staging / "photos" / "2020" / "a.jpg").write_text("img")
        (staging / "photos" / "2020" / "a.jpg.json").write_text("{}")
        (staging / "photos" / "2020" / "clip.mp4").write_text("vid")
        (staging / "readme.txt").write_text("not media")

    def test_moves_only_media_and_cleans_staging(self, tmp_path):
        staging = tmp_path / "staging"
        out = tmp_path / "out"
        self._seed_staging(staging)

        finalize_clean_output(staging, out, keep_temp=False)

        assert (out / "photos" / "2020" / "a.jpg").exists()
        assert (out / "photos" / "2020" / "clip.mp4").exists()
        # json and non-media files are NOT moved
        assert not (out / "photos" / "2020" / "a.jpg.json").exists()
        assert not (out / "readme.txt").exists()
        # staging removed
        assert not staging.exists()

    def test_keep_temp_preserves_staging(self, tmp_path):
        staging = tmp_path / "staging"
        out = tmp_path / "out"
        self._seed_staging(staging)

        finalize_clean_output(staging, out, keep_temp=True)

        assert staging.exists()
        assert (staging / "photos" / "2020" / "a.jpg.json").exists()
        assert (out / "photos" / "2020" / "a.jpg").exists()
