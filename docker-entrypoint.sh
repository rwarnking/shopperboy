#!/bin/sh
set -e

mkdir -p /app/data
flask --app backend.wsgi:app db upgrade
exec gunicorn --bind 0.0.0.0:5000 --workers 1 --timeout 120 backend.wsgi:app
