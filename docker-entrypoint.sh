#!/bin/sh
set -e

case "${SHOPPERBOY_SECRET_KEY:-}" in
  ""|replace-with-a-long-random-value|development-only-change-me)
    echo "Set SHOPPERBOY_SECRET_KEY to a unique random secret." >&2
    exit 1
    ;;
esac

mkdir -p /app/data
chown -R shopperboy:shopperboy /app/data
gosu shopperboy flask --app backend.wsgi:app db upgrade
exec gosu shopperboy python -m backend.supervisor
