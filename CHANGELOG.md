# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
Entries are generated from [Conventional Commits](https://www.conventionalcommits.org/)
via `cz changelog` / `cz bump`.

## [Unreleased]

## [0.1.0] - 2026-12-23

### Added

- Google Takeout metadata restoration: date taken, GPS coordinates, and
  descriptions written back to media files via ExifTool
- Takeout JSON sidecar matching with support for numbered duplicates,
  edited variants, truncated filenames, and title-based fallbacks
- Live Photo fallback — videos borrow their same-stem still image's JSON
- `--from-zips` mode to extract and merge Takeout zip archives
- Non-destructive `-o/--output` mode producing clean media-only folders
- Parallel processing across multiple ExifTool worker processes
- Preservation of existing camera EXIF dates (opt-out via `--overwrite-dates`)
- OS timestamp sync so files sort by photo date
- Mislabeled-file detection via magic bytes (e.g. JPEG data named `.HEIC`)
- Double-click launchers for macOS (`.command`) and Windows (`.bat`)
- pytest suite, ruff + ty lint/type checks, pre-commit hooks with
  commit-message enforcement, GitHub Actions CI, and Dependabot
