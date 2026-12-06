# Repository guidance

## Run, test, and lint

- Install development dependencies: `python3 -m venv venv && venv/bin/pip install -r requirements.txt`
- Run locally: `venv/bin/uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000`
- Direct entry point: `python run.py` or `./start.sh`
- Docker: `docker-compose up -d` (the repository currently maps host port `8404` to container port `8000`)
- Full tests: `make test` or `python3 -m pytest tests/ -v --tb=short`
- Run one test module: `python3 -m pytest tests/test_api.py -v`
- Run one test: `python3 -m pytest tests/test_api.py::TestIncrement::test_increment_espresso -v`
- Filter tests by name: `python3 -m pytest tests/test_api.py -k increment -v`
- Optional style check: `make lint`; it uses `black --check backend/ static/` only when Black is available.

Before reporting test success, account for the repository's existing test/config state: tests and startup read `config.toml` from the project root, and the suite currently fails if `config.toml` contains invalid TOML.

## Architecture

This is a small FastAPI + SQLite monolith.

- `backend/main.py` creates the FastAPI app, loads `config.toml`, opens the SQLAlchemy SQLite session, and owns all REST routes.
- `backend/models.py` defines the SQLAlchemy `List` and `TallyEvent` tables. Counts are derived by summing tally event rows; they are not stored as counters.
- `static/index.html` is the complete browser UI: HTML, CSS, and vanilla JavaScript in one file. It calls same-origin `/api` routes and polls `/api/lists` every five seconds.
- `config.toml` supplies four coffee names, optional prices, and configured tally lists.
- `.coffee.db` is the application SQLite file. Tests are intended to use `.test.db`, and Make's test target removes that test database before running pytest.
- Docker builds a Python 3.12 image and serves the app with Uvicorn on port 8000.

The event model is significant: increment creates a `TallyEvent`; decrement deletes the oldest matching event (FIFO undo); reset deletes all events for a list.

## Repository conventions

- Keep runtime imports usable when the app is started from the repository root or via Uvicorn/Docker. `backend/main.py` and `run.py` deliberately adjust `sys.path`/the working directory; preserve absolute imports rather than introducing package-relative imports unless the import layout is also updated.
- Preserve coffee type names consistently across `config.toml`, `CoffeeType` in `backend/models.py`, API validation, and the frontend's `COFFEE_TYPES`/list rendering. Renaming a type also requires updating configured prices and event handling.
- TOML keys with spaces must be quoted; for example, `[prices]` entries named `Cafe Creme` and `Latte Macchiato` should use TOML quoted keys.
- API sessions must be closed in `finally` blocks, and mutating routes should return FastAPI/Starlette JSON responses consistent with the existing endpoints.
- The `List.name` column is unique. Rename operations must preserve the 409 conflict behavior for duplicate names.
- CSV export and reset are separate operations; the reset route deletes events and the UI confirms/export downloads before invoking it.
- The frontend is deliberately framework-free and server-renderless. Keep shared API and coffee-name constants in sync manually, use same-origin `fetch`, and retain HTML escaping for names rendered from API data.
