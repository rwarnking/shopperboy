# Shopperboy

[![CI](https://img.shields.io/github/actions/workflow/status/rwarnking/shopperboy/ci.yml?label=CI&logo=github&style=for-the-badge)](https://github.com/rwarnking/shopperboy/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/rwarnking/shopperboy?style=for-the-badge)](LICENSE)

## Table of Contents

- [Description](#description)
- [Features](#features)
  - [Running v0.1.0](#running-v010)
- [Development](#development)
  - [Dependencies](#dependencies)
  - [Docker persistence](#docker-persistence)
- [License](#license)

## Description
Shopperboy is a household information system for money, groceries, inventory,
recipes, and media. Version 0.1.0 establishes the Flask, SQLAlchemy, Vue,
database migration, dark-theme navigation, test, and container foundations.
Feature domains are implemented in later versioned releases.

## Features

- Flask REST API and database health endpoints
- Vue 3 application shell with Vue Router and dark theme
- SQLite database migrations
- Docker deployment with persistent data
- Automated backend and frontend test setup

## Running v0.1.0

The recommended deployment is Docker Compose:

```sh
cp .env.example .env
docker compose up --build -d
```

Open `http://localhost:5000`. The container runs migrations automatically and
starts the production Gunicorn server. Set `SHOPPERBOY_SECRET_KEY` before
internet exposure.

For a local backend:

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt
flask --app backend.wsgi:app db upgrade
flask --app backend.wsgi:app run
```

For Windows PowerShell, activate the environment with
`.venv\Scripts\Activate.ps1`.

In another terminal:

```sh
cd frontend
npm ci
npm run dev
```

## Development

### Dependencies

- Node.js 22.22.2+ or 24.15.0+ (LTS), or 26+
- npm
- Python 3.11 or later
- Docker for deployment verification

Backend commands:

```sh
pytest
ruff check .
flask --app backend.wsgi:app db upgrade
```

CI also runs Ruff through Super-Linter.

Frontend commands:

```sh
cd frontend
npm ci
npm run dev
npm run lint:typescript
npm run lint:vue
npm test
npm run build
```

## Docker persistence

Docker Compose stores SQLite data in the `shopperboy-data` named volume mounted
at `/app/data`. Container replacement does not remove that volume. Back it up
by copying the database file only while the container is stopped. Restore by
placing `shopperboy.db` in the volume at `/app/data`, then start the container
to apply migrations.

## License

Distributed under the [MIT License](LICENSE).
