#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
py=.venv/bin/python
if ! "$py" -c 'import sys; assert sys.version_info >= (3,13)'; then
  echo "Python 3.13 or newer is required." >&2
  exit 1
fi
if [ ! -f .venv/.installed ] || [ pyproject.toml -nt .venv/.installed ] || [ requirements.txt -nt .venv/.installed ] || ! "$py" -c 'import fastapi, uvicorn, jsonschema, tomlkit'; then
  "$py" -m pip install -r requirements.txt
  touch .venv/.installed
fi
exec "$py" -m communicore launch "$@"
