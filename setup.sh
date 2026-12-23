#!/usr/bin/env bash
# One-time project setup: venv, deps, pre-commit hooks.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

source .venv/bin/activate
echo "Installing dependencies..."
pip install -e ".[dev]"

echo "Installing pre-commit hooks..."
pre-commit install --hook-type pre-commit --hook-type commit-msg --install-hooks

echo ""
echo "Setup complete. Verify with: pytest && pre-commit run --all-files"
