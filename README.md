# Shopperboy

[![CI](https://img.shields.io/github/actions/workflow/status/rwarnking/shopperboy/ci.yml?label=CI&logo=github&style=for-the-badge)](https://github.com/rwarnking/shopperboy/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/rwarnking/shopperboy?style=for-the-badge)](LICENSE)

## Table of Contents

- [Description](#description)
- [Features](#features)
  - [Running v0.11.0](#running-v0110)
- [Development](#development)
  - [Dependencies](#dependencies)
  - [Docker persistence](#docker-persistence)
- [License](#license)

## Description

Shopperboy is a household information system for money, groceries, inventory,
recipes, and media. Version 0.11.0 adds a dashboard and cross-domain analysis.

## Features

- Flask REST API and database health endpoints
- Vue 3 application shell with Vue Router and dark theme
- SQLite database migrations
- Docker deployment with persistent data
- Registration, login, logout, persistent sessions, and individual timezones
- Household invitations, explicit merge approval, and member roles
- One-time main-admin bootstrap and application-admin management
- Seeded grocery catalog with admin-managed categories and reviewed proposals
- Individual grocery and product ratings with household-visible history
- Bank, credit card and cash accounts, transactions, transfers and savings
- Recurring income and expenses with automatic recovery after downtime
- Shopping lists, purchase items, private prices and purchase-time ratings
- Household stock, purchase transfers, consumption and adjustment history
- Recipes, meal calendar, cooking, shopping suggestions and recipe ratings
- Local English/German receipt OCR, review, and atomic purchase recording
- Household media, episode hierarchies, activity sessions and personal ratings
- Period comparisons and money-over-time overview
- Dashboard and D3 analysis of finances, groceries, recipes, and media
- Automated backend and frontend test setup

## Running v0.11.0

The recommended deployment is Docker Compose:

```sh
cp .env.example .env
# Replace SHOPPERBOY_SECRET_KEY in .env with a unique random secret.
# For example, generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose up --build -d
```

Open `http://localhost:5000` and register the first account. The container runs
migrations automatically and starts Gunicorn and the recurring worker as an
unprivileged user. Startup updates ownership of the persistent data directory
to support existing volumes. The placeholder secret is
rejected; never commit the real `.env` file. Keep the same secret across
restarts or existing sessions will stop working.

The default bind address is loopback only. To allow NAS network access, set
`SHOPPERBOY_BIND_ADDRESS` appropriately and use a trusted HTTPS reverse proxy;
set `SESSION_COOKIE_SECURE=true` when HTTPS is enabled. Do not expose the app
directly to the internet; use a reverse proxy with TLS and login rate limiting.
There is currently no password reset or user removal.

After registering, a trusted server operator can bootstrap the main-admin once:

```sh
docker compose exec shopperboy flask --app backend.wsgi:app \
  bootstrap-main-admin USERNAME
```

Only the main-admin can grant or revoke application admin access from Settings.
An application admin cannot access another household's private data. A
read-and-write member can invite a user from another household; any
read-and-write member of that household can accept and explicitly choose the
merged household name. The source household's members retain their accounts
and roles. Other pending invitations remain available when possible.
If both households have a default payment method, the recipient must explicitly
choose which one to retain. Both households' accounts, cash balances,
categories, and transactions are preserved. For conflicting meal dates, select
which household's entry stays on the calendar; the other entry and its cooking
history remain archived.

Open Catalog and ratings to browse groceries, submit item or product proposals,
and rate them. Any signed-in user can propose changes; an application admin
reviews them and manages categories. Ratings can be changed only by their owner
with a read-and-write role, and are visible only within that user's household.
Changes less than an hour apart share a history entry, while individual changes
are retained for future purchase-time analysis.

On the Money page, set up bank, credit card or cash accounts with their opening
amounts and effective dates. Add categories, choose a default payment method,
and record income, expenses and transfers. Transactions, transfers and opening
balances can be corrected; previous values remain available in correction
history. Money is stored as integer euro cents, rounding decimal input to the
nearest cent with ties away from zero. Dates without a known time remain
untimed. An ambiguous or nonexistent local time is rejected; when untimed
entries cannot be placed reliably across a timezone or opening boundary, the
affected balance is shown as unavailable rather than guessed. Savings are
recorded income minus recorded expenses, excluding transfers, grouped by the
date originally recorded. End-of-day balances use the viewing user's timezone.
Recurring rules record weekly, monthly or yearly transactions automatically.
The rule owner’s current timezone determines new occurrences; recorded
transactions retain their original timezone and can be corrected with history.
An absent month day is moved to the first valid day after it. Nonexistent local
times move forward to the first valid instant; ambiguous times use the first
occurrence. Rules can be edited or ended without rewriting history, and their
next occurrence can be skipped. Overdue transactions are recorded under the old
rule before an edit; an inactive rule does not generate transactions for its
inactive period.

The Docker container runs a recurring worker alongside the web server. It
checks for due occurrences at startup and every 30 seconds; missed occurrences
are recovered after downtime. Worker errors are logged and retried, and the
container exits if either service stops unexpectedly. For local development,
run `python -m backend.worker` in a separate terminal after migrating the
database, in addition to the web server. Keep one or more workers running
while the application is in use; database constraints and household locks
prevent duplicate occurrences across concurrent workers.

On the Shopping page, create household lists and add a general grocery or a
specific product. Count and package quantities must be whole; weight and volume
can have up to six decimal places. Completing a list item records neither a
purchase nor inventory. Completed items remain visible and can be reopened.
Lists and items can be archived and restored without losing linked history.

To record a purchase item, first create an expense on the Money page, then
attach the product, quantity, optional unit price, total paid and optional
adjustment on Shopping. The entered total is preserved independently of unit
price and quantity. A purchase can link a whole matching list item, but not a
partial quantity; linking does not complete it. Product pages display the
household's price history and totals. Unit-price statistics are grouped by the
exact recorded unit, without conversion. Purchase corrections retain history.
Price-versus-rating analysis uses a selected household member's rating at
purchase time; it omits missing or ambiguous ratings and unknown unit prices.

On Inventory, add a general grocery or specific product manually, or add an
identified purchase in full. Each purchase can enter inventory only once.
Purchase corrections do not change stock already recorded; use an inventory
adjustment if needed. Record additions, consumption, removals and adjustments
against individual entries. Weight and volume convert between g/kg and ml/l;
count and package cannot be converted to other dimensions. Stock cannot become
negative, and depleted entries retain their history. Entries include acquisition
date and optional location; expiry dates are not tracked.
Manual stock can optionally link a whole matching shopping-list item without
completing it. Inventory added from a linked purchase retains the link through
that purchase.

Inventory write API requests require a unique UUID `request_key`. Retry an
uncertain request with the same key and identical payload to avoid recording it
twice; reusing a key with different data is rejected. Inventory events also
require the entry's current `version`.

On Recipes, create a recipe with general or specific ingredients, then plan one
meal per day. Planned quantities reserve stock in date order for estimates but
do not physically consume it. A general ingredient may use a matching general
entry or a product of that grocery. Each ingredient uses one inventory entry;
review and select the entry before cooking. Fractional counted or packaged
ingredients, incompatible units and insufficient stock must be corrected
before cooking. Recording cooking atomically saves the event and consumption.
Its request ID can be retried without consuming stock twice. Cooking captures
the recipe and quantities as they were; correcting a cooked meal does
not rewrite stock, so adjust inventory separately when needed.

Review missing ingredients for a recipe or all planned meals before adding
selected suggestions to a shopping list. Planning estimates choose the largest
remaining compatible entry for each ingredient, in date order; they never sum
multiple entries for one ingredient. If stock or plans change before
confirmation, review the refreshed suggestions. Product pages link household
recipes; recipe ratings are separate from product ratings.

On Receipts, upload or photograph a JPEG, PNG or WebP image up to 10 MiB,
or enter the details manually. OCR runs locally using Tesseract with English
and German; images are discarded immediately after extraction and never sent
to an external service. Review all extracted fields and product suggestions.
The itemized sum may be less than the receipt total, with the difference
remaining unitemized, but it cannot exceed the total. Confirmation atomically
records the expense, purchases and any selected inventory. Retry an uncertain
confirmation without editing it; the same request ID prevents duplicates.
Unidentified purchases can remain unresolved and be identified later on
Shopping. Product proposals require admin review; accepted or resolved
proposals automatically identify linked purchases without exposing receipt
details to reviewers. Add those purchases to Inventory after identification.

On Media, add movies, series, books or games. Add seasons to a series and
episodes to a season; record TV sessions on episodes. Metadata and duration
are optional. Each session records a local start time in the member's timezone,
minutes spent, an optional progress position and note. Time spent is the sum
of sessions (including rewatches); position is the latest explicitly recorded
position by session start time, not the sum. A known duration shows that
position as minutes and a percentage. Series and season time totals include
their episodes. Completion is always manual; mark a movie complete only after
watching it from start to finish. Each household member can independently
rate a movie, series, season, episode, book or game and view rating history.

The media API uses `/api/v1/media`: `GET` lists household records with
`page`, `roots`, `kind`, `parent_id` and `q` filters; `POST` creates a record.
`GET` and `PATCH /media/<id>` read and update metadata and manual completion;
updates require the current `version`. Seasons require a series `parent_id`,
and episodes require a season `parent_id`. The `GET` and `POST` endpoints at
`/media/<id>/activities` list or record sessions; series and season lists
include their episodes, but new TV sessions must name an episode. A session
contains `activity_type` (`watch`, `read` or `play`), `started_at` as a local
`YYYY-MM-DDTHH:MM` date and time in the current user's timezone, positive
integer `duration_minutes`, optional integer `progress_minutes` and `note`,
and a UUID `request_key`. Retry with the same key and identical data. Session
responses return UTC `started_at` and the recorded timezone. Ratings use
`GET` and `POST /media/<id>/ratings`, with optional `user_id` when reading.
List endpoints return `next_page`; errors use the standard JSON
`error.message`. Media and activity records are retained rather than deleted.

The Dashboard summarizes the current month and recent household activity.
Analysis shows recorded financial flows and balances, itemized groceries,
consumption, product ratings and prices, recipe use and costs, and media
activity. Missing information is unavailable, not zero; a recorded balance
is not necessarily a complete bank balance. Transfers do not count as income
or expenses. Charts are approximate; exact amounts are shown in the text.

Analysis date filters apply to the transaction's recorded date for money and
purchases, and to the viewing member's timezone for consumption, cooking and
media sessions. Grocery category applies only to purchase summaries; minimum
count applies only to products. Product and recipe ratings and media rating
distributions are the selected member's current ratings, regardless of dates.
The separate price-versus-rating section has its own filters and uses ratings
at purchase time. It omits missing or ambiguous ratings and unknown prices.
Prices are grouped by their recorded unit; consumption is grouped by base
unit without combining count, package, weight and volume.

Recipe costs use cooking snapshots and the proportional recorded purchase
total for consumed inventory. A cooking's cost is unavailable if any stock
lacks purchase provenance, has a corrected purchase, or was increased before
cooking. Totals cover only cookings with known costs; the page shows the number
of covered cookings alongside the total. The authenticated `/api/v1/analysis`
endpoints `dashboard`, `overview`, `products` and `recipes` are restricted to
the current household. The latter three accept `start`, `end`, `user_id`,
`category_id`, and `minimum_count`; product and recipe results are paginated.

For a local backend:

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export SHOPPERBOY_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
flask --app backend.wsgi:app db upgrade
flask --app backend.wsgi:app run
```

For Windows PowerShell, activate the environment with
`.venv\Scripts\Activate.ps1` and set a secret with
`$env:SHOPPERBOY_SECRET_KEY = "<unique-random-secret>"`.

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
- Tesseract OCR with the `eng` and `deu` language data (included in Docker)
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
npx playwright install firefox
npm run test:browser
```

Browser tests start a disposable local backend and require Python dependencies,
Firefox installed by Playwright, and a frontend build. They do not use the NAS
database.

## API

The versioned API uses JSON. `GET /api/v1/auth/csrf` provides a CSRF token for
the current session; send it as `X-CSRF-Token` for every POST or PATCH, including
registration and login. Session cookies are HTTP-only and SameSite=Lax. The
server resolves the user and household from the session, not client IDs.

- `POST /api/v1/auth/register`, `/login`, and `/logout`; `GET /auth/me`
- `PATCH /api/v1/account` updates the signed-in user's IANA timezone.
- `GET /api/v1/household` and `PATCH /household/members/<id>` view membership
  and change roles.
- `GET` and `POST /api/v1/household/invitations` list or create invitations;
  `POST /household/invitations/<id>/accept` accepts one with
  `household_name_from` set explicitly to `source` or `target`.
- `GET /api/v1/admin/users?page=1` and `PATCH /admin/users/<id>` are limited
  to the main-admin. User lists contain up to 50 entries and `next_page`.
- `GET /api/v1/catalog/categories`, `/catalog/items`, and `/catalog/products`
  browse the shared catalog; item and product detail endpoints append `/<id>`.
  Category changes use `POST /catalog/categories`, `PATCH /catalog/categories/<id>`,
  and `POST` to `/<id>/retire` or `/<id>/merge` (with `target_id`).
- `POST /api/v1/catalog/proposals` submits an item or product `create` or
  `update` proposal. `GET /catalog/proposals` lists the caller's proposals;
  admins may use `scope=all` and review with `POST /catalog/proposals/<id>/review`
  using `accept`, `reject`, or `resolve` and an existing `resolved_id`.
- `POST /api/v1/ratings` saves the caller's `kind`, `target_id`, integer
  `value`, and optional `comment`. `GET /ratings` takes `kind`, `target_id`,
  and an optional household member `user_id`. Catalog and history listings
  accept `page` and return `next_page`.
- `/api/v1/money/accounts`, `/categories`, `/transactions`, and `/transfers`
  list and create household records. Accounts, transactions, and transfers
  support `PATCH /<id>` corrections and `GET /<id>/revisions`. Amounts are
  decimal strings in euros; dates use `YYYY-MM-DD` and times are optional.
  Corrections must include the last-read `version`; stale edits return 409.
- `GET` and `PATCH /api/v1/money/default-payment` read and set the household
  account used as the default. `GET /money/overview` accepts `period` values
  `current_month`, `previous_month`, `current_year`, `previous_year`,
  `month` (with `month=YYYY-MM`) or `custom` (with `start` and `end` dates).
  It reports period savings, cumulative balances, comparisons and time-series
  values. A null balance or percentage represents unavailable information.
- `GET` and `POST /api/v1/money/recurring-rules` list and create rules;
  `PATCH /money/recurring-rules/<id>` edits a rule, and a POST to
  `/money/recurring-rules/<id>/skip` skips its next occurrence. Mutations of
  existing rules require the last-read `version`. The `day` is Monday=1
  through Sunday=7 for weekly rules and a day of the month otherwise;
  yearly rules also specify `month`. The transaction response includes
  `recurring_rule_id` for generated entries.
- `GET` and `POST /api/v1/shopping/lists`, `PATCH /shopping/lists/<id>`,
  and `GET` or `POST /shopping/lists/<id>/items` manage shopping lists.
  `PATCH /shopping/items/<id>` edits, completes, reopens, archives or restores
  an item. Set `include_archived=1` to list archived plans. Updates require
  the last-read `version`. Items identify exactly one `item_id` or `product_id`;
  quantities are decimal strings in `count`, `package`, `g`, `kg`, `ml` or `l`.
- `GET` and `POST /api/v1/shopping/purchases` list and create purchase items
  attached to an existing household expense. `PATCH /shopping/purchases/<id>`
  corrects one, with `GET /shopping/purchases/<id>/revisions` for history.
  A `shopping_item_id`, when supplied, must match a whole, not partially
  fulfilled list item. Prices and totals are decimal strings in euros.
- `GET /api/v1/shopping/products/<id>/prices` returns household-private
  purchase history and exact-unit price summaries. `GET /shopping/price-rating`
  accepts `user_id`, `category_id`, `start`, `end`, `minimum_count` and `page`.
  Results exclude purchases without a known unit price or determinable
  purchase-time rating; the minimum count includes all matching purchases.

API errors use an HTTP error status and `{"error":{"message":"..."}}`.

## Docker persistence

Docker Compose stores SQLite data in the `shopperboy-data` named volume mounted
at `/app/data`. Container replacement does not remove that volume. Back it up
by copying the database file only while the container is stopped. Restore by
placing `shopperboy.db` in the volume at `/app/data`, then start the container
to apply migrations. Back up before upgrading; the v0.6.0 migration preserves
existing account and household data.

## License

Distributed under the [MIT License](LICENSE).
