import contextlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from takeout_metadata_restorer.helpers import (
    MEDIA_EXTS,
    VIDEO_EXTS,
    find_matching_json,
    find_sibling_json,
)


@dataclass
class ScanResult:
    """
    Result of scanning for media files and their corresponding JSON sidecars.
    """

    matched_pairs: list[tuple[Path, Path]] = field(default_factory=list)
    unmatched_files: list[str] = field(default_factory=list)
    borrowed_files: list[str] = field(default_factory=list)
    total_bytes: int = 0


def find_media_json_pairs(work_dir: Path) -> ScanResult:
    """
    Scans work_dir for media files and pairs each with its Takeout JSON sidecar.

    Args:
        work_dir: Path to the directory to scan

    Returns:
        ScanResult containing matched pairs, unmatched files, and borrowed files
    """
    result = ScanResult()

    all_dirs = [work_dir] + [p for p in work_dir.rglob("*") if p.is_dir()]
    for folder in all_dirs:
        files = [f for f in folder.iterdir() if f.is_file()]
        json_files = [f for f in files if f.suffix.lower() == ".json"]
        if not json_files:
            result.unmatched_files.extend(
                str(f) for f in files if f.suffix.lower() in MEDIA_EXTS
            )
            continue

        json_lookup = {f.name.lower(): f for f in json_files}
        title_map = _build_title_map(json_files)

        for f in files:
            if f.suffix.lower() not in MEDIA_EXTS:
                continue
            j_match = find_matching_json(f, json_lookup, title_map)
            borrowed = False
            if not j_match and f.suffix.lower() in VIDEO_EXTS:
                j_match = find_sibling_json(f, json_lookup)
                borrowed = j_match is not None
            if j_match:
                result.matched_pairs.append((f, j_match))
                with contextlib.suppress(OSError):
                    result.total_bytes += f.stat().st_size
                if borrowed:
                    result.borrowed_files.append(str(f))
            else:
                result.unmatched_files.append(str(f))

    return result


def _build_title_map(json_files: list[Path]) -> dict[str, Path]:
    """
    Pre-indexes JSON sidecars by their 'title' field for filename fallback.

    Args:
        json_files: List of JSON file paths

    Returns:
        Dictionary mapping lowercase titles to JSON file paths
    """
    title_map = {}
    for jf in json_files:
        try:
            with open(jf, encoding="utf-8") as fp:
                t = json.load(fp).get("title", "").strip().lower()
            if t and t not in title_map:
                title_map[t] = jf
        except Exception:
            continue
    return title_map
