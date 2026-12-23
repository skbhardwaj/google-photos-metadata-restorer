#!/usr/bin/env bash
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1

echo "=================================================="
echo "  Google Takeout Metadata Fixer Launcher (macOS)"
echo "=================================================="
echo ""

# Check Python 3
if ! command -v python3 >/dev/null 2>&1; then
    echo "[ERROR] python3 was not found."
    echo "Install it via Homebrew (brew install python) or python.org."
    read -n 1 -s -r -p "Press any key to exit..."
    exit 1
fi

# Check ExifTool
if ! command -v exiftool >/dev/null 2>&1; then
    echo "[ERROR] exiftool was not found."
    echo "Install it via Homebrew: brew install exiftool"
    read -n 1 -s -r -p "Press any key to exit..."
    exit 1
fi

# Create/use local virtual environment so macOS PEP 668 never blocks pip
if [ ! -d ".venv" ]; then
    echo "Setting up local Python virtual environment..."
    python3 -m venv .venv
fi

source .venv/bin/activate

if ! python -c "import exiftool" >/dev/null 2>&1; then
    echo "Installing PyExifTool..."
    pip install PyExifTool
fi

# Prompt for inputs (supports drag-and-drop from Finder)
read -r -p "Drag & drop your Takeout folder (with .zip files or extracted folders) here, then press Enter: " INPUT_DIR
# Strip quotes and trailing spaces added by Finder drag-and-drop
INPUT_DIR=$(echo "$INPUT_DIR" | sed -e "s/^['\"]//" -e "s/['\"]$//" -e "s/[[:space:]]*$//")

read -r -p "Does this folder contain .zip files to extract and merge? (y/n) [Default: y]: " IS_ZIPS
IS_ZIPS=${IS_ZIPS:-y}

read -r -p "Drag & drop your CLEAN OUTPUT folder here (or press Enter for default): " OUTPUT_DIR
OUTPUT_DIR=$(echo "$OUTPUT_DIR" | sed -e "s/^['\"]//" -e "s/['\"]$//" -e "s/[[:space:]]*$//")

EXTRA_ARGS=()
if [[ "$IS_ZIPS" =~ ^[Yy]$ ]]; then
    if [ -z "$OUTPUT_DIR" ]; then
        BASE="${INPUT_DIR%/}"
        OUTPUT_DIR="${BASE}_Clean_Output"
        echo "Defaulting output folder to: $OUTPUT_DIR"
    fi
    EXTRA_ARGS+=(--from-zips --output "$OUTPUT_DIR")
else
    if [ -n "$OUTPUT_DIR" ]; then
        EXTRA_ARGS+=(--output "$OUTPUT_DIR")
    fi
fi

echo ""
echo "Running takeout-metadata-restorer..."
echo "--------------------------------------------------"
PYTHONPATH="$ROOT/src" python -m takeout_metadata_restorer.main "$INPUT_DIR" "${EXTRA_ARGS[@]}"
echo "--------------------------------------------------"
echo ""
read -n 1 -s -r -p "Done! Press any key to close this window..."
