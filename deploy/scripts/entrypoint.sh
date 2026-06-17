#!/bin/sh
set -e

WORKERS="${UVICORN_WORKERS:-1}"

exec uvicorn src.main:app \
  --host "${API_HOST:-0.0.0.0}" \
  --port "${API_PORT:-8000}" \
  --workers "${WORKERS}" \
  --timeout-keep-alive 75 \
  --limit-concurrency 1000
