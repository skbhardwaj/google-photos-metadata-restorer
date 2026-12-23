import os
import shutil
from pathlib import Path

import exiftool

from takeout_metadata_restorer.helpers import (
    IMAGE_EXTS,
    VIDEO_EXTS,
    canonical_ext,
    has_valid_existing_date,
    parse_exif_to_timestamp,
    parse_json_metadata,
    sniff_image_ext,
)


def worker_process_batch(
    batch: list[tuple[Path, Path]],
    overwrite_dates: bool,
    sync_fs_time: bool,
    dry_run: bool,
) -> tuple[int, list[str]]:
    """
    Worker process: opens one persistent ExifTool instance for its assigned chunk.

    Args:
        batch: List of (media_path, json_path) tuples to process
        overwrite_dates: Whether to overwrite existing dates
        sync_fs_time: Whether to sync filesystem timestamps
        dry_run: Whether to perform a dry run

    Returns:
        Tuple of (number of updated files, list of errors)
    """
    updated = 0
    errors = []

    with exiftool.ExifToolHelper(
        common_args=["-overwrite_original", "-api", "QuickTimeUTC=1"]
    ) as et:
        existing_meta_map = {}
        existing_meta_read_failed = False
        if not overwrite_dates and batch:
            media_paths = [str(m) for m, _ in batch]
            try:
                meta_list = et.get_tags(
                    media_paths,
                    tags=["DateTimeOriginal", "CreateDate", "DateCreated"],
                )
                for item in meta_list:
                    existing_meta_map[Path(item["SourceFile"]).resolve()] = item
            except Exception as e:
                existing_meta_read_failed = True
                errors.append(f"Batch read error: {e}")

        for media, json_path in batch:
            try:
                is_video = media.suffix.lower() in VIDEO_EXTS
                tags, unix_ts = parse_json_metadata(json_path, is_video=is_video)
                if not tags:
                    continue

                existing_meta = existing_meta_map.get(media.resolve(), {})
                if not overwrite_dates and (
                    existing_meta_read_failed or has_valid_existing_date(existing_meta)
                ):
                    if existing_meta_read_failed:
                        unix_ts = None
                    for date_tag in (
                        "DateTimeOriginal",
                        "CreateDate",
                        "ModifyDate",
                        "TrackCreateDate",
                        "TrackModifyDate",
                        "MediaCreateDate",
                        "MediaModifyDate",
                    ):
                        tags.pop(date_tag, None)

                    for key in (
                        "EXIF:DateTimeOriginal",
                        "QuickTime:CreateDate",
                        "EXIF:CreateDate",
                    ):
                        if key in existing_meta:
                            preserved_ts = parse_exif_to_timestamp(
                                str(existing_meta[key])
                            )
                            if preserved_ts:
                                unix_ts = preserved_ts
                            break

                if dry_run:
                    updated += 1
                    continue

                if tags:
                    # Takeout sometimes mislabels files (e.g. JPEG data with a
                    # .HEIC/.PNG extension). ExifTool picks its writer by
                    # extension, so write via a temp file with the real
                    # extension, then move it back over the original name.
                    target = media
                    tmp_path = None
                    media_ext = canonical_ext(media.suffix)
                    if media_ext in IMAGE_EXTS:
                        real_ext = sniff_image_ext(media)
                        # DNG is TIFF-based, so its header alone cannot distinguish it.
                        is_dng_tiff = media_ext == ".dng" and real_ext == ".tiff"
                        if real_ext and real_ext != media_ext and not is_dng_tiff:
                            tmp_path = media.parent / f"{media.name}.tmp{real_ext}"
                            shutil.copyfile(media, tmp_path)
                            target = tmp_path
                    try:
                        et.set_tags([str(target)], tags=tags)
                        if tmp_path:
                            os.replace(tmp_path, media)
                    except Exception:
                        if tmp_path and tmp_path.exists():
                            tmp_path.unlink()
                        raise

                if sync_fs_time and unix_ts is not None:
                    os.utime(media, (unix_ts, unix_ts))

                updated += 1

            except Exception as e:
                errors.append(f"{media} | Error: {e}")

    return updated, errors
