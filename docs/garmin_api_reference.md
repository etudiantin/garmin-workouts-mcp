# Garmin Connect API Reference (Workout Service)

This document captures everything learned about the Garmin Connect API behavior through live testing, debugging, and production uploads. It serves as a reference for anyone building tools that interact with the Garmin Connect Workout Service.

## Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/workout-service/workouts?start=1&limit=9999&myWorkoutsOnly=true` | GET | List all workouts (same query as the web app; with 281 workouts, December 2026, the result was the same without the query) |
| `/workout-service/workout` | POST | Create a workout |
| `/workout-service/workout/{id}` | GET | Get workout details |
| `/workout-service/workout/{id}` | PUT | Update a workout in place (body includes `workoutId`); ID and calendar schedules are kept. Verified live, December 2026 |
| `/workout-service/workout/{id}` | DELETE | Delete a workout |
| `/workout-service/schedule/{id}` | POST | Schedule a workout on a date |
| `/workout-service/schedule/workoutScheduleByPeriod?startDate=&endDate=` | GET | List scheduled workouts in a period |
| `/workout-service/schedule/{scheduleId}` | DELETE | Remove a scheduled workout (workout kept) |
| `/activity-service/activity/{id}` | GET | Get activity details |
| `/activity-service/activity/{id}/weather` | GET | Get activity weather |
| `/activitylist-service/activities/search/activities` | GET | Search/list activities |
| `/calendar-service/year/{y}/month/{m}` | GET | Monthly calendar view |
| `/calendar-service/year/{y}/month/{m}/day/{d}/start/{s}` | GET | Weekly calendar view |

## Authentication

The API uses OAuth tokens managed by the `garth` library.

- Tokens are stored in `~/.garth` by default (configurable via `GARTH_HOME`).
- Tokens can be reused across sessions via `garth.resume()` / `garth.save()`.
- For debug/test isolation, use a dedicated `GARTH_HOME` directory (e.g. `~/.garth-debug-garmin`).
- After a debug session, explicitly clean up by removing `oauth1_token.json` / `oauth2_token.json` from the isolated directory.
- 2FA users should prefer token-based auth over email/password in production.
- Without a loaded session garth raises `AssertionError("OAuth1 token is required...")`; an expired OAuth2 token is refreshed by garth from the OAuth1 token; revoked tokens give HTTP 401. The MCP (`garmin_client.py`) reloads the session from `GARTH_HOME` once in the first and last case, then retries.

## Sport Type IDs

These are the IDs validated for **workout creation** (`POST /workout-service/workout`).
Only these six are accepted by `upload_workout` / `SPORT_TYPE_MAPPING`.

| sportTypeId | sportTypeKey | `upload_workout` key |
|---|---|---|
| 1 | `running` | `"running"` |
| 2 | `cycling` | `"cycling"` |
| 4 | `swimming` | `"swimming"` |
| 5 | `strength_training` | `"strength"` |
| 6 | `cardio_training` | `"cardio"` |
| 11 | `walking` | `"walking"` |

> **Note — activityType vs sportType**: `list_activities` accepts a much wider
> `activityType` filter (`hiking`, `yoga`, `surfing`, etc.) because it filters
> *completed activities*, not workouts. Those strings are **not** valid for
> workout creation and will raise `ValueError: Unsupported sport type`.
> Other sportTypeIds exist in Garmin's system but have not been validated
> against the write API — do not add them to `SPORT_TYPE_MAPPING` without live testing.

## Calendar API Quirk

The Garmin Calendar API uses **0-based months** (January = 0, December = 11), unlike the standard 1-based human convention. The MCP server handles this conversion internally.

---

## Read API vs. Write API: The Category Problem

This is the single most important lesson learned from live testing.

### The problem

Garmin exposes exercise catalogs via read endpoints that list exercise categories and names. However, **the write API (`POST /workout-service/workout`) does not accept all categories returned by the read API**.

The read API returns fine-grained categories like:
- `CURL_DUMBBELL`, `CURL_STANDING`, `CURL_ALTERNATING`
- `ROW_FACE`, `ROW_BENT`, `ROW_DUMBBELL`
- `FLYE_DUMBBELL`, `FLYE_INCLINE`
- `SHRUG_SCAPULAR`
- `DEADLIFT_ROMANIAN`
- `SQUAT_WEIGHTED`
- `LUNGE_WEIGHTED`
- `PLANK_PLANK`

The write API **rejects** all of these with `400 Invalid category`. It only accepts the **root categories**:
- `CURL`, `ROW`, `FLYE`, `SHRUG`, `DEADLIFT`, `SQUAT`, `LUNGE`, `PLANK`

### Root cause

The Garmin exercise catalog has a hierarchical structure:
```
ROOT_CATEGORY (write-side)
  └── SUB_CATEGORY (read-side only)
       └── EXERCISE_NAME
```

The write API only accepts the root level. Sub-categories exist in the read-side catalog and in the Garmin app UI, but they are **not valid for workout creation via the API**.

### The validated whitelist approach

To solve this definitively, we built a whitelist of exercises by testing each `(category, exerciseName)` pair against the live API: 1636 at first, 1661 after the December 2026 probe, 1675 across 47 root categories once the cardio machines were added (see "Unknown exercise names are silently dropped"). This whitelist lives in `garmin_workouts_mcp/data/garmin_exercises_keys_en_fr.csv`.

### The 47 accepted root categories

These are the categories of the whitelist, each confirmed with `POST /workout-service/workout`
(generated from the CSV; cardio machines such as `ELLIPTICAL` or `RUN` included):

| Category | Category | Category | Category |
|---|---|---|---|
| `BANDED_EXERCISES` | `BATTLE_ROPE` | `BENCH_PRESS` | `BIKE_OUTDOOR` |
| `CALF_RAISE` | `CARDIO` | `CARRY` | `CHOP` |
| `CORE` | `CRUNCH` | `CURL` | `DEADLIFT` |
| `ELLIPTICAL` | `FLOOR_CLIMB` | `FLYE` | `HIP_RAISE` |
| `HIP_STABILITY` | `HIP_SWING` | `HYPEREXTENSION` | `INDOOR_BIKE` |
| `LADDER` | `LATERAL_RAISE` | `LEG_CURL` | `LEG_RAISE` |
| `LUNGE` | `OLYMPIC_LIFT` | `PLANK` | `PLYO` |
| `PULL_UP` | `PUSH_UP` | `ROW` | `RUN` |
| `RUN_INDOOR` | `SANDBAG` | `SHOULDER_PRESS` | `SHOULDER_STABILITY` |
| `SHRUG` | `SIT_UP` | `SLED` | `SLEDGE_HAMMER` |
| `SQUAT` | `STAIR_STEPPER` | `SUSPENSION` | `TIRE` |
| `TOTAL_BODY` | `TRICEPS_EXTENSION` | `WARM_UP` |  |

### Categories excluded from the whitelist

These are intentionally excluded because they are not strength-training exercises:
- Yoga poses (`POSE` category)
- Pilates moves (`MOVE` category)
- Metadata-only entries

Cardio machines (`ELLIPTICAL`, `INDOOR_BIKE`, `RUN`, ...) are included since December 2026: they are used as warm-up steps.

---

## Workout Payload Structure

### Native Strength Workout JSON

```json
{
  "workoutName": "My Workout",
  "description": "Optional description",
  "sportType": {
    "sportTypeId": 5,
    "sportTypeKey": "strength_training"
  },
  "workoutSegments": [
    {
      "segmentOrder": 1,
      "sportType": {
        "sportTypeId": 5,
        "sportTypeKey": "strength_training"
      },
      "workoutSteps": [
        // ExecutableStepDTO or RepeatGroupDTO
      ]
    }
  ]
}
```

### ExecutableStepDTO (Exercise Step)

```json
{
  "type": "ExecutableStepDTO",
  "stepId": null,
  "stepOrder": 1,
  "stepType": { "stepTypeId": 3, "stepTypeKey": "interval" },
  "endCondition": { "conditionTypeId": 10, "conditionTypeKey": "reps" },
  "endConditionValue": 12.0,
  "targetType": { "workoutTargetTypeId": 1, "workoutTargetTypeKey": "no.target" },
  "category": "BENCH_PRESS",
  "exerciseName": "DUMBBELL_BENCH_PRESS",
  "weightValue": 30.0,
  "weightUnit": { "unitId": 8, "unitKey": "kilogram", "factor": 1000.0 }
}
```

### ExecutableStepDTO (Rest Step)

```json
{
  "type": "ExecutableStepDTO",
  "stepId": null,
  "stepType": { "stepTypeId": 5, "stepTypeKey": "rest" },
  "endCondition": { "conditionTypeId": 1, "conditionTypeKey": "lap.button" },
  "endConditionValue": 0.0,
  "category": null,
  "exerciseName": null,
  "weightValue": -1.0
}
```

Rest steps support:
- `lap.button` — user taps to end rest (endConditionValue = 0)
- `time` — timed rest in seconds
- Heart rate zone target for cardio-guided rest

### RepeatGroupDTO (Superset / Circuit)

```json
{
  "type": "RepeatGroupDTO",
  "stepId": null,
  "stepType": { "stepTypeId": 6, "stepTypeKey": "repeat" },
  "numberOfIterations": 3,
  "endCondition": { "conditionTypeId": 7, "conditionTypeKey": "iterations" },
  "endConditionValue": 3.0,
  "skipLastRestStep": true,
  "smartRepeat": false,
  "workoutSteps": [
    // child ExecutableStepDTO steps
  ]
}
```

### End Conditions

| conditionTypeId | conditionTypeKey | Usage |
|---|---|---|
| 1 | `lap.button` | Manual stop (rest steps) |
| 2 | `time` | Duration in seconds |
| 7 | `iterations` | Repeat group count |
| 10 | `reps` | Exercise repetitions |

### Step Types

| stepTypeId | stepTypeKey | Usage |
|---|---|---|
| 1 | `warmup` | Warm-up exercise |
| 3 | `interval` | Main exercise |
| 5 | `rest` | Rest between sets |
| 6 | `repeat` | Repeat group container |

---

## Numbering Rules

The API expects deterministic, depth-first numbering:

- `segmentOrder`: sequential per segment (1..N)
- `stepOrder`: depth-first across all steps in segment order (continuous counter)
- `childStepId`: local 1-based index within each repeat group's children
- `stepId`: can be `null` for new workouts; preserved on read-back

The MCP server normalizes these automatically before upload.

---

## Error Handling Patterns

### 400 Invalid category

The most common write-side error. Returned when:
- A sub-category (e.g. `CURL_DUMBBELL`) is used instead of its root (e.g. `CURL`)
- An exerciseName is not recognized for the given category

The MCP server handles this with a retry mechanism:
1. First attempt: send payload as-is
2. On `400 Invalid category`: apply exercise remaps, then category remaps, then exercise remaps again
3. Retry with remapped payload
4. If still failing, return error with mapping guidance

### Exercise Name Changes After Category Remap

When a category is remapped (e.g. `ROW_FACE` → `ROW`), the exercise name often needs remapping too because the exercise name is category-relative:

| Original | After Category Remap | After Exercise Remap |
|---|---|---|
| `ROW_FACE/PULL` | `ROW/PULL` | `ROW/FACE_PULL` |
| `ROW_FACE/PULL_WITH_EXTERNAL_ROTATION` | `ROW/PULL_WITH_EXTERNAL_ROTATION` | `ROW/FACE_PULL_WITH_EXTERNAL_ROTATION` |
| `SHRUG_SCAPULAR/RETRACTION` | `SHRUG/RETRACTION` | `SHRUG/SCAPULAR_RETRACTION` |
| `FLYE_DUMBBELL/FLYE` | `FLYE/FLYE` | `FLYE/DUMBBELL_FLYE` |
| `CURL_DUMBBELL/REVERSE_WRIST_CURL` | `CURL/REVERSE_WRIST_CURL` | `CURL/DUMBBELL_REVERSE_WRIST_CURL` |

### Unknown exercise names are silently dropped

Unlike an invalid category (`400 Invalid category`), an unknown `exerciseName` is accepted with HTTP 200. Garmin keeps the category and stores `exerciseName: ""`. Nothing in the response shows it; only reading the workout back does.

Live probe on 2026-12-13: 34 strength exercises from the web catalog that were missing from the CSV were sent in one temporary workout.

- 25 kept their name and were added to the CSV (`SQUAT/BELT_SQUAT`, `SQUAT/SAFETY_BAR_SQUAT`, `BENCH_PRESS/DECLINE_BARBELL_BENCH_PRESS`, `DEADLIFT/BARBELL_DEFICIT_DEADLIFT`, `SHOULDER_PRESS/STANDING_LANDMINE_PRESS`, the `RUCK_*` exercises, ...).
- 9 came back blank. They are spelling variants of exercises already in the CSV, where the CSV spelling is the one the write API knows: web `SLEDGE_HAMMER/SLAM` vs CSV `HAMMER_SLAM`, `CURL/DRAG_CURLS_WHEELCHAIR` vs `DRAG_CURL_WHEELCHAIR`, `SHRUG/SHURG_ARM_MID_WHEELCHAIR` vs `SHRUG_ARM_MID_WHEELCHAIR`, and other `*_WHEELCHAIR` variants.

Consequences in the MCP: the CSV stays the validation source, `upload_strength_workout` reads every saved workout back and reports `droppedExercises`, and new exercises enter the CSV only through the `exercise_catalog probe` command.

### Deleted Workout Ghost Reads

Garmin may keep deleted workouts accessible by direct ID lookup (`GET /workout-service/workout/{id}`) for a period after deletion, even if they no longer appear in the workout list. This is a caching/eventual-consistency behavior, not a bug.

---

## Weight Handling

- `weightValue` is in kilograms (float)
- `weightValue = -1.0` means "no weight specified" (bodyweight exercises)
- `weightUnit` is always `{ "unitId": 8, "unitKey": "kilogram", "factor": 1000.0 }`

---

## Idempotent Replacement Pattern

For iterative development and debugging, the MCP server supports idempotent workout replacement:

1. Before upload, search for existing workouts with the same name
2. Filter matches to `strength_training` sport type only
3. Update the first match in place with `PUT /workout-service/workout/{id}`: the workout keeps its ID and its calendar schedules. Response: `updatedInPlace: true`
4. If the PUT fails for another reason than `Invalid category`, fall back to create-then-delete: upload the new workout first, then delete the old one
5. Any other match is deleted after the successful save; their IDs are returned in `replacedWorkoutIds`

This pattern prevents data loss: if the upload fails, the old workout is still intact.

---

## Garmin Connect Web Editor: Endpoints and Features Not Yet Used

Observed in December 2026 on the web strength editor (`connect.garmin.com/app/workout/create/strength_training`, web app 5.31.3), from network traffic and the loaded JS bundles. The web app calls `https://connect.garmin.com/gc-api/<service>/...`; the paths are the same service paths garth uses on `connectapi.garmin.com`. Endpoints in the tables below have not been tested through garth.

### Other workout-service endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/workout-service/workout/{id}?includeAudioNotes=true` | GET | Workout details with audio notes |
| `/workout-service/workout/copy/{id}` | POST | Duplicate a workout (sent as `Content-Type: text/plain`) |
| `/workout-service/schedule/{scheduleId}` | GET / PUT | Read / move a scheduled workout |
| `/workout-service/schedule/sendtodevices` | PUT | Push scheduled workouts to the user's devices |
| `/workout-service/schedule/export/JSON?startDate=` | GET | Export the schedule |
| `/workout-service/workout/types`, `/workout/types/sport` | GET | Reference lists (sport, step, condition, target types) |
| `/workout-service/workouts/sport-types`, `/workouts/sport-types/count` | GET | Workout counts per sport |
| `/workout-service/benchmarks`, `/benchmarks/{id}` | GET / POST / PUT / DELETE | Per-exercise 1RM ("benchmarks"), the base of "% of 1RM" loads |
| `/workout-service/workout/audionote/upload`, `/workout/audionote?audiouuid=` | POST / DELETE | Audio notes (mp3) per workout or step |
| `/workout-service/fbt-adaptive/{id}` | GET | Adaptive training plans |
| `/calendar-service/calendarItem/{type}/{id}/date/{date}` | PUT | Move any calendar item to another date |

### Exercise catalog files

Static JSON served to the signed-in web app:

| File (`/web-api/web-data/exercises/...`) | Content |
|---|---|
| `Exercises.json` | 47 categories, 1536 exercises, primary and secondary muscles |
| `exerciseToEquipments.json` | 47 categories, 1813 exercises, muscles and equipment keys (33: `BARBELL`, `DUMBBELL`, `CABLE_MACHINE`, `SMITH_MACHINE`, `KETTLEBELL`, `EZ_BAR`, `TRX`, ...) |
| `ExercisePriorityList.json` | Popularity rank of exercises (`rank`, `categoryKey`, `exerciseKey`, English label) |

The web catalog also has 7 cardio-machine categories: `BIKE_OUTDOOR`, `ELLIPTICAL`, `FLOOR_CLIMB`, `INDOOR_BIKE`, `RUN`, `RUN_INDOOR`, `STAIR_STEPPER`. Probed live in December 2026, all 14 of their exercises are kept by the write API in a strength workout (a 4-minute `ELLIPTICAL/ELLIPTICAL` warm-up is common), so they are in the whitelist.

The catalog can be fetched with garth on the `connect` subdomain, without the `/web-api` prefix: `garth.client.request("GET", "connect", "/web-data/exercises/exerciseToEquipments.json", api=True)`. Labels come from `/web-translations/exercise_types/exercise_types.properties` and `exercise_types_fr.properties` (keys `CATEGORY_EXERCISE`, the same as the CSV `key` column). `python -m garmin_workouts_mcp.exercise_catalog compare <file>` lists the differences with the CSV; `probe` tests them (see `strength_support.md`).

**The web catalog is not a whitelist for writes.** See the next section.

### Step options in the editor

- **Reps+**: `isMinReps: true` on a reps step means "at least N reps". The MCP sets it from `minReps` in the simple format. Verified live, December 2026: accepted on create and update, returned by `GET /workout-service/workout/{id}`.
- **Weight types**: `not_set`, `manual` (`weightValue` + `weightUnit`), `benchmark_scaled` (`benchmarkKey` + `benchmarkPercentage`, a percentage of the stored 1RM), `load_category`.
- **% of 1RM**: a step built in the web editor at 75 % (workout `1RM`, December 2026) reads back as `"weightValue": null, "benchmarkPercentage": 75, "benchmarkKey": "DUMBBELL_BENCH_PRESS"`; `benchmarkKey` is the step's `exerciseName`. The MCP writes this from `percent1RM` in the simple format. Verified live, December 2026: the value is stored as a whole number from 0 to 255; 72.5 reads back as 72, 0.5 as 0, and 256 or more fails with HTTP 500 (`UncategorizedSQLException`). The MCP therefore accepts whole numbers from 1 to 255.
- **Velocity-based training targets / end conditions**: `velocity.min`, `custom.velocity`, `peak.velocity.min`, `custom.peak.velocity`, `vbt.velocity.zone`, `velocity.loss`, `peak.velocity.loss`, `power.loss`.
- **Repeat types**: `repeat-iterations` and `repeat-time`.

---

## Rate Limits and Session Management

- No explicit rate limits documented, but rapid successive calls may trigger throttling.
- Long-lived sessions via `garth.resume()` work reliably for batch operations.
- 12 consecutive workout uploads in a single session completed without issues.
- Token refresh is handled transparently by `garth`.
