import argparse
import os
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

try:
    import exiftool  # noqa: F401 - presence check only; worker.py uses it
except ModuleNotFoundError:
    print(
        "Error: 'PyExifTool' is not installed in this Python environment.\n"
        f"Install it using: {sys.executable} -m pip install PyExifTool",
        file=sys.stderr,
    )
    sys.exit(1)

# Imported after the exiftool guard above so the friendly error fires first.
from takeout_metadata_restorer.helpers import format_bytes
from takeout_metadata_restorer.matcher import find_media_json_pairs
from takeout_metadata_restorer.staging import (
    copy_folder_to_staging,
    extract_and_merge_zips,
    finalize_clean_output,
)
from takeout_metadata_restorer.worker import worker_process_batch

# Constants
CHUNK_SIZE = 100
STAGING_DIR_NAME = "_takeout_staging"


def _positive_int(value: str) -> int:
    """Argparse converter for positive worker counts."""
    try:
        result = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if result < 1:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return result


def _clear_stale_logs(log_dir: Path):
    """
    Clears stale log files from the specified directory.

    Args:
        log_dir: Directory to clear logs from

    Returns:
        None
    """
    for log_name in ("unmatched.log", "errors.log", "shared_json.log"):
        (log_dir / log_name).unlink(missing_ok=True)


def _print_summary(
    updated_total: int, scan, all_errors: list[str], dry_run: bool, elapsed: float
):
    """
    Prints a summary of the processing results.

    Args:
        updated_total: Number of files updated
        scan: Scan result containing unmatched files and total bytes
        all_errors: List of error messages
        dry_run: If True, indicates this was a dry run
        elapsed: Time taken for processing in seconds

    Returns:
        None
    """
    print(f"{'=' * 50}")
    print(f"📋 Unmatched: {len(scan.unmatched_files)} | ❌ Errors: {len(all_errors)}")
    print(
        f"📦 Data processed: {format_bytes(scan.total_bytes)} | ⏱️ Time taken: {elapsed:.1f}s"
    )
    print(f"{'⚙️  Would update' if dry_run else '🚀 Updated'}: {updated_total} files.")
    print(f"{'=' * 50}")


def _write_logs_in_files(log_dir: Path, unmatched_files, all_errors, borrowed_files):
    """
    Writes logs to the specified directory.

    Args:
        log_dir: Directory where logs should be written
        unmatched_files: List of unmatched file paths
        all_errors: List of error messages
        borrowed_files: List of files that borrowed a sibling's JSON

    Returns:
        None
    """
    log_dir.mkdir(parents=True, exist_ok=True)

    if unmatched_files:
        unmatched_log = log_dir / "unmatched.log"
        unmatched_log.write_text("\n".join(unmatched_files), encoding="utf-8")
        print(f"Saved unmatched file paths to {unmatched_log}")

    if all_errors:
        errors_log = log_dir / "errors.log"
        errors_log.write_text("\n".join(all_errors), encoding="utf-8")
        print(f"Saved error details to {errors_log}")

    if borrowed_files:
        shared_log = log_dir / "shared_json.log"
        shared_log.write_text("\n".join(borrowed_files), encoding="utf-8")
        print(
            f"Saved {len(borrowed_files)} files that borrowed a sibling's JSON to {shared_log}"
        )


def _prepare_work_dir(
    input_path: Path,
    from_zips: bool,
    output_dir: Path | None,
    dry_run: bool,
) -> tuple[Path | None, Path]:
    """
    Returns (staging_dir, work_dir). work_dir is where scanning/processing happens.

    Args:
        input_path: Path to the input folder or zip file
        from_zips: If True, input_path is a zip file/directory containing zip files
        output_dir: If provided, staging will be created under this directory
        dry_run: If True, skip actual file modifications (read-only mode)

    Returns:
        Tuple of (staging_dir, work_dir)
    """
    if not from_zips and not output_dir:
        return None, input_path

    assert output_dir is not None  # guaranteed: from_zips requires --output
    staging_dir = output_dir / STAGING_DIR_NAME
    if from_zips:
        if dry_run:
            print(
                "NOTE: --dry-run with --from-zips will still extract archives to a temporary staging folder to verify matches."
            )
        extract_and_merge_zips(input_path, staging_dir)
    else:
        copy_folder_to_staging(input_path, staging_dir)
    return staging_dir, staging_dir


def _process_matches(
    matched_pairs: list[tuple[Path, Path]],
    workers: int,
    overwrite_dates: bool,
    sync_fs_time: bool,
    dry_run: bool,
) -> tuple[int, list[str]]:
    """
    Fans matched pairs out to worker processes in chunks.

    Args:
        matched_pairs: List of (media_path, json_path) tuples to process
        workers: Number of parallel worker processes to use
        overwrite_dates: If True, overwrite existing file dates with JSON metadata
        sync_fs_time: If True, sync filesystem timestamps to metadata
        dry_run: If True, skip actual file modifications (read-only mode)

    Returns:
        Tuple of (total_updated, all_errors)
    """
    total = len(matched_pairs)
    chunk_size = CHUNK_SIZE
    chunks = [matched_pairs[i : i + chunk_size] for i in range(0, total, chunk_size)]

    print(f"Processing across {workers} parallel worker(s)...")
    updated_total = 0
    all_errors: list[str] = []

    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(
                worker_process_batch, chunk, overwrite_dates, sync_fs_time, dry_run
            )
            for chunk in chunks
        ]
        for idx, future in enumerate(as_completed(futures), 1):
            updated, errors = future.result()
            updated_total += updated
            all_errors.extend(errors)
            print(
                f"  Batch {idx}/{len(chunks)} complete ({updated_total}/{total} files processed)"
            )

    return updated_total, all_errors


def run(
    input_path: Path,
    from_zips: bool,
    output_dir: Path | None,
    keep_temp: bool,
    workers: int,
    overwrite_dates: bool,
    sync_fs_time: bool,
    dry_run: bool,
) -> int:
    """
    Main entry point for the metadata fixer.

    Args:
        input_path: Path to the input folder or zip file
        from_zips: If True, treat input as a folder containing zip files
        output_dir: Optional output directory for extracted files
        keep_temp: If True, keep temporary files
        workers: Number of worker threads to use
        overwrite_dates: If True, overwrite existing date metadata
        sync_fs_time: If True, sync file system timestamps with metadata
        dry_run: If True, only show what would be done without making changes

    Returns:
        int: Exit code (0 for success, 1 for error)
    """
    start_time = time.perf_counter()

    if not shutil.which("exiftool"):
        print(
            "Error: 'exiftool' not found on PATH. Please install ExifTool first.",
            file=sys.stderr,
        )
        return 1

    if from_zips and not output_dir:
        print("Error: --output is required when using --from-zips.", file=sys.stderr)
        return 1

    staging_dir, work_dir = _prepare_work_dir(
        input_path, from_zips, output_dir, dry_run
    )

    log_dir = output_dir if output_dir else Path(".")
    _clear_stale_logs(log_dir)

    print("Scanning folders and matching JSON sidecars...")
    scan = find_media_json_pairs(work_dir)
    total = len(scan.matched_pairs)
    print(f"Matched {total} media files ({len(scan.unmatched_files)} unmatched).")

    updated_total, all_errors = (
        _process_matches(
            scan.matched_pairs, workers, overwrite_dates, sync_fs_time, dry_run
        )
        if total > 0
        else (0, [])
    )

    if staging_dir and output_dir and not dry_run:
        finalize_clean_output(staging_dir, output_dir, keep_temp=keep_temp)
    elif staging_dir and dry_run and not keep_temp:
        shutil.rmtree(staging_dir, ignore_errors=True)

    _write_logs_in_files(log_dir, scan.unmatched_files, all_errors, scan.borrowed_files)
    elapsed = time.perf_counter() - start_time
    _print_summary(updated_total, scan, all_errors, dry_run, elapsed)

    return 0


def main() -> int:
    """Main entry point."""
    try:
        parser = argparse.ArgumentParser(
            description="Fast multi-core Google Takeout metadata sync tool (supports folders or merged .zip archives)."
        )
        parser.add_argument(
            "input_path",
            type=Path,
            help="Path to extracted Takeout folder OR folder containing takeout-*.zip files (with --from-zips)",
        )
        parser.add_argument(
            "--from-zips",
            action="store_true",
            help="Extract and merge all .zip files in input_path before syncing metadata (requires --output)",
        )
        parser.add_argument(
            "-o",
            "--output",
            type=Path,
            default=None,
            help="Destination folder for clean, updated media files (leaves original files/zips untouched)",
        )
        parser.add_argument(
            "--keep-temp",
            action="store_true",
            help="Keep temporary extracted staging folder and .json files when using --output",
        )
        parser.add_argument(
            "-w",
            "--workers",
            type=_positive_int,
            default=min(8, os.cpu_count() or 4),
            help="Number of parallel ExifTool worker processes (default: up to 8)",
        )
        parser.add_argument(
            "--overwrite-dates",
            action="store_true",
            help="Overwrite existing camera EXIF dates with Google JSON dates (default: preserve camera dates)",
        )
        parser.add_argument(
            "--no-fs-time",
            action="store_true",
            help="Do not update OS file modification timestamps",
        )
        parser.add_argument(
            "--dry-run", action="store_true", help="Preview without modifying files"
        )
        args = parser.parse_args()

        if not args.input_path.is_dir():
            print(
                f"Error: '{args.input_path}' is not a valid directory.", file=sys.stderr
            )
            return 1

        return run(
            input_path=args.input_path,
            from_zips=args.from_zips,
            output_dir=args.output,
            keep_temp=args.keep_temp,
            workers=args.workers,
            overwrite_dates=args.overwrite_dates,
            sync_fs_time=not args.no_fs_time,
            dry_run=args.dry_run,
        )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
