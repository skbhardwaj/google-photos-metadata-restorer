# takeout-metadata-restorer

Utility to fix metadata of Google Photos Takeout exports.

Takeout strips metadata (date taken, GPS location, captions) out of media
files into companion `.json` sidecars. This script reads those JSON files and
writes the data back into the media files' EXIF/QuickTime tags via
[ExifTool](https://exiftool.org).

## What it does

For each media file, it locates the matching Takeout JSON — handling naming
quirks like numbered duplicates (`photo(1).jpg`), edited variants
(`photo-edited.jpg`), truncated filenames, and title-based fallbacks — then
writes the following tags:

- **Date taken** (`photoTakenTime` → `DateTimeOriginal`, `CreateDate`,
  `ModifyDate`; videos also get QuickTime `TrackCreateDate`,
  `TrackModifyDate`, `MediaCreateDate`, `MediaModifyDate`)
- **GPS coordinates** (`geoData` → `GPSLatitude`, `GPSLongitude`,
  `GPSAltitude`; `0.0, 0.0` is treated as "no location" and skipped)
- **Description** (`description` → `ImageDescription`, `Caption-Abstract`,
  `Description`)

Supported media: `.jpg .jpeg .png .heic .heif .webp .gif .tiff .tif`
`.mp4 .mov .m4v .avi .mkv .3gp`

## Features

- **Zip support** — `--from-zips` extracts and merges all `*.zip` archives
  in a folder before syncing (the typical Takeout download format).
- **Non-destructive `--output` mode** — writes results to a separate folder,
  leaving your original export untouched; only clean media files (no `.json`
  sidecars) are moved to the output.
- **Parallel processing** — files are processed in chunks across multiple
  worker processes, each with its own ExifTool instance (`-w/--workers`,
  default up to 8).
- **Preserves existing camera dates** — if a file already has a valid EXIF
  date, the JSON date is _not_ written over it (GPS and description are still
  updated). Pass `--overwrite-dates` to force the JSON dates instead.
- **OS timestamp sync** — sets file modification/access times from the photo
  date, so files sort correctly in Finder/file managers. Disable with
  `--no-fs-time`.
- **Mislabeled-file handling** — Takeout sometimes ships JPEG data with
  `.HEIC`/`.PNG` extensions. These are detected via magic bytes and written
  through a temp file with the correct extension; filenames are preserved.
- **Live Photo fallback** — Takeout only emits JSON sidecars for the still
  image of a Live Photo pair (`IMG_0001.HEIC`), not the motion video
  (`IMG_0001.MP4`). Unmatched videos automatically borrow their same-stem
  sibling's JSON; these are listed in `shared_json.log`.
- **Batch progress** — prints match counts up front and per-batch progress.

## Requirements

- [ExifTool](https://exiftool.org) installed and on your `PATH`
    - macOS: `brew install exiftool`
    - Linux: `sudo apt install libimage-exiftool-perl`
    - Windows: download from https://exiftool.org/ and add to PATH
- Python 3.11+

## Setup

```sh
./setup.sh    # creates .venv, installs deps + pre-commit hooks
# or manually:
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

`pyproject.toml` declares the runtime dependency
[PyExifTool](https://pypi.org/project/PyExifTool/) (the Python wrapper used
to call ExifTool) plus the `dev` extra (`pytest`, `pytest-cov`, `ruff`,
`ty`, `commitizen`, `pre-commit`). This also installs the `takeout-metadata-restorer`
command.

## Usage

Once installed, the `takeout-metadata-restorer` command is equivalent to
`python -m takeout_metadata_restorer.main` — all examples below can use either.

In-place sync of an extracted Takeout folder:

```sh
takeout-metadata-restorer "<path-to-extracted-takeout-folder>"
```

Sync straight from downloaded Takeout zips into a clean output folder
(originals untouched, `.json` files stripped):

```sh
takeout-metadata-restorer "<folder-containing-zips>" --from-zips -o "<output-folder>"
```

Or copy an extracted folder and produce a clean output:

```sh
takeout-metadata-restorer "<extracted-folder>" -o "<output-folder>"
```

Options:

```sh
takeout-metadata-restorer "<folder>" --workers 4        # limit parallelism
takeout-metadata-restorer "<folder>" --overwrite-dates  # JSON dates win over EXIF
takeout-metadata-restorer "<folder>" --no-fs-time       # skip OS timestamp sync
takeout-metadata-restorer "<folder>" -o out --keep-temp # keep staging dir + .json files
```

Preview changes without modifying anything:

```sh
takeout-metadata-restorer "<path>" --dry-run
```

> **Note:** `--dry-run` combined with `--from-zips` still extracts the archives
> to a staging folder to verify matches (it's deleted afterward unless
> `--keep-temp` is set). `--keep-temp` only has an effect together with
> `-o/--output`.

> **Tip:** quote the folder path — Takeout exports often live under folders
> with spaces (e.g. `Google Photos`).

## Launcher scripts (no CLI needed)

Double-click launchers are included for users who prefer prompts over
command-line flags. Both check for Python 3 and ExifTool, install
`PyExifTool` if missing, then ask for the input folder (drag-and-drop
supported), whether it contains `.zip` files, and an optional clean output
folder (defaults to `<input>_Clean_Output` next to the input).

- **macOS:** double-click `scripts/run_takeout_metadata_restorer.command` (or run
  `./scripts/run_takeout_metadata_restorer.command`). Creates/uses a local `.venv` so pip
  installs never touch system Python.
- **Windows:** double-click `scripts/run_takeout_metadata_restorer.bat`. Installs `PyExifTool`
  into the detected `py`/`python`.

Note: the launchers don't expose `--dry-run`, `--workers`, or
`--overwrite-dates` — use `takeout-metadata-restorer` (or `python -m takeout_metadata_restorer.main`) directly for those.

## Testing

```sh
python -m pytest    # runs with coverage (--cov=takeout_metadata_restorer, term-missing report)
```

Covers the pure logic layers — JSON name matching (`helpers.py`), folder
scanning (`matcher.py`), zip/staging handling (`staging.py`), and the
ExifTool worker's dry-run/error paths (`worker.py`, skipped if `exiftool`
isn't on `PATH`). Coverage config lives in `pyproject.toml`
(`[tool.pytest.ini_options]` addopts).

### Pre-commit hooks

Hooks run in isolated environments (no venv activation needed):

- `ruff check --fix` + `ruff format` — lint and formatting
  ([ruff-pre-commit](https://github.com/astral-sh/ruff-pre-commit))
- `ty check` — type checking ([ty](https://github.com/astral-sh/ty))
- `pytest` — full test suite with coverage, `pytest` + `PyExifTool`
  auto-installed into the hook environment

Lint config lives in `pyproject.toml` (`[tool.ruff]`).

### Commit conventions

This project uses [Conventional Commits](https://www.conventionalcommits.org/)
via [commitizen](https://commitizen-tools.github.io/commitizen/):

```sh
cz commit        # guided commit message prompt (feat/fix/docs/chore/...)
cz check         # verify HEAD commit message conforms
cz bump          # bump version, update CHANGELOG.md, create git tag
```

Format: `type(scope): description` — e.g. `feat(matcher): handle truncated
JSON filenames`, `fix(worker): preserve EXIF date when JSON date is empty`.

The format is **enforced** by a `commit-msg` pre-commit hook (`cz check`) —
non-conventional messages are rejected on `git commit`. `cz commit` is the
easiest way to produce a valid message; `git commit` works too as long as
the message follows the format.

**Installing pre-commit hooks:**

- `pre-commit install --hook-type pre-commit --hook-type commit-msg --install-hooks`

**Testing pre-commit hooks:**

- on staged files: `pre-commit run`
- on all files: `pre-commit run --all-files`

## Output

- Prints match counts up front, per-batch progress, and a final summary of
  updated, unmatched, and errored files.
- `unmatched.log` — written to the current directory, or to
  `--output` when set. Stale logs from previous runs are deleted at startup.
- `errors.log` — written to the current directory, or to `--output` when set.
  Lists per-file processing errors. Only created when errors occur.
- `shared_json.log` — written to the current directory, or to
  `--output` when set. Lists files that borrowed a sibling's JSON (Live Photo videos).

## Notes

- With `-o/--output`, files are modified in a staging copy — your original
  export is never touched. Without it, files are modified in place
  (`-overwrite_original`); keep a backup before running.
- `--from-zips` requires `--output` (there's no in-place mode for archives).
- The script spawns one ExifTool process per worker, so very large `-w`
  values give diminishing returns — 4-8 is usually plenty.

## CI & maintenance

- **GitHub Actions** runs `pre-commit run --all-files` (ruff, ty, pytest
  with coverage) on every push to `main` and on pull requests — see
  `.github/workflows/ci.yml`.
- **PR test comments** — on pull requests, CI posts a sticky comment with the
  test pass/fail summary, overall code coverage, and a list of failing test names.
- **Dependabot** opens weekly PRs for pip dependencies, GitHub Actions,
  and pre-commit hook updates — see `.github/dependabot.yml`.
- **CODEOWNERS** marks `@skbhardwaj` as owner of all files — see
  `.github/CODEOWNERS` (enforcement requires branch protection rules).
- **CHANGELOG.md** is generated from conventional commits by
  `cz bump` / `cz changelog`.

## License

MIT — see [LICENSE](LICENSE).

## Code Structure

```bash
takeout-metadata-restorer/
├── src/takeout_metadata_restorer/          # installable package (src layout)
│   ├── __init__.py
│   ├── main.py                  # CLI + run() orchestration
│   ├── helpers.py               # pure parsing/matching/sniffing utils
│   ├── matcher.py               # folder scan → ScanResult dataclass
│   ├── worker.py                # ExifTool batch writer (ProcessPoolExecutor worker)
│   └── staging.py               # zip extraction, staging copy, clean-output finalize
├── scripts/                     # double-click launchers (no CLI needed)
│   ├── run_takeout_metadata_restorer.command  # macOS
│   └── run_takeout_metadata_restorer.bat      # Windows
├── tests/                       # pytest suite (helpers, matcher, staging, worker)
├── setup.sh                     # one-command setup (venv + deps + hooks)
├── pyproject.toml               # project metadata, deps, ruff + pytest + cz config
├── .pre-commit-config.yaml      # pre-commit hooks (ruff, ty, pytest, commit-msg)
├── .github/
│   ├── workflows/ci.yml         # CI: pre-commit hooks on push/PR
│   ├── dependabot.yml           # weekly dep updates (pip, actions, pre-commit)
│   └── CODEOWNERS               # code ownership (@skbhardwaj)
├── CHANGELOG.md                 # release notes (generated by cz bump)
├── .editorconfig                # editor style defaults
├── .gitattributes               # LF/CRLF rules (shell scripts stay LF)
├── LICENSE                      # MIT
└── .gitignore
```
