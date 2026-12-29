#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "Preparing a private Python environment..."
  python3 -m venv .venv
fi
py=.venv/bin/python
if ! "$py" -c 'import sys; assert sys.version_info >= (3,13)'; then
  echo "Python 3.13 or newer is required." >&2
  exit 1
fi
if [ ! -f .venv/.installed ] || [ pyproject.toml -nt .venv/.installed ] || [ requirements.txt -nt .venv/.installed ] || ! "$py" -c 'import fastapi, uvicorn, jsonschema, tomlkit'; then
  installed=0
  attempt=1
  while [ "$attempt" -le 3 ]; do
    echo "Installing Python dependencies (attempt $attempt/3)..."
    if "$py" -m pip install --retries 3 --timeout 30 -r requirements.txt; then
      installed=1
      break
    fi
    if [ "$attempt" -lt 3 ]; then sleep $((attempt * 2)); fi
    attempt=$((attempt + 1))
  done
  if [ "$installed" -ne 1 ]; then
    echo "Dependency installation failed. Check your network, then run start.sh again to retry." >&2
    exit 1
  fi
  touch .venv/.installed
fi
echo "Starting CommuniCore..."
command=launch
if [ "${1-}" = "--demo" ]; then command=demo; shift; fi
if [ "$command" = demo ]; then exec "$py" -m communicore demo --open "$@"; fi
exec "$py" -m communicore launch "$@"
