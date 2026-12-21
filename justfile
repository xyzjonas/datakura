
[parallel]
default: ci-python ci-js

install:
    uv sync
    cd frontend && npm i

dev:
    uv run manage.py runserver 0.0.0.0:8000

preview:
    cd frontend && npm run build
    uv run gunicorn --bind 0.0.0.0:8081 conf.wsgi

manage *ARGS:
    uv run manage.py {{ARGS}}

worker:
    uv run celery -A conf worker --loglevel=info

beat:
    uv run celery -A conf beat --loglevel=info

redis:
    docker run -it --rm -p 6379:6379 redis:7-alpine

email-server:
    # SMTP - no TLS at :2525, no auth, UI at :5000
    docker run --rm -it -p 5000:80 -p 2525:25 -p 110:110 rnwood/smtp4dev

shell:
    uv run manage.py shell

migrate *ARGS:
    uv run manage.py migrate {{ARGS}}

makemigrations:
    uv run manage.py makemigrations

createsuperuser:
    uv run manage.py createsuperuser --skip-checks --username admin --email admin@gmail.com

lint *ARGS:
    uv run ruff check {{ARGS}}

format:
    uv run ruff format

format-check:
    uv run ruff format --check

type-check:
    uv run mypy

test:
    uv run pytest -n auto

test-serial *ARGS:
    uv run pytest {{ARGS}}

check-migrations:
    uv run manage.py check_migrations

seed:
    uv run manage.py seed

import-products:
    uv run manage.py import_products_csv --file "$HOME/Downloads/products_export.csv"

[working-directory: "frontend"]
ui:
     npm run dev

[working-directory: "frontend"]
openapi-gen:
    npm run openapi-ts

[working-directory: "frontend"]
ui-build:
    npm run build

[working-directory: "frontend"]
test-js:
    npm run test:unit

[working-directory: "e2e-isolated"]
test-e2e:
    npm run test

[working-directory: "frontend"]
eslint:
    npm run lint-check

[working-directory: "frontend"]
ts-check:
    npm run type-check

[working-directory: "frontend"]
generate-assets:
    npm run generate-pwa-assets

[parallel]
ci-js: eslint ts-check test-js

[parallel]
ci-python: lint format-check type-check check-migrations test

# bump version (dev|patch|minor|major), update changelog
release BUMP="patch":
    ./scripts/release.sh {{BUMP}}

docker:
    docker build -t scotch3840/datakura .
    docker push scotch3840/datakura

docker-build:
    docker build -t datakura .

docker-run:
    docker run -it --rm  -p "8082:8000" -e "SECRET_KEY=123456789" -e "JWT_SECRET_KEY=987654321" datakura


import-stock FILE WAREHOUSE:
    uv run manage.py import_warehouse_stock --file "{{FILE}}" --warehouse "{{WAREHOUSE}}"

import-products-json FILE:
    uv run manage.py import_products --file "{{FILE}}"

import-customers-json FILE:
    uv run manage.py import_customers --file "{{FILE}}"

backfill-norms:
    uv run manage.py backfill_norms

run-agent NAME="agent":
    ./scripts/agent-loop.sh "{{NAME}}"

# Android APK (Capacitor) - needs JDK 21 + Android SDK, see .github/workflows/android-apk.yml
[working-directory: "frontend"]
apk-sync:
    npx vite build --mode capacitor
    npx cap sync android

[working-directory: "frontend/android"]
apk: apk-sync
    ./gradlew assembleRelease
