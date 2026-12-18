#!/bin/sh
# Container start-up: wait for the database, apply migrations, create the initial admin (if configured),
# optionally seed demo applications, then start Gunicorn.
set -e

python manage.py wait_for_db --timeout "${DB_WAIT_TIMEOUT:-120}"

if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
  python manage.py migrate --noinput
  python manage.py createcachetable
fi
python manage.py ensure_admin
if [ -n "$SEED_DEMO_APPLICATIONS" ] && [ "$SEED_DEMO_APPLICATIONS" != "0" ]; then
  python manage.py import_csv_applications --limit "$SEED_DEMO_APPLICATIONS" --predict
fi

case "$1" in
  web)
    exec gunicorn creditwise.wsgi:application \
      --bind "0.0.0.0:${PORT:-8000}" \
      --workers "${GUNICORN_WORKERS:-2}" \
      --threads "${GUNICORN_THREADS:-2}" \
      --timeout "${GUNICORN_TIMEOUT:-60}" \
      --access-logfile - --error-logfile - \
      --preload ;;
  *)
    exec "$@" ;;
esac
