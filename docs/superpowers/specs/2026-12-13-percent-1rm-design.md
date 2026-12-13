# Load as % of 1RM in strength workouts — design

**Intent.** Let a simplified strength step say "75 % of 1RM" instead of a weight in kg, so programmes written in percentages stay valid as the user's 1RM progresses. The watch computes the weight from the 1RM stored for that exercise.

**Observed Garmin format** (workout `1RM`, id 1791276354, built in the Garmin Connect web editor):

```json
"weightValue": null,
"benchmarkPercentage": 75,
"benchmarkKey": "DUMBBELL_BENCH_PRESS"
```

`benchmarkKey` equals the step's `exerciseName`.

**Goals**
- New simple-schema field `percent1RM` on exercise steps (whole number, 1–255; widened from 1–100 after the live check, see below).
- Mutually exclusive with `weightKg`.
- Native step: `weightValue: null`, `benchmarkPercentage`, `benchmarkKey = exerciseName`.
- Exercise remap on `400 Invalid category` retry also rewrites `benchmarkKey`.
- Upload read-back reports steps whose percentage was lost.

**Non-goals.** Reading or setting the user's 1RM values; % of another exercise's 1RM.

**Approaches.** One sensible way: mirror the format the web editor writes. A separate tool or a native-payload-only option would not help the simple schema, which is what the MCP client uses.

**Left to the builder.** Name of the read-back report key; whether Garmin accepts > 100 % (check with a real upload, adjust the bound if it does).
