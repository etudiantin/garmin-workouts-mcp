# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Setup
make init                  # Create .venv and install dependencies

# Testing
make test                  # All tests with coverage
python -m pytest tests/test_strength_workout.py -v --tb=short   # Single test file
python -m pytest tests/ -k "test_name" -v                       # Single test by name

# Linting
make lint                  # ruff check .

# Build & release
make build                 # python -m build (produces dist/)
make release               # build + twine upload
```

Python 3.10+ required. Runtime deps: `fastmcp`, `garth`. Dev deps in `requirements.txt`.

## Architecture

This is a **FastMCP server** that bridges an MCP client (e.g. Claude Desktop) to the Garmin Connect API via the `garth` library.

### Entry point

`garmin_workouts_mcp/main.py` — instantiates `FastMCP`, registers all `@mcp.tool` decorated functions, and calls `main()` via the `garmin-workouts-mcp` console script.

`garmin_workouts_mcp/endpoints.py` — every Garmin API path used by the server.

`garmin_workouts_mcp/garmin_client.py` — the only module that imports `garth` (deprecated upstream): every Garmin call goes through `garmin_client.connectapi` / `garmin_client.request`, and `garmin_client.format_error` formats errors for tool messages. A missing or revoked session (no token, HTTP 401) is reloaded once from `$GARTH_HOME` (default `~/.garth`, else `GARMIN_EMAIL` / `GARMIN_PASSWORD`) and the call retried; HTTP errors become `GarminApiError` with `status_code` and `body`. Tests patch `garmin_workouts_mcp.garmin_client.garth.<function>`. The `garmin_status` tool reports whether the session works.

### Two workout pipelines

**Cardio** (`garmin_workout.py`): Converts a simplified JSON schema (sport type + steps with targets/end-conditions) into the native Garmin workout payload via `make_payload()`. Called by `upload_workout` tool.

**Strength** (split across three files):
- `strength_workout.py` — core logic: validates exercises against the CSV whitelist, normalizes `segmentOrder`/`stepOrder`/`childStepId` numbering, converts a simple schema to native Garmin JSON via `build_strength_workout_from_simple()`, and loads remap configs.
- `strength_upload_service.py` — service layer: calls the Garmin API, detects `400 Invalid category` errors, and retries automatically with category/exercise remaps from `strength_mapping.json`.
- Tools in `main.py`: `build_strength_workout` (validate + preview) and `upload_strength_workout` (upload with optional idempotent replace).

### Exercise validation

`garmin_workouts_mcp/data/garmin_exercises_keys_en_fr.csv` — whitelist of 1,675 exercises (API-validated, strength plus cardio machines for warm-ups) as `(category, exerciseName)` pairs. Strength workouts are validated against this before upload. Garmin's write API silently stores an unknown `exerciseName` as `""` (HTTP 200), so this whitelist is the guard, and `upload_strength_workout` also reads the saved workout back and reports `droppedExercises`.

`garmin_workouts_mcp/exercise_search.py` — backs the `search_exercises` tool: searches the CSV by English/French name, category, muscle and equipment. Muscles and equipment come from `data/garmin_exercise_metadata.json`, a snapshot of Garmin's web catalog (refresh with `python -m garmin_workouts_mcp.exercise_catalog snapshot`).

`garmin_workouts_mcp/exercise_catalog.py` — maintenance CLI: `python -m garmin_workouts_mcp.exercise_catalog probe [--apply]` finds exercises in Garmin's web catalog that the CSV lacks, tests them with a temporary workout (create, read back, delete) and adds the kept ones to the CSV.

`garmin_workouts_mcp/config/strength_mapping.json` — versioned remaps used when the write API rejects a fine-grained category that the read API returns. Override via `GARMIN_STRENGTH_MAPPING_FILE` (path to a custom JSON file) or inline with `GARMIN_STRENGTH_CATEGORY_MAPPING` / `GARMIN_STRENGTH_EXERCISE_MAPPING` (comma-separated `SOURCE:TARGET` pairs).

### Coach training log

`garmin_workouts_mcp/training_log.py` — SQLite log (`COACH_DB_PATH`, default `~/.garmin-workouts-mcp/coach.db`; `/data/coach.db` on the NAS) behind the `coach_*` tools: versioned strategy sections, journal, Garmin sessions and their sets (imported from `/activity-service/activity/{id}/exerciseSets`, weights converted from grams to kg), and workouts sent by `upload_strength_workout`. `tests/conftest.py` points `COACH_DB_PATH` at a temp file for every test.

### Payload log

`garmin_workouts_mcp/payload_logger.py` — writes every raw `upload_strength_workout` payload to `GARMIN_STRENGTH_PAYLOAD_LOG_DIR` (default `logs/strength_payloads`, relative to the working directory) before validation. Append-only, never raises.

### Remap retry flow

1. Build payload → validate → upload.
2. If `400 Invalid category` → apply `strength_mapping.json` remaps → retry once.
3. Remap-derived exercises are accepted by the validator (alias support).

### Key environment variables

| Variable | Purpose |
|---|---|
| `GARTH_HOME` | Override garth token cache directory |
| `COACH_DB_PATH` | Training log SQLite file for the `coach_*` tools |
| `GARMIN_STRENGTH_EXERCISES_CSV` | Path to a custom exercise whitelist CSV |
| `GARMIN_STRENGTH_MAPPING_FILE` | Path to a custom remap JSON file |
| `GARMIN_STRENGTH_CATEGORY_MAPPING` | Inline category remaps: `SOURCE:TARGET,...` |
| `GARMIN_STRENGTH_EXERCISE_MAPPING` | Inline exercise remaps: `SOURCE:TARGET,...` |
| `GARMIN_STRENGTH_PAYLOAD_LOG_DIR` | Directory for the raw strength payload log |

### MCP server config for local dev

`.mcp.json` at repo root wires up the dev server (`python -m garmin_workouts_mcp.main` from the repo root, so the `python` on `PATH` needs the dependencies). The installed console script is `garmin-workouts-mcp`.

### Deployment

`deploy/synology/` — Docker image (`start.py` serves FastMCP over HTTP behind a Bearer token), `docker-compose.yml`, and `update.sh`, which ships `git archive HEAD` to the NAS over SSH. `.dockerignore` keeps instance secrets out of the image. See `deploy/synology/DEPLOY.md`.
