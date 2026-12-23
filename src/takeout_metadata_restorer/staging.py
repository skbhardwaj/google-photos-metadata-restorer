import shutil
import sys
import zipfile
from pathlib import Path

from takeout_metadata_restorer.helpers import MEDIA_EXTS


def reset_staging_directory(staging_dir: Path) -> None:
    """Remove stale staging content before a new extraction or copy."""
    if staging_dir.is_symlink() or staging_dir.is_file():
        staging_dir.unlink()
    elif staging_dir.exists():
        shutil.rmtree(staging_dir)


def validate_staging_separation(source_dir: Path, staging_dir: Path) -> None:
    """Prevent staging and source directories from overlapping."""
    source_root = source_dir.resolve()
    staging_root = staging_dir.resolve()
    if staging_root.is_relative_to(source_root) or source_root.is_relative_to(
        staging_root
    ):
        raise ValueError(
            f"Staging directory '{staging_dir}' must not overlap input folder "
            f"'{source_dir}'."
        )


def extract_and_merge_zips(zip_dir: Path, staging_dir: Path) -> int:
    """
    Extracts all .zip files in zip_dir into a single merged staging_dir.

    Args:
        zip_dir: Path to the directory containing zip files
        staging_dir: Path to the staging directory

    Returns:
        Number of zip files extracted
    """
    zip_files = sorted(zip_dir.glob("*.zip"))
    if not zip_files:
        raise ValueError(f"No .zip files found in '{zip_dir}'.")

    print(
        f"Found {len(zip_files)} zip archive(s). Extracting and merging into staging folder..."
    )
    validate_staging_separation(zip_dir, staging_dir)
    reset_staging_directory(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)
    staging_root = staging_dir.resolve()

    for idx, zpath in enumerate(zip_files, 1):
        print(f"  [{idx}/{len(zip_files)}] Extracting {zpath.name}...")
        try:
            with zipfile.ZipFile(zpath, "r") as zf:
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    # Protect against Zip Slip path traversal
                    target_path = (staging_root / member.filename).resolve()
                    try:
                        target_path.relative_to(staging_root)
                    except ValueError:
                        continue
                    target_path.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(member) as src, open(target_path, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        except zipfile.BadZipFile:
            print(
                f"Warning: Skipping corrupted zip file: {zpath.name}", file=sys.stderr
            )

    return len(zip_files)


def copy_folder_to_staging(source_dir: Path, staging_dir: Path):
    """
    Copies source_dir into staging_dir when user wants non-destructive --output from an extracted folder.

    Args:
        source_dir: Path to the source directory
        staging_dir: Path to the staging directory
    """
    print(f"Copying '{source_dir}' to staging directory '{staging_dir}'...")
    validate_staging_separation(source_dir, staging_dir)
    reset_staging_directory(staging_dir)
    shutil.copytree(source_dir, staging_dir, dirs_exist_ok=True)


def finalize_clean_output(staging_dir: Path, output_dir: Path, keep_temp: bool):
    """
    Moves clean media files from staging_dir to output_dir, stripping .json clutter.

    Args:
        staging_dir: Path to the staging directory
        output_dir: Path to the output directory
        keep_temp: Whether to keep the temporary staging folder
    """
    print(f"Moving clean media files to '{output_dir}'...")
    moved_count = 0

    for item in staging_dir.rglob("*"):
        if item.is_file() and item.suffix.lower() in MEDIA_EXTS:
            rel_path = item.relative_to(staging_dir)
            dest_path = output_dir / rel_path
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(item), str(dest_path))
            moved_count += 1

    print(f"Moved {moved_count} clean media files into '{output_dir}'.")

    if not keep_temp:
        print("Cleaning up temporary staging folder and .json files...")
        shutil.rmtree(staging_dir, ignore_errors=True)
    else:
        print(f"Kept temporary staging files in '{staging_dir}'.")
