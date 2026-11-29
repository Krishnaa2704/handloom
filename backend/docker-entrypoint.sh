#!/bin/sh
set -e
echo "Applying database migrations..."
alembic upgrade head
echo "Loading sample data if the catalogue is empty..."
python -m app.seed
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
