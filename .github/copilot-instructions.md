# Health Assessment Workspace Collaborative (HAWC)

HAWC is a web-based platform for capturing, analyzing, and sharing data related to human-health assessments of chemicals and environmental exposures. It supports hazard identification and quantitative risk assessment workflows for researchers and regulatory agencies.

## Folder Structure

- `hawc/`: Python Django backend application
- `hawc/client/`: Python client package
- `frontend/`: JavaScript/React frontend application
- `frontend/tests/`: JavaScript/React tets
- `compose/`: Docker Compose files and deployment configuration
- `tests/`: Python backend tests
- `tests/integration/`: Python integration tests which require the JavaScript code to be compiled. This can be done either in a separate process (via `just dev-js`; preferred) or built (via `bun run --cwd ./frontend build`).
- `docs/`: documentation for development and overall structure of application

## Getting Started

To set up your development environment from scratch, ensure uv and bun (v1.4.5) are installed, and then run these
commands:

```bash
uv sync --all-groups
source .venv/bin/activate
just sync-dev
```

This will install all Python and JavaScript dependencies and run the initial database migrations.

Before running any other commands, ensure your virtual environment is activated:

```bash
source .venv/bin/activate
```

Once your environment is set up, you can start the development servers.

- **Run Python backend:** `just dev`
- **Run JavaScript frontend:** `just dev-js`

## Libraries and Frameworks

- **Backend:** Python 3.14, Django, uv (dependency management, packaging)
- **Frontend:** React, MobX, Bun (runtime, dependency management, bundler, formatter, type checker)
- **Testing:** Pytest, Coverage.py, Playwright (integration), Bun test (JS unit tests)

The HAWC application is a mixture of Django HTML templates for some pages, and then a Django API plus JavaScript application for serving more dynamic pages. We use simpler HTML templates where possible, and only use JavaScript for more complex interactions. We are increasingly using htmx for more complex django HTML template based interactions.

## Code Standards (Linting/Formatting)

- **Python:**
   - Lint with `just lint` (ruff)
   - HTML linting with `just lint-html`
- **JavaScript:**
   - Lint with `bun run --cwd ./frontend lint` (uses `bun check` and `bun fmt --check`)

## Testing (Python)

Run backend tests: `pytest --record-mode=none`

## Testing (JavaScript)

Run frontend tests: `bun run --cwd ./frontend test`

## Testing (Integration)

Integration tests require both backend and frontend to be available.  The integration tests are run using Python and the playwright integration to check browser interactions.

Python integration tests which require the JavaScript code to be compiled. To compile:

- **Preferred:** Start the frontend in a separate process: `just dev-js`
- **Alternative:** Build the frontend before running integration tests: `bun run --cwd ./frontend build`

The preferred approach allows for faster development cycles since it doesn't require a compile step.

To run integration tests: `py.test -sv tests/integration/`

## Agent Development Workflow

When making changes to the codebase, please follow the appropriate workflow below.

### Python (Backend)

1. Make required code changes in the `hawc/` directory.
2. Run `just lint` to ensure code is properly formatted.
3. Run `just test` to run backend unit tests.

### JavaScript (Frontend)

1. Make required code changes in the `frontend/` directory.
2. Run `just lint-js` to ensure code is properly formatted.
3. Run `just test-js` to run frontend unit tests.

### Integration Testing

For changes that may impact both the frontend and backend, run integration tests.

1. Ensure the frontend development server is running with `just dev-js`.
2. In a separate terminal, run `INTEGRATION_TESTS=1 py.test -sv tests/integration/`.

## References:

* See GitHub actions in `.github/workflows`
* See documentation in `docs/`
* For editing [this file](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions?tool=vscode):

