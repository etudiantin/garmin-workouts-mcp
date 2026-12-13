# Strength Support (Native Garmin JSON)

This document describes the strength-training implementation added in this fork.

## What Was Added

Two new MCP tools are available:

- `build_strength_workout(workout_data, input_format)`
- `upload_strength_workout(workout_data)`

Existing tools remain unchanged (`upload_workout`, `list_workouts`, `get_workout`, etc.).

## Why A New Upload Tool

`upload_workout` uses a simplified schema built for cardio workflows.  
For strength sessions, that conversion drops important metadata (`category`, `exerciseName`, `weightValue`, reps conditions).

`upload_strength_workout` bypasses that conversion and posts Garmin-native JSON directly to:

`POST /workout-service/workout`

## Validation Rules

The strength flow applies strict validation before upload:

1. Root payload:
- `workoutName` is required
- `sportType.sportTypeKey` must be `strength_training`
- `workoutSegments` must be non-empty

2. Step structure:
- step `type` must be `ExecutableStepDTO` or `RepeatGroupDTO`
- `RepeatGroupDTO.numberOfIterations` must be a positive integer
- `RepeatGroupDTO.workoutSteps` must be non-empty

3. Exercise pair validation (strict + compatibility aliases):
- If both `category` and `exerciseName` are null: accepted (rest/transition steps)
- If only one is set: rejected
- If both are set: pair must exist in exercise CSV, or match a compatibility alias
  derived from configured remaps (`GARMIN_STRENGTH_CATEGORY_MAPPING`,
  `GARMIN_STRENGTH_EXERCISE_MAPPING`, mapping file).

## CSV Source For Exercise Validation

The exercise CSV is a whitelist of 1675 exercises across 47 root categories (strength, plus 7 cardio-machine categories used as warm-up steps), validated against the live Garmin write API. Only root categories are included — sub-categories (e.g. `CURL_DUMBBELL`) that the write API rejects are excluded. See [`garmin_api_reference.md`](garmin_api_reference.md) for the full explanation of the read-vs-write API category problem.

CSV lookup order:

1. `GARMIN_STRENGTH_EXERCISES_CSV` env variable (custom path override)
2. Bundled package file: `garmin_workouts_mcp/data/garmin_exercises_keys_en_fr.csv`

CSV columns:

- `key` — composite key (e.g. `CURL_DUMBBELL_BICEPS_CURL`)
- `category` — root category accepted by the write API (e.g. `CURL`)
- `exerciseName` — exercise name within the category (e.g. `DUMBBELL_BICEPS_CURL`)
- `name_en` — English display name
- `name_fr` — French display name

The `(category, exerciseName)` pair used for validation is built as:

- `category = row["category"]`
- `exerciseName = row["key"].removeprefix(f"{category}_")` (or from the `exerciseName` column directly)

## Numbering Normalization

Before upload, numbering is normalized on a deep copy:

- `segmentOrder`: sequential by segment (1..N)
- `stepOrder`: depth-first across all steps in segment order
- `childStepId`: local index inside each repeat group children (1..n)
- `stepId`: preserved if present, otherwise injected as `null`

## Tool: `search_exercises`

Finds the exact `category` / `exerciseName` keys to use in a strength workout.

- `query`: English or French name, or a key (`"développé couché haltères"`, `"belt squat"`, `"BARBELL_BACK_SQUAT"`). Accents, case and plurals are ignored; small typos are tolerated. When some exercises contain every word, only those are returned.
- `category`: Garmin category key (`SQUAT`, `BENCH_PRESS`, ...).
- `muscle`: primary or secondary muscle; Garmin keys (`CHEST`, `QUADS`, `GLUTES`, `LATS`, ...) or French names (`pectoraux`, `quadriceps`, `fessiers`, `dorsaux`, ...).
- `equipment`: Garmin keys (`DUMBBELL`, `BARBELL`, `CABLE_MACHINE`, ...) or French names (`haltères`, `barre`, `poulie`, `élastique`, ...); `poids du corps` / `bodyweight` means no equipment.
- `limit`: 1 to 100, default 20.

Each result gives `category`, `exerciseName`, `name_en`, `name_fr`, `primaryMuscles`, `secondaryMuscles`, `equipment`. The last three are `null` when Garmin's catalog has no data for the exercise (older spellings kept in the CSV).

Results only contain exercises from the whitelist CSV. Muscles and equipment come from `garmin_workouts_mcp/data/garmin_exercise_metadata.json`, a snapshot of Garmin's web catalog; refresh it with `python -m garmin_workouts_mcp.exercise_catalog snapshot`.

When validation meets an unknown pair, the error lists the 3 closest known pairs (same exercise name in another category first, then close spellings) and points to `search_exercises`.

## Tool: `build_strength_workout`

`input_format` must be:

- `simple`
- `native`

### Simple Input Format

Root:

- `name` (required)
- `description` (optional)
- `steps` (required, non-empty)

Steps:

- `exercise`
  - `category`, `exerciseName` required
  - exactly one of `reps` or `durationSeconds`
  - `weightKg` optional: load in kg (0 or more); absent or `null` means no load (Garmin's `-1.0`)
  - `minReps` optional (bool): the rep count is a minimum ("Reps+" in Garmin Connect); requires `reps`
  - `percent1RM` optional (whole number, 1–255): load as a percentage of the exercise's 1RM; the watch computes the weight from the 1RM saved in Garmin Connect for that exercise. Cannot be combined with `weightKg`
  - `stepType`: `warmup` or `interval` (default `interval`)
- `rest`
  - `durationSeconds` optional
  - if omitted, creates `lap.button` rest
- `repeat`
  - `iterations` required (>0)
  - `steps` required
  - `skipLastRest` optional (default `true`)

Return shape:

```json
{
  "workout": { "workoutName": "...", "...": "native Garmin payload" }
}
```

## Tool: `upload_strength_workout`

Input: Garmin native strength JSON.  
Optional flags:
- `replace_existing` (bool, default `false`)
- `name_match_mode` (`exact` or `contains`, default `exact`)

Output:

```json
{ "workoutId": "123456789" }
```

Behavior:

1. Validate structure
2. Normalize numbering
3. Validate `(category, exerciseName)` pairs against CSV
4. Upload to Garmin Connect
5. If Garmin responds with `400 Invalid category`, retry once with conservative category remapping
6. Return `workoutId` (and `categoryRemaps` when retry remapping was applied)
7. If `replace_existing=true`, update the first matching strength workout in place (`PUT`, same `workoutId`, schedules kept, `updatedInPlace: true`); if that update fails, create first and then delete. Other matches are deleted and returned in `replacedWorkoutIds`
8. If deletion cleanup has errors, return `replacementCleanupErrors` without losing the saved workout
9. Right after saving (before deleting replaced workouts), read the workout back. Exercise names that Garmin stored differently, usually as `""`, are returned in `droppedExercises` (`stepOrder`, `category`, `sentExerciseName`, `storedExerciseName`). Steps whose % of 1RM load was not kept are returned in `droppedPercent1RM` (`stepOrder`, `exerciseName`, `sentPercent1RM`, `storedPercent1RM`). If the read fails, the upload still succeeds and `readBackError` explains why

### Adding new Garmin exercises to the whitelist

Garmin adds exercises to its catalog over time. To pick them up:

```bash
python -m garmin_workouts_mcp.exercise_catalog probe           # report only
python -m garmin_workouts_mcp.exercise_catalog probe --apply   # add the kept ones to the CSV
```

The command reads Garmin's web catalog through the garth session, selects exercises the CSV lacks (yoga and pilates are skipped unless `--all-categories`), creates temporary workouts named `MCP exercise probe (temporary, safe to delete)` to test them, reads them back and deletes them. Only exercises whose name survives are added, with their English and French labels from Garmin. Exercises reported as `blanked` must not be added: Garmin would store them without a name.

Default remaps are versioned in `garmin_workouts_mcp/config/strength_mapping.json` (single source of truth).

Category remaps (selected examples):
- `ROW_FACE` → `ROW`, `FLYE_DUMBBELL` → `FLYE`, `CURL_DUMBBELL` → `CURL`, `SHRUG_SCAPULAR` → `SHRUG`, `PLANK_PLANK` → `PLANK`, `DEADLIFT_ROMANIAN` → `DEADLIFT`, `SQUAT_WEIGHTED` → `SQUAT`, `LUNGE_WEIGHTED` → `LUNGE`

Exercise remaps (selected examples):
- `ROW/PULL` → `FACE_PULL`, `ROW/PULL_WITH_EXTERNAL_ROTATION` → `FACE_PULL_WITH_EXTERNAL_ROTATION`
- `SHRUG/RETRACTION` → `SCAPULAR_RETRACTION`
- `CURL/REVERSE_WRIST_CURL` → `DUMBBELL_REVERSE_WRIST_CURL`
- `FLYE/FLYE` → `DUMBBELL_FLYE`
- `SQUAT/SQUAT` → `WEIGHTED_SQUAT`, `LUNGE/LUNGE` → `WEIGHTED_LUNGE`

See [`garmin_api_reference.md`](garmin_api_reference.md) for the full explanation of why exercise remaps are needed after category remaps.

You can override/extend remaps with:

- `GARMIN_STRENGTH_CATEGORY_MAPPING=SOURCE:TARGET,SOURCE2:TARGET2`
- `GARMIN_STRENGTH_EXERCISE_MAPPING=CATEGORY/EXERCISE:TARGET_EXERCISE,...`
- `GARMIN_STRENGTH_MAPPING_FILE=/abs/path/strength_mapping.json`

## Supported Rest Patterns

The strength model supports all common rest patterns used in this fork:

- Lap-button rest (`endCondition.conditionTypeKey = "lap.button"`)
- Timed rest (`"time"`)
- Cardio-guided rest via target type (`targetType.workoutTargetTypeKey = "heart.rate.zone"`)

## Example: Native Strength Skeleton

```json
{
  "workoutName": "S1 Push",
  "sportType": { "sportTypeId": 5, "sportTypeKey": "strength_training" },
  "workoutSegments": [
    {
      "segmentOrder": 1,
      "sportType": { "sportTypeId": 5, "sportTypeKey": "strength_training" },
      "workoutSteps": []
    }
  ]
}
```

## Tests

- `tests/test_strength_workout.py`: validation rules, CSV pair checks, numbering normalization, step builders
- `tests/test_strength_upload_service.py`: in-place replacement, remap retry, read-back checks
- `tests/test_main.py`: the MCP tools, Garmin calls mocked
- `tests/test_integration.py`: tool registration in the MCP server
