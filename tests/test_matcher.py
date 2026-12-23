import json

from takeout_metadata_restorer.matcher import ScanResult, find_media_json_pairs


def _touch(path, content="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _json(path, title=None):
    payload = {"title": title} if title else {}
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


class TestFindMediaJsonPairs:
    def test_simple_match(self, tmp_path):
        _touch(tmp_path / "photo.jpg")
        _json(tmp_path / "photo.jpg.supplemental-metadata.json")

        result = find_media_json_pairs(tmp_path)

        assert len(result.matched_pairs) == 1
        assert result.unmatched_files == []
        assert result.total_bytes > 0

    def test_unmatched_media(self, tmp_path):
        _touch(tmp_path / "lonely.jpg")
        _json(tmp_path / "other.jpg.json")  # json exists but for a different file

        result = find_media_json_pairs(tmp_path)

        assert result.matched_pairs == []
        assert len(result.unmatched_files) == 1

    def test_folder_without_jsons(self, tmp_path):
        _touch(tmp_path / "a.jpg")
        _touch(tmp_path / "b.mp4")
        _touch(tmp_path / "notes.txt")  # not media, ignored entirely

        result = find_media_json_pairs(tmp_path)

        assert result.matched_pairs == []
        assert len(result.unmatched_files) == 2  # only media counted

    def test_live_photo_video_borrows(self, tmp_path):
        _touch(tmp_path / "IMG_0001.HEIC")
        _json(tmp_path / "IMG_0001.HEIC.supplemental-metadata.json")
        _touch(tmp_path / "IMG_0001.MP4")

        result = find_media_json_pairs(tmp_path)

        assert len(result.matched_pairs) == 2
        assert len(result.borrowed_files) == 1
        assert "IMG_0001.MP4" in result.borrowed_files[0]

    def test_title_fallback(self, tmp_path):
        _touch(tmp_path / "renamed.jpg")
        _json(tmp_path / "weird-name.json", title="Renamed.JPG")

        result = find_media_json_pairs(tmp_path)

        assert len(result.matched_pairs) == 1

    def test_nested_directories(self, tmp_path):
        sub = tmp_path / "Takeout" / "Google Photos" / "Photos from 2020"
        _touch(sub / "p.jpg")
        _json(sub / "p.jpg.json")

        result = find_media_json_pairs(tmp_path)

        assert len(result.matched_pairs) == 1

    def test_json_only_folder_no_media(self, tmp_path):
        _json(tmp_path / "orphan.json")

        result = find_media_json_pairs(tmp_path)

        assert result.matched_pairs == []
        assert result.unmatched_files == []

    def test_scan_result_defaults(self):
        r = ScanResult()
        assert r.matched_pairs == []
        assert r.total_bytes == 0
