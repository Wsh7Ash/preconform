#!/usr/bin/env bash
# Run every corpus and fail if any case does not pass.
# Override the interpreter with PYTHON=/path/to/python.
set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON_BIN="${PYTHON:-}"
if [ -z "$PYTHON_BIN" ]; then
  if command -v python >/dev/null 2>&1; then
    PYTHON_BIN=python
  elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN=python3
  else
    echo "demo.sh: no python interpreter found; set PYTHON" >&2
    exit 2
  fi
fi

"$PYTHON_BIN" -m preconform corpus
"$PYTHON_BIN" -m preconform demo
