#!/usr/bin/env sh
# OpenFont launcher for macOS / Linux: sets up a virtual environment on first run, then starts the app.
set -e
cd "$(dirname "$0")"

PY=python3
command -v "$PY" >/dev/null 2>&1 || PY=python
if ! "$PY" -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>/dev/null; then
  echo "OpenFont needs Python 3.10 or newer: https://www.python.org/downloads/"
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "First run: setting up OpenFont. This takes a minute..."
  "$PY" -m venv .venv
fi

# Install dependencies on first run, and again whenever requirements.txt changes.
if ! cmp -s requirements.txt .venv/requirements.installed; then
  .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
  cp requirements.txt .venv/requirements.installed
fi

exec .venv/bin/python app.py "$@"
