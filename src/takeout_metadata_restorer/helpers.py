import json
import re
from datetime import UTC, datetime
from pathlib import Path

# All supported media extensions
MEDIA_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".heif",
    ".webp",
    ".gif",
    ".tiff",
    ".tif",
    ".dng",
    ".mp4",
    ".mov",
    ".m4v",
    ".avi",
    ".mkv",
    ".3gp",
}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".3gp"}
IMAGE_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".heif",
    ".webp",
    ".gif",
    ".tiff",
    ".tif",
    ".dng",
}

# Still-image extensions that can own a JSON sidecar for a Live Photo pair
STILL_EXTS = (".heic", ".heif", ".jpg", ".jpeg", ".png", ".dng", ".webp")

# Common Google Photos edited suffixes across languages
EDITED_SUFFIXES = (
    "-edited",
    "-bearbeitet",
    "-modifié",
    "-modificato",
    "-editado",
    "-bewerkt",
    "-edytowane",
    "-upraveno",
    "-redigeret",
    "-muokattu",
)

# Extensions that share the same ExifTool writer
_EXT_ALIASES = {".jpeg": ".jpg", ".tif": ".tiff", ".heif": ".heic"}


def canonical_ext(suffix: str) -> str:
    """
    Returns the canonical extension for the given suffix.

    Args:
        suffix: The file extension to canonicalize

    Returns:
        The canonical extension
    """
    s = suffix.lower()
    return _EXT_ALIASES.get(s, s)


def sniff_image_ext(path: Path) -> str | None:
    """
    Returns the real image extension based on magic bytes, or None if unknown.

    Args:
        path: Path to the image file

    Returns:
        The image extension or None if unknown
    """
    try:
        with open(path, "rb") as f:
            head = f.read(12)
    except OSError:
        return None
    if head[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if head[4:8] == b"ftyp" and head[8:12][:2] in (b"he", b"mi", b"ms"):
        return ".heic"
    if head[:4] == b"GIF8":
        return ".gif"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return ".tiff"
    return None


def generate_stem_variants(stem: str, suffix: str) -> list[str]:
    """
    Generates candidate JSON filenames handling duplicates, edited variants, and combinations.

    Args:
        stem: The base filename stem
        suffix: The file extension

    Returns:
        List of candidate JSON filenames
    """
    candidates = [
        f"{stem}{suffix}.supplemental-metadata.json",
        f"{stem}{suffix}.json",
    ]

    # Check if stem has trailing duplicate number like (1)
    dup_match = re.search(r"(\(\d+\))$", stem)
    num = dup_match.group(1) if dup_match else ""
    stem_no_num = stem[: -len(num)] if num else stem

    # Check if stem (with or without duplicate number) ends with an edited suffix
    edited_found = None
    for ed in EDITED_SUFFIXES:
        if stem_no_num.lower().endswith(ed):
            edited_found = ed
            break

    base_clean = stem_no_num[: -len(edited_found)] if edited_found else stem_no_num

    # Numbered duplicate variants: photo(1).jpg -> photo.jpg(1).json
    if num:
        candidates.extend(
            [
                f"{base_clean}{suffix}{num}.supplemental-metadata.json",
                f"{base_clean}{suffix}.supplemental-metadata{num}.json",
                f"{base_clean}{suffix}{num}.json",
            ]
        )

    # Edited variants (including combined photo-edited(1).jpg -> photo.jpg.supplemental-metadata.json)
    if edited_found:
        candidates.extend(
            [
                f"{base_clean}{suffix}.supplemental-metadata.json",
                f"{base_clean}{suffix}.json",
            ]
        )
        if num:
            candidates.extend(
                [
                    f"{base_clean}{suffix}{num}.supplemental-metadata.json",
                    f"{base_clean}{suffix}.supplemental-metadata{num}.json",
                    f"{base_clean}{suffix}{num}.json",
                ]
            )

    return candidates


def find_matching_json(
    media_path: Path, json_lookup: dict[str, Path], title_map: dict[str, Path]
) -> Path | None:
    """
    Resolves Google Takeout JSON naming quirks for a given media file.

    Args:
        media_path: Path to the media file
        json_lookup: Dictionary of JSON file paths
        title_map: Dictionary of title-based JSON file paths

    Returns:
        Path to the matching JSON file or None if not found
    """
    name = media_path.name
    stem = media_path.stem
    suffix = media_path.suffix

    candidates = generate_stem_variants(stem, suffix)

    # 1. Exact candidate match
    for cand in candidates:
        if cand.lower() in json_lookup:
            return json_lookup[cand.lower()]

    # 2. Truncated suffix fallback (~46-51 char cutoff)
    prefix = f"{name}.suppl".lower()
    for j_name, j_path in json_lookup.items():
        if j_name.startswith(prefix) and j_name.endswith(".json"):
            return j_path

    # 3. Pre-indexed JSON "title" field fallback
    return title_map.get(name.lower())


def find_sibling_json(media_path: Path, json_lookup: dict[str, Path]) -> Path | None:
    """
    Live Photo fallback: Takeout emits JSON sidecars only for the still
    image of a Live Photo pair, so IMG_0001.MP4 borrows IMG_0001.HEIC's JSON.

    Args:
        media_path: Path to the media file
        json_lookup: Dictionary of JSON file paths

    Returns:
        Path to the matching JSON file or None if not found
    """
    stem = media_path.stem.lower()
    for ext in STILL_EXTS:
        for cand in (f"{stem}{ext}.supplemental-metadata.json", f"{stem}{ext}.json"):
            if cand in json_lookup:
                return json_lookup[cand]
    return None


def parse_json_metadata(
    json_path: Path, is_video: bool
) -> tuple[dict[str, str], int | None]:
    """
    Extracts formatted EXIF/QuickTime tags and raw Unix timestamp from JSON.

    Args:
        json_path: Path to the JSON file
        is_video: Whether the media is a video

    Returns:
        Tuple of (tags dictionary, unix timestamp)
    """
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    tags = {}
    unix_ts = None

    ts_str = data.get("photoTakenTime", {}).get("timestamp")
    if ts_str is not None and str(ts_str).isdigit():
        unix_ts = int(ts_str)
        dt = datetime.fromtimestamp(unix_ts, tz=UTC)
        formatted_dt = dt.strftime("%Y:%m:%d %H:%M:%S")
        tags["DateTimeOriginal"] = formatted_dt
        tags["CreateDate"] = formatted_dt
        tags["ModifyDate"] = formatted_dt
        if is_video:
            tags["TrackCreateDate"] = formatted_dt
            tags["TrackModifyDate"] = formatted_dt
            tags["MediaCreateDate"] = formatted_dt
            tags["MediaModifyDate"] = formatted_dt

    geo = data.get("geoData", {})
    lat = geo.get("latitude", 0.0)
    lon = geo.get("longitude", 0.0)
    alt = geo.get("altitude", 0.0)

    if lat != 0.0 or lon != 0.0:
        tags["GPSLatitude"] = str(abs(lat))
        tags["GPSLatitudeRef"] = "N" if lat >= 0 else "S"
        tags["GPSLongitude"] = str(abs(lon))
        tags["GPSLongitudeRef"] = "E" if lon >= 0 else "W"
        if alt != 0.0:
            tags["GPSAltitude"] = str(abs(alt))
            tags["GPSAltitudeRef"] = "0" if alt >= 0 else "1"

    desc = data.get("description", "").strip()
    if desc:
        tags["ImageDescription"] = desc
        tags["Caption-Abstract"] = desc
        tags["Description"] = desc

    return tags, unix_ts


def has_valid_existing_date(meta: dict) -> bool:
    """
    Checks if ExifTool metadata already contains a non-zero creation date.

    Args:
        meta: Dictionary of metadata tags

    Returns:
        True if a valid date is found, False otherwise
    """
    for key in (
        "EXIF:DateTimeOriginal",
        "QuickTime:CreateDate",
        "XMP:DateCreated",
        "EXIF:CreateDate",
    ):
        val = str(meta.get(key, "")).strip()
        if val and not val.startswith("0000:00:00"):
            return True
    return False


def parse_exif_to_timestamp(date_str: str) -> int | None:
    """
    Converts 'YYYY:MM:DD HH:MM:SS' back to a Unix timestamp for OS file sync.

    Args:
        date_str: Date string in format 'YYYY:MM:DD HH:MM:SS'

    Returns:
        Unix timestamp or None if parsing fails
    """
    clean = date_str.strip()[:19]
    try:
        dt = datetime.strptime(clean, "%Y:%m:%d %H:%M:%S").replace(tzinfo=UTC)
        return int(dt.timestamp())
    except ValueError:
        return None


def format_bytes(num_bytes: float) -> str:
    """
    Human-readable byte size (e.g. 1.5 GB).

    Args:
        num_bytes: Number of bytes

    Returns:
        Formatted byte size string
    """
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(num_bytes) < 1024 or unit == "TB":
            return f"{num_bytes:.1f} {unit}" if unit != "B" else f"{int(num_bytes)} B"
        num_bytes /= 1024
    return f"{num_bytes} B"  # unreachable for finite values; satisfies type checkers
