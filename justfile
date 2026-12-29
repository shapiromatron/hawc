set positional-arguments
set dotenv-load

[private]
list:
    @just --list --unsorted

# Sync dev environment after code checkout
[group('global')]
sync:
    uv sync --all-groups --all-packages
    bun install --cwd frontend
    uv run python manage.py migrate
    uv run python manage.py recreate_views

# Build package
[group('global')]
build:
    bun run --cwd ./frontend build
    uv run python manage.py set_git_commit --skip-checks
    uv build --wheel --clear
    uv export --quiet --no-dev --frozen --no-annotate --no-header --no-emit-local --output-file=dist/requirements.txt

# Generate lines of code report
[group('global')]
loc:
    cloc \
        --exclude-dir=migrations,node_modules,public,private,vendor,venv \
        --exclude-ext=json,yaml,svg,toml,ini \
        --vcs=git \
        --counted loc-files.txt \
        --md \
        .

# Fix formatting issues where possible (python, js, html)
[group('global')]
format-all: format format-js format-html

# Check formatting issues (python, js, html)
[group('global')]
lint-all: lint lint-js lint-html

# Run manage.py commands
[group('python')]
manage *extra:
    uv run manage.py "$@"

# Run python developer environment
[group('python')]
dev *extra:
    uv run python manage.py runserver "$@"

# Run python tests
[group('python')]
test *extra:
    uv run py.test "$@"

# Run integration tests (requires `just dev-js`)
[group('python')]
test-integration *extra:
    uv run playwright install --with-deps chromium
    INTEGRATION_TESTS=1 uv run py.test -sv tests/integration/ "$@"

# Run integration tests in debug mode (requires `just dev-js`)
[group('python')]
test-integration-debug *extra:
    uv run playwright install --with-deps chromium
    INTEGRATION_TESTS=1 PWDEBUG=1 uv run py.test -sv tests/integration/ "$@"

# Run python coverage and create HTML report
[group('python')]
coverage *extra:
    uv run pytest -n auto --maxprocesses=6 --dist=loadfile --cov=hawc --cov=client --cov-report html "$@"

# Fix python formatting issues where possible
[group('python')]
format:
    uv run ruff format .
    uv run ruff check . --fix --show-fixes

# Check python formatting issues
[group('python')]
lint:
    uv run ruff format . --check
    uv run ruff check .

# Fix HTML formatting issues where possible
[group('python')]
format-html:
    uv run djangofmt hawc/
    uv run djangofmt check --fix hawc/

# Check HTML formatting issues
[group('python')]
lint-html:
    uv run djangofmt --check hawc/
    uv run djangofmt check --no-fix hawc/

# Run javascript developer environment
[group('js')]
dev-js *extra:
    bun run --cwd ./frontend dev "$@"

# Run javascript tests
[group('js')]
test-js *extra:
    bun run --cwd ./frontend test "$@"

# Fix javascript formatting issues where possible
[group('js')]
format-js:
    bun run --cwd ./frontend format

# Check javascript formatting issues
[group('js')]
lint-js:
    bun run --cwd ./frontend lint

# Build documentation
[group('docs')]
docs:
    cd docs && uv run mkdocs build --strict

# Run documentation server
[group('docs')]
docs-serve:
    cd docs && uv run mkdocs serve -a localhost:8010

# Build client package
[group('client')]
client-build:
    cd client && uv build --wheel --clear

# Upload client package to testpypi
[group('client')]
client-upload-testpypi: client-build
    cd client && uv publish --publish-url=https://test.pypi.org/legacy/

# Upload client package to pypi
[group('client')]
client-upload-pypi: client-build
    @echo "Cannot run locally; use GitHub Actions"
    @exit 1
