#!/bin/sh
set -eu

cd /app/backend
alembic upgrade head
python -m app.core.seed
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
