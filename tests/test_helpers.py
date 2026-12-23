import json

import pytest

from takeout_metadata_restorer.helpers import (
    IMAGE_EXTS,
    MEDIA_EXTS,
    canonical_ext,
    find_matching_json,
    find_sibling_json,
    format_bytes,
    generate_stem_variants,
    has_valid_existing_date,
    parse_exif_to_timestamp,
    parse_json_metadata,
    sniff_image_ext,
)


class TestCanonicalExt:
    @pytest.mark.parametrize(
        "suffix,expected",
        [
            (".jpeg", ".jpg"),
            (".JPG", ".jpg"),
            (".tif", ".tiff"),
            (".heif", ".heic"),
            (".png", ".png"),
            (".mp4", ".mp4"),
        ],
    )
    def test_aliases(self, suffix, expected):
        assert canonical_ext(suffix) == expected


class TestSupportedExtensions:
    def test_dng_is_supported_as_image(self):
        assert ".dng" in MEDIA_EXTS
        assert ".dng" in IMAGE_EXTS


class TestSniffImageExt:
    def test_jpeg_magic(self, tmp_path):
        f = tmp_path / "a.heic"
        f.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 8)
        assert sniff_image_ext(f) == ".jpg"

    def test_png_magic(self, tmp_path):
        f = tmp_path / "a.bin"
        f.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 4)
        assert sniff_image_ext(f) == ".png"

    def test_heic_ftyp(self, tmp_path):
        f = tmp_path / "a.jpg"
        f.write_bytes(b"\x00\x00\x00\x18ftypheic" + b"\x00" * 4)
        assert sniff_image_ext(f) == ".heic"

    def test_gif_magic(self, tmp_path):
        f = tmp_path / "a.png"
        f.write_bytes(b"GIF89a" + b"\x00" * 6)
        assert sniff_image_ext(f) == ".gif"

    def test_tiff_magic(self, tmp_path):
        f = tmp_path / "a.tiff"
        f.write_bytes(b"II*\x00" + b"\x00" * 8)
        assert sniff_image_ext(f) == ".tiff"

    def test_unknown_returns_none(self, tmp_path):
        f = tmp_path / "a.jpg"
        f.write_bytes(b"NOTAJPEG!!")
        assert sniff_image_ext(f) is None

    def test_missing_file_returns_none(self, tmp_path):
        assert sniff_image_ext(tmp_path / "nope.jpg") is None


class TestGenerateStemVariants:
    def test_plain_stem(self):
        variants = generate_stem_variants("photo", ".jpg")
        assert "photo.jpg.supplemental-metadata.json" in variants
        assert "photo.jpg.json" in variants

    def test_numbered_duplicate(self):
        variants = generate_stem_variants("photo(1)", ".jpg")
        assert "photo.jpg(1).json" in variants
        assert "photo.jpg.supplemental-metadata(1).json" in variants

    def test_edited_variant(self):
        variants = generate_stem_variants("photo-edited", ".jpg")
        assert "photo.jpg.supplemental-metadata.json" in variants
        assert "photo.jpg.json" in variants

    def test_edited_with_duplicate(self):
        variants = generate_stem_variants("photo-edited(1)", ".jpg")
        assert "photo.jpg(1).json" in variants


class TestFindMatchingJson:
    def test_exact_match(self, tmp_path):
        media = tmp_path / "photo.jpg"
        jf = tmp_path / "photo.jpg.supplemental-metadata.json"
        lookup = {jf.name.lower(): jf}
        assert find_matching_json(media, lookup, {}) == jf

    def test_truncated_filename_fallback(self, tmp_path):
        media = tmp_path / ("a" * 60 + ".jpg")
        jf = tmp_path / ("a" * 60 + ".jpg.supplemental-metadata.json")
        lookup = {jf.name.lower(): jf}
        # name + ".suppl" prefix matches even though stem variants differ
        assert find_matching_json(media, lookup, {}) == jf

    def test_title_fallback(self, tmp_path):
        media = tmp_path / "renamed.jpg"
        jf = tmp_path / "other.json"
        title_map = {"renamed.jpg": jf}
        assert find_matching_json(media, {}, title_map) == jf

    def test_no_match(self, tmp_path):
        media = tmp_path / "lonely.jpg"
        assert find_matching_json(media, {}, {}) is None


class TestFindSiblingJson:
    def test_borrows_heic_json(self, tmp_path):
        media = tmp_path / "IMG_0001.MP4"
        jf = tmp_path / "IMG_0001.HEIC.supplemental-metadata.json"
        lookup = {jf.name.lower(): jf}
        assert find_sibling_json(media, lookup) == jf

    def test_borrows_plain_json(self, tmp_path):
        media = tmp_path / "IMG_0002.mov"
        jf = tmp_path / "img_0002.jpg.json"
        lookup = {jf.name.lower(): jf}
        assert find_sibling_json(media, lookup) == jf

    def test_no_sibling(self, tmp_path):
        media = tmp_path / "VID_9999.mp4"
        assert find_sibling_json(media, {}) is None


def _write_json(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


class TestParseJsonMetadata:
    TS = 1705312200  # fixed unix timestamp

    def test_full_metadata_image(self, tmp_path):
        jf = _write_json(
            tmp_path / "p.jpg.json",
            {
                "photoTakenTime": {"timestamp": str(self.TS)},
                "geoData": {"latitude": 12.34, "longitude": -56.78, "altitude": 100.0},
                "description": "hello",
            },
        )
        tags, ts = parse_json_metadata(jf, is_video=False)
        assert ts == self.TS
        assert tags["DateTimeOriginal"] == "2024:01:15 09:50:00"
        assert tags["GPSLatitude"] == "12.34"
        assert tags["GPSLatitudeRef"] == "N"
        assert tags["GPSLongitude"] == "56.78"
        assert tags["GPSLongitudeRef"] == "W"
        assert tags["GPSAltitude"] == "100.0"
        assert tags["ImageDescription"] == "hello"
        # image should NOT get QuickTime track tags
        assert "TrackCreateDate" not in tags

    def test_video_gets_track_tags(self, tmp_path):
        jf = _write_json(
            tmp_path / "v.mp4.json",
            {
                "photoTakenTime": {"timestamp": str(self.TS)},
            },
        )
        tags, _ = parse_json_metadata(jf, is_video=True)
        assert tags["TrackCreateDate"] == tags["DateTimeOriginal"]
        assert tags["MediaModifyDate"] == tags["DateTimeOriginal"]

    def test_numeric_timestamp(self, tmp_path):
        jf = _write_json(
            tmp_path / "p.jpg.json",
            {
                "photoTakenTime": {"timestamp": self.TS},
            },
        )
        tags, ts = parse_json_metadata(jf, is_video=False)
        assert ts == self.TS
        assert tags["DateTimeOriginal"] == "2024:01:15 09:50:00"

    def test_zero_geo_skipped(self, tmp_path):
        jf = _write_json(
            tmp_path / "p.jpg.json",
            {
                "photoTakenTime": {"timestamp": str(self.TS)},
                "geoData": {"latitude": 0.0, "longitude": 0.0, "altitude": 0.0},
            },
        )
        tags, _ = parse_json_metadata(jf, is_video=False)
        assert "GPSLatitude" not in tags

    def test_empty_json(self, tmp_path):
        jf = _write_json(tmp_path / "p.jpg.json", {})
        tags, ts = parse_json_metadata(jf, is_video=False)
        assert tags == {}
        assert ts is None

    def test_southern_hemisphere_refs(self, tmp_path):
        jf = _write_json(
            tmp_path / "p.jpg.json",
            {
                "photoTakenTime": {"timestamp": str(self.TS)},
                "geoData": {"latitude": -33.86, "longitude": 151.2},
            },
        )
        tags, _ = parse_json_metadata(jf, is_video=False)
        assert tags["GPSLatitudeRef"] == "S"
        assert tags["GPSLongitudeRef"] == "E"


class TestHasValidExistingDate:
    def test_empty_meta(self):
        assert has_valid_existing_date({}) is False

    def test_zero_date_invalid(self):
        assert (
            has_valid_existing_date({"EXIF:DateTimeOriginal": "0000:00:00 00:00:00"})
            is False
        )

    def test_valid_date(self):
        assert (
            has_valid_existing_date({"EXIF:DateTimeOriginal": "2020:05:01 12:00:00"})
            is True
        )

    def test_quicktime_create_date(self):
        assert (
            has_valid_existing_date({"QuickTime:CreateDate": "2021:06:15 08:00:00"})
            is True
        )


class TestParseExifToTimestamp:
    def test_valid(self):
        ts = parse_exif_to_timestamp("2024:01:15 10:30:00")
        assert ts == 1705314600

    def test_garbage(self):
        assert parse_exif_to_timestamp("not a date") is None

    def test_truncates_extra(self):
        assert parse_exif_to_timestamp("2024:01:15 10:30:00+00:00") == 1705314600


class TestFormatBytes:
    @pytest.mark.parametrize(
        "num,expected",
        [
            (500, "500 B"),
            (2048, "2.0 KB"),
            (5 * 1024 * 1024, "5.0 MB"),
            (2.3 * 1024**3, "2.3 GB"),
        ],
    )
    def test_units(self, num, expected):
        assert format_bytes(num) == expected
