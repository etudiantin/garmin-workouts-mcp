# Changelog

Changes made in this fork of [st3v/garmin-workouts-mcp](https://github.com/st3v/garmin-workouts-mcp).
The git history has the detail of each change.

## Unreleased

### Fixed
- `weightKg: null` means "no load" and can go with `percent1RM`; negative, boolean or text weights are rejected
  with a clear message.
- `true` is no longer accepted as 1 for `reps` or repeat iterations.
- `upload_workout`: a missing `name`, `steps` list or target type is reported as an input error instead of an
  upload failure; a pace of 0 is rejected instead of dividing by zero.

### Changed
- Every Garmin API path lives in `endpoints.py`, and `garmin_client.format_error` is the single error formatter.
- Full payloads are logged at DEBUG level instead of INFO.
- Deployment image on Python 3.13 (like CI), API token compared in constant time, `.dockerignore` keeps secrets,
  garth tokens, the training log and payload logs out of the image.
- `make build` uses `python -m build`; `make init` installs the package in editable mode on Windows and Linux.
- Stricter ruff rules (line length 120, bugbear, pyupgrade, RUF).

### Removed
- Obsolete documents: the superseded Synology guide, the March change log and the percent1RM planning notes.

## December 2026
- `search_exercises`: find Garmin exercise keys by English or French name, category, muscle or equipment.
- Strength workouts replaced by name are updated in place (same ID, calendar schedules kept).
- Read-back after each strength upload reports exercise names (`droppedExercises`) and % of 1RM loads
  (`droppedPercent1RM`) that Garmin silently dropped.
- `percent1RM` load on exercise steps (whole number, 1–255).
- `list_scheduled_workouts` and `unschedule_workout`; `garmin_status` to check the Garmin session.
- All Garmin calls go through `garmin_client`, which reloads a missing or revoked session once.
- Cardio machines (elliptical, indoor bike, run, ...) added to the whitelist for warm-ups: 1675 exercises, 47 categories.
- Coach training log (`coach_*` tools): strategy, journal and every set imported from Garmin, in SQLite.
- CI tests the lowest and latest supported `fastmcp` and `garth`.
- NAS deployment by tar over SSH.

## July 2026
- Raw `upload_strength_workout` payloads are logged to disk before validation.

## April 2026
- Exercise CSV packaged inside the module.
- HTTP deployment with Bearer token authentication for a Synology NAS (`deploy/synology`).

## February – March 2026
- Native Garmin strength workouts: `build_strength_workout` and `upload_strength_workout`, strict validation
  against an API-validated exercise whitelist, automatic category/exercise remap on `400 Invalid category`.
