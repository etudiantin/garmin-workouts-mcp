"""Keep the exercise whitelist CSV in step with Garmin Connect.

The Garmin Connect web editor lists its exercises in
connect.garmin.com/web-data/exercises/exerciseToEquipments.json. That catalog is not a safe
whitelist on its own: the write API answers 200 to an exercise name it does not know and
stores it as an empty string. So new exercises are only added to the CSV once a temporary
workout using them has been created, read back with the name intact, and deleted.

Usage (needs a garth session in $GARTH_HOME or ~/.garth):

    python -m garmin_workouts_mcp.exercise_catalog probe            # report only
    python -m garmin_workouts_mcp.exercise_catalog probe --apply    # also add kept exercises to the CSV
    python -m garmin_workouts_mcp.exercise_catalog snapshot         # refresh muscles/equipment for search_exercises
    python -m garmin_workouts_mcp.exercise_catalog compare exerciseToEquipments.json
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable, Iterable

from . import garmin_client
from .strength_workout import (
    _load_exercise_pairs,
    _resolve_exercise_csv_path,
    build_strength_step,
    build_strength_workout_native,
    normalize_strength_workout,
)

Pair = tuple[str, str]

PROBE_WORKOUT_NAME = "MCP exercise probe (temporary, safe to delete)"
CATALOG_PATH = "/web-data/exercises/exerciseToEquipments.json"
LABELS_EN_PATH = "/web-translations/exercise_types/exercise_types.properties"
LABELS_FR_PATH = "/web-translations/exercise_types/exercise_types_fr.properties"
DEFAULT_METADATA_PATH = Path(__file__).resolve().parent / "data" / "garmin_exercise_metadata.json"
CREATE_WORKOUT_ENDPOINT = "/workout-service/workout"
WORKOUT_ENDPOINT = "/workout-service/workout/{workout_id}"

# Yoga (POSE), Pilates (MOVE) and cardio-machine categories are not strength exercises.
DEFAULT_EXCLUDED_CATEGORIES = frozenset(
    {
        "POSE",
        "MOVE",
        "RUN",
        "RUN_INDOOR",
        "INDOOR_BIKE",
        "BIKE_OUTDOOR",
        "ELLIPTICAL",
        "FLOOR_CLIMB",
        "STAIR_STEPPER",
    }
)


def _web_pairs(catalog: list[dict[str, Any]]) -> set[Pair]:
    return {
        # Keys are stripped: the catalog has at least one with a trailing space.
        (category["exerciseCategoryKey"].strip(), exercise["exerciseKey"].strip())
        for category in catalog
        for exercise in category.get("exercisesInCategory", [])
    }


def build_metadata_snapshot(catalog: list[dict[str, Any]]) -> dict[str, Any]:
    """Muscles and equipment per exercise, keyed "CATEGORY/EXERCISE", from the web catalog."""
    exercises: dict[str, dict[str, list[str]]] = {}
    for category in catalog:
        category_key = category["exerciseCategoryKey"].strip()
        for exercise in category.get("exercisesInCategory", []):
            exercises[f"{category_key}/{exercise['exerciseKey'].strip()}"] = {
                "primaryMuscles": [m for m in exercise.get("primaryMuscles") or [] if m],
                "secondaryMuscles": [m for m in exercise.get("secondaryMuscles") or [] if m],
                "equipment": [e for e in exercise.get("equipmentKeys") or [] if e],
            }
    return {"source": f"connect.garmin.com{CATALOG_PATH}", "exercises": dict(sorted(exercises.items()))}


def compare_with_web_catalog(
    csv_pairs: Iterable[Pair],
    catalog: list[dict[str, Any]],
) -> dict[str, list]:
    web_pairs = _web_pairs(catalog)
    csv_pairs = set(csv_pairs)
    # CATEGORY/CATEGORY rows are the CSV's generic exercise per category; the web catalog
    # may not list them, so they are never reported as unknown.
    csv_specific = {(category, name) for category, name in csv_pairs if category != name}
    csv_categories = {category for category, _ in csv_pairs}

    return {
        "missing_from_csv": sorted(web_pairs - csv_pairs),
        "not_in_web_catalog": sorted(csv_specific - web_pairs),
        "categories_missing_from_csv": sorted({category for category, _ in web_pairs} - csv_categories),
    }


def select_probe_candidates(
    catalog: list[dict[str, Any]],
    csv_pairs: Iterable[Pair],
    excluded_categories: Iterable[str] = DEFAULT_EXCLUDED_CATEGORIES,
) -> list[Pair]:
    """Catalog exercises that are not in the CSV, outside the excluded categories."""
    excluded = set(excluded_categories)
    return sorted(pair for pair in _web_pairs(catalog) - set(csv_pairs) if pair[0] not in excluded)


def parse_properties(text: str) -> dict[str, str]:
    labels: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "!")) or "=" not in line:
            continue
        key, value = line.split("=", 1)
        labels[key.strip()] = value.strip()
    return labels


def _probe_payload(pairs: list[Pair]) -> dict[str, Any]:
    steps = [build_strength_step(category=category, exercise_name=name, reps=1) for category, name in pairs]
    return normalize_strength_workout(build_strength_workout_native(PROBE_WORKOUT_NAME, None, steps))


def _probe_batch(pairs: list[Pair], connectapi_fn: Callable[..., Any]) -> dict[Pair, str]:
    """Create one temporary workout with these exercises, read it back, delete it.

    Raises if Garmin refuses to create the workout.
    """
    created = connectapi_fn(CREATE_WORKOUT_ENDPOINT, method="POST", json=_probe_payload(pairs))
    endpoint = WORKOUT_ENDPOINT.format(workout_id=created["workoutId"])
    try:
        stored = connectapi_fn(endpoint)
    finally:
        connectapi_fn(endpoint, method="DELETE")

    stored_steps = stored["workoutSegments"][0]["workoutSteps"]
    return {
        pair: "kept" if step.get("exerciseName") == pair[1] else "blanked"
        for pair, step in zip(pairs, stored_steps)
    }


def probe_exercises(
    pairs: Iterable[Pair],
    connectapi_fn: Callable[..., Any],
    batch_size: int = 40,
) -> dict[Pair, str]:
    """Ask the write API which exercises it keeps: "kept", "blanked" or "rejected: <error>"."""
    pairs = list(pairs)
    results: dict[Pair, str] = {}
    for start in range(0, len(pairs), batch_size):
        batch = pairs[start:start + batch_size]
        try:
            results.update(_probe_batch(batch, connectapi_fn))
        except Exception:
            for pair in batch:
                try:
                    results.update(_probe_batch([pair], connectapi_fn))
                except Exception as error:
                    results[pair] = f"rejected: {error}"
    return results


def _humanize(name: str) -> str:
    return name.replace("_", " ").title()


def add_exercises_to_csv(
    csv_path: str | os.PathLike,
    pairs: Iterable[Pair],
    labels_en: dict[str, str],
    labels_fr: dict[str, str],
) -> int:
    """Add exercises to the whitelist CSV, kept sorted by key, with CRLF line endings.

    Returns the number of rows added (pairs already present are skipped).
    """
    path = Path(csv_path)
    with open(path, encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        rows = [row for row in reader if row]

    existing_keys = {row[0] for row in rows}
    added = 0
    for category, name in pairs:
        key = f"{category}_{name}"
        if key in existing_keys:
            continue
        name_en = labels_en.get(key) or _humanize(name)
        rows.append([key, category, name, name_en, labels_fr.get(key) or name_en])
        existing_keys.add(key)
        added += 1

    rows.sort(key=lambda row: row[0])
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\r\n")
        writer.writerow(header)
        writer.writerows(rows)
    return added


def _garth_get(path: str) -> Any:
    """GET a file from connect.garmin.com with the garth session."""
    return garmin_client.request("GET", "connect", path)


def _run_probe(args: argparse.Namespace) -> int:
    csv_path = _resolve_exercise_csv_path(args.csv)
    catalog = _garth_get(CATALOG_PATH).json()
    excluded = set() if args.all_categories else DEFAULT_EXCLUDED_CATEGORIES
    candidates = select_probe_candidates(catalog, _load_exercise_pairs(str(csv_path)), excluded)
    print(f"{len(candidates)} catalog exercise(s) missing from {csv_path}")
    if not candidates:
        return 0

    results = probe_exercises(candidates, connectapi_fn=garmin_client.connectapi, batch_size=args.batch_size)
    for pair, status in sorted(results.items()):
        print(f"{status:<10.70} {pair[0]}/{pair[1]}")
    kept = [pair for pair, status in results.items() if status == "kept"]
    print(f"kept: {len(kept)}, blanked or rejected: {len(results) - len(kept)}")

    if args.apply and kept:
        labels_en = parse_properties(_garth_get(LABELS_EN_PATH).text)
        labels_fr = parse_properties(_garth_get(LABELS_FR_PATH).text)
        added = add_exercises_to_csv(csv_path, kept, labels_en, labels_fr)
        print(f"added {added} exercise(s) to {csv_path}")
    elif kept:
        print("run again with --apply to add the kept exercises to the CSV")
    return 0


def _dump_snapshot(snapshot: dict[str, Any]) -> str:
    """JSON with one exercise per line, so git diffs stay readable."""
    lines = [
        f"  {json.dumps(key)}: {json.dumps(value, ensure_ascii=False, separators=(',', ':'))}"
        for key, value in snapshot["exercises"].items()
    ]
    return (
        "{\n"
        f' "source": {json.dumps(snapshot["source"])},\n'
        ' "exercises": {\n'
        + ",\n".join(lines)
        + "\n }\n}\n"
    )


def _run_snapshot(args: argparse.Namespace) -> int:
    if args.from_file:
        with open(args.from_file, encoding="utf-8") as handle:
            catalog = json.load(handle)
    else:
        catalog = _garth_get(CATALOG_PATH).json()
    snapshot = build_metadata_snapshot(catalog)
    with open(args.output, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(_dump_snapshot(snapshot))
    print(f"wrote {len(snapshot['exercises'])} exercises to {args.output}")
    return 0


def _run_compare(args: argparse.Namespace) -> int:
    with open(args.catalog_file, encoding="utf-8") as handle:
        catalog = json.load(handle)
    csv_pairs = _load_exercise_pairs(str(_resolve_exercise_csv_path(args.csv)))
    for section, items in compare_with_web_catalog(csv_pairs, catalog).items():
        print(f"{section}: {len(items)}")
        for item in items:
            print("  " + ("/".join(item) if isinstance(item, tuple) else item))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m garmin_workouts_mcp.exercise_catalog",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--csv", help="whitelist CSV to use (default: the packaged one)")
    commands = parser.add_subparsers(dest="command", required=True)

    probe = commands.add_parser("probe", help="test missing catalog exercises against the write API")
    probe.add_argument("--apply", action="store_true", help="add the kept exercises to the CSV")
    probe.add_argument("--all-categories", action="store_true", help="also probe yoga, pilates and cardio machines")
    probe.add_argument("--batch-size", type=int, default=40)
    probe.set_defaults(run=_run_probe)

    snapshot = commands.add_parser("snapshot", help="refresh the muscles/equipment metadata used by search_exercises")
    snapshot.add_argument("--from-file", help="use a saved exerciseToEquipments.json instead of downloading it")
    snapshot.add_argument("--output", default=str(DEFAULT_METADATA_PATH))
    snapshot.set_defaults(run=_run_snapshot)

    compare = commands.add_parser("compare", help="compare the CSV with a saved exerciseToEquipments.json")
    compare.add_argument("catalog_file")
    compare.set_defaults(run=_run_compare)

    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
