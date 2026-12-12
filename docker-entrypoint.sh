#!/bin/sh
set -e

case "${SHOPPERBOY_SECRET_KEY:-}" in
  ""|replace-with-a-long-random-value|development-only-change-me)
    echo "Set SHOPPERBOY_SECRET_KEY to a unique random secret." >&2
    exit 1
    ;;
esac

mkdir -p /app/data
flask --app backend.wsgi:app db upgrade
exec gunicorn --bind 0.0.0.0:5000 --workers 1 --timeout 120 backend.wsgi:app
