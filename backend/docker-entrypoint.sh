#!/bin/sh
# Container start-up: check the configuration, optionally migrate and load sample
# data, then serve the API.
#   RUN_MIGRATIONS=1   apply Alembic migrations first (Docker Compose sets it; on
#                      Render migrations run as the pre-deploy step instead)
#   SEED_SAMPLE_DATA=0 skip sample data in development
# Sample data is never loaded when ENVIRONMENT is production or staging.
set -e

# Refuses to continue with development settings in staging/production.
python -m app.core.config

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  echo "Applying database migrations..."
  alembic upgrade head
fi

case "${ENVIRONMENT:-development}" in
  production|staging)
    echo "ENVIRONMENT=${ENVIRONMENT}: not loading sample data"
    ;;
  *)
    if [ "${SEED_SAMPLE_DATA:-1}" = "1" ]; then
      echo "Loading sample data if the catalogue is empty..."
      python -m app.seed
    fi
    ;;
esac

# Behind a proxy (Docker network, Render) uvicorn trusts X-Forwarded-* only from
# FORWARDED_ALLOW_IPS (uvicorn's own variable; default 127.0.0.1).
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers
