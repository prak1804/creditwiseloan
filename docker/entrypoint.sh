#!/bin/sh
# Container start-up: wait for the database, apply migrations, create the initial admin (if configured),
# optionally seed demo applications, then start Gunicorn.
set -e

if [ -n "$DATABASE_URL" ]; then
  echo "entrypoint: waiting for database..."
  python - <<'PY'
import os, sys, time
import dj_database_url, psycopg
cfg = dj_database_url.parse(os.environ["DATABASE_URL"])
ssl = "require" if os.environ.get("DB_SSL_REQUIRE", "").lower() in ("1", "true") else "prefer"
for i in range(60):
    try:
        psycopg.connect(host=cfg["HOST"], port=cfg["PORT"] or 5432, user=cfg["USER"], password=cfg["PASSWORD"],
                        dbname=cfg["NAME"], connect_timeout=3, sslmode=ssl).close()
        print("entrypoint: database is ready"); sys.exit(0)
    except Exception as e:
        print(f"entrypoint: database not ready ({e.__class__.__name__}), retry {i+1}/60"); time.sleep(2)
sys.exit("entrypoint: database unavailable")
PY
fi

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
