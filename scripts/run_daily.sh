#!/usr/bin/env bash
# One command for Hoppy's daily ETH-USD research signal.
# Writes output/latest.json and appends output/history.csv.
# Extra arguments are passed through, for example: --no-kronos  --offline
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export HOPPY_SIGNAL_ROOT="$ROOT"
export PYTHONPATH="${ROOT}/src${PYTHONPATH:+:$PYTHONPATH}"
export TOKENIZERS_PARALLELISM="${TOKENIZERS_PARALLELISM:-false}"

if [[ -n "${HOPPY_PYTHON:-}" ]]; then
  PY="$HOPPY_PYTHON"
elif [[ -x "${ROOT}/.venv/bin/python" ]]; then
  PY="${ROOT}/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PY="$(command -v python3)"
else
  PY="$(command -v python)"
fi

exec "$PY" -m hoppy_signal run "$@"
