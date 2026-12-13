import pytest

from garmin_workouts_mcp.strength_workout import (
    build_repeat_group,
    build_rest_step,
    build_strength_step,
    build_strength_workout_from_simple,
    build_strength_workout_native,
    get_strength_category_mapping,
    get_strength_exercise_mapping,
    normalize_strength_workout,
    prepare_strength_workout_payload,
    remap_strength_exercises,
    remap_strength_categories,
    validate_strength_exercise_pairs,
    validate_strength_root_structure,
)


def _write_exercise_csv(tmp_path):
    csv_path = tmp_path / "exercise_keys.csv"
    csv_path.write_text(
        "\n".join(
            [
                "key,category,language_en,name_en,language_fr,name_fr",
                "BENCH_PRESS_DUMBBELL_BENCH_PRESS,BENCH_PRESS,en,Dumbbell Bench Press,fr,Test",
                "ROW_FACE_PULL,ROW,en,Face Pull,fr,Test",
                "BANDED_EXERCISES_INTERNAL_ROTATION,BANDED_EXERCISES,en,Internal Rotation,fr,Test",
            ]
        ),
        encoding="utf-8",
    )
    return str(csv_path)


def _make_native_strength_workout():
    return {
        "workoutName": "Push Day",
        "description": "Strength session",
        "sportType": {"sportTypeId": 5, "sportTypeKey": "strength_training"},
        "workoutSegments": [
            {
                "segmentOrder": 99,
                "sportType": {"sportTypeId": 5, "sportTypeKey": "strength_training"},
                "workoutSteps": [
                    {
                        "type": "ExecutableStepDTO",
                        "stepType": {"stepTypeId": 3, "stepTypeKey": "interval"},
                        "endCondition": {"conditionTypeId": 10, "conditionTypeKey": "reps"},
                        "endConditionValue": 10.0,
                        "targetType": {"workoutTargetTypeId": 1, "workoutTargetTypeKey": "no.target"},
                        "category": "BENCH_PRESS",
                        "exerciseName": "DUMBBELL_BENCH_PRESS",
                        "weightValue": 14.0,
                        "weightUnit": {"unitId": 8, "unitKey": "kilogram", "factor": 1000.0},
                    },
                    {
                        "type": "RepeatGroupDTO",
                        "numberOfIterations": 2,
                        "stepType": {"stepTypeId": 6, "stepTypeKey": "repeat"},
                        "workoutSteps": [
                            {
                                "type": "ExecutableStepDTO",
                                "stepType": {"stepTypeId": 3, "stepTypeKey": "interval"},
                                "endCondition": {"conditionTypeId": 10, "conditionTypeKey": "reps"},
                                "endConditionValue": 12.0,
                                "targetType": {
                                    "workoutTargetTypeId": 1,
                                    "workoutTargetTypeKey": "no.target",
                                },
                                "category": "ROW",
                                "exerciseName": "FACE_PULL",
                                "weightValue": 12.0,
                                "weightUnit": {"unitId": 8, "unitKey": "kilogram", "factor": 1000.0},
                            },
                            {
                                "type": "ExecutableStepDTO",
                                "stepType": {"stepTypeId": 5, "stepTypeKey": "rest"},
                                "endCondition": {"conditionTypeId": 2, "conditionTypeKey": "time"},
                                "endConditionValue": 60.0,
                                "targetType": {
                                    "workoutTargetTypeId": 1,
                                    "workoutTargetTypeKey": "no.target",
                                },
                                "category": None,
                                "exerciseName": None,
                                "weightValue": -1.0,
                                "weightUnit": {"unitId": 8, "unitKey": "kilogram", "factor": 1000.0},
                            },
                        ],
                    },
                ],
            },
            {
                "segmentOrder": 12,
                "sportType": {"sportTypeId": 5, "sportTypeKey": "strength_training"},
                "workoutSteps": [
                    {
                        "type": "ExecutableStepDTO",
                        "stepType": {"stepTypeId": 5, "stepTypeKey": "rest"},
                        "endCondition": {"conditionTypeId": 1, "conditionTypeKey": "lap.button"},
                        "endConditionValue": 0.0,
                        "targetType": {"workoutTargetTypeId": 1, "workoutTargetTypeKey": "no.target"},
                        "category": None,
                        "exerciseName": None,
                        "weightValue": -1.0,
                        "weightUnit": {"unitId": 8, "unitKey": "kilogram", "factor": 1000.0},
                    }
                ],
            },
        ],
    }


def test_validate_strength_root_structure_valid():
    validate_strength_root_structure(_make_native_strength_workout())


def test_validate_strength_root_structure_invalid_sport_type():
    workout = _make_native_strength_workout()
    workout["sportType"]["sportTypeKey"] = "running"
    with pytest.raises(ValueError, match=r"sportType.sportTypeKey must be 'strength_training'."):
        validate_strength_root_structure(workout)


def test_validate_strength_root_structure_missing_segments():
    workout = _make_native_strength_workout()
    workout["workoutSegments"] = []
    with pytest.raises(ValueError, match=r"workoutSegments must be a non-empty list."):
        validate_strength_root_structure(workout)


def test_validate_strength_exercise_pairs_valid(tmp_path):
    workout = _make_native_strength_workout()
    csv_path = _write_exercise_csv(tmp_path)
    validate_strength_exercise_pairs(workout, csv_path=csv_path)


def test_validate_strength_exercise_pairs_invalid_pair(tmp_path):
    workout = _make_native_strength_workout()
    workout["workoutSegments"][0]["workoutSteps"][0]["exerciseName"] = "NOT_IN_CSV"
    csv_path = _write_exercise_csv(tmp_path)
    with pytest.raises(ValueError, match="Unknown Garmin exercise pair"):
        validate_strength_exercise_pairs(workout, csv_path=csv_path)


def test_validate_strength_exercise_pairs_suggests_close_pair_on_typo(tmp_path):
    workout = _make_native_strength_workout()
    step = workout["workoutSegments"][0]["workoutSteps"][0]
    step["category"], step["exerciseName"] = "BENCH_PRESS", "DUMBELL_BENCH_PRESS"
    csv_path = _write_exercise_csv(tmp_path)
    with pytest.raises(ValueError, match=r"Closest known pairs: BENCH_PRESS/DUMBBELL_BENCH_PRESS.*search_exercises"):
        validate_strength_exercise_pairs(workout, csv_path=csv_path)


def test_validate_strength_exercise_pairs_suggests_same_exercise_in_other_category(tmp_path):
    workout = _make_native_strength_workout()
    step = workout["workoutSegments"][0]["workoutSteps"][0]
    step["category"], step["exerciseName"] = "PULL_UP", "FACE_PULL"
    csv_path = _write_exercise_csv(tmp_path)
    with pytest.raises(ValueError, match=r"Closest known pairs: ROW/FACE_PULL"):
        validate_strength_exercise_pairs(workout, csv_path=csv_path)


def test_validate_strength_exercise_pairs_category_without_exercise(tmp_path):
    workout = _make_native_strength_workout()
    workout["workoutSegments"][0]["workoutSteps"][0]["exerciseName"] = None
    csv_path = _write_exercise_csv(tmp_path)
    with pytest.raises(ValueError, match="Both category and exerciseName must be set together"):
        validate_strength_exercise_pairs(workout, csv_path=csv_path)


def test_validate_strength_exercise_pairs_accepts_mapping_compatibility_aliases(tmp_path, monkeypatch):
    workout = {
        "workoutSegments": [
            {
                "workoutSteps": [
                    {
                        "type": "ExecutableStepDTO",
                        "category": "ALIAS_CAT",
                        "exerciseName": "ALIAS_EX",
                    },
                ]
            }
        ]
    }

    csv_path = tmp_path / "exercise_keys.csv"
    csv_path.write_text(
        "\n".join(
            [
                "key,category,language_en,name_en,language_fr,name_fr",
                "BASE_CAT_BASE_EX,BASE_CAT,en,Base Exercise,fr,Test",
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Unknown Garmin exercise pair"):
        validate_strength_exercise_pairs(workout, csv_path=str(csv_path))

    monkeypatch.setenv(
        "GARMIN_STRENGTH_CATEGORY_MAPPING",
        "BASE_CAT:ALIAS_CAT",
    )
    monkeypatch.setenv(
        "GARMIN_STRENGTH_EXERCISE_MAPPING",
        "BASE_CAT/BASE_EX:ALIAS_EX",
    )

    validate_strength_exercise_pairs(workout, csv_path=str(csv_path))


def test_validate_strength_exercise_pairs_self_keyed_category_row(tmp_path):
    workout = {
        "workoutName": "Plank Test",
        "sportType": {"sportTypeId": 5, "sportTypeKey": "strength_training"},
        "workoutSegments": [
            {
                "segmentOrder": 1,
                "sportType": {"sportTypeId": 5, "sportTypeKey": "strength_training"},
                "workoutSteps": [
                    {
                        "type": "ExecutableStepDTO",
                        "stepType": {"stepTypeId": 3, "stepTypeKey": "interval"},
                        "endCondition": {"conditionTypeId": 10, "conditionTypeKey": "reps"},
                        "endConditionValue": 30.0,
                        "targetType": {"workoutTargetTypeId": 1, "workoutTargetTypeKey": "no.target"},
                        "category": "PLANK_PLANK",
                        "exerciseName": "PLANK",
                        "weightValue": -1.0,
                        "weightUnit": {"unitId": 8, "unitKey": "kilogram", "factor": 1000.0},
                    }
                ],
            }
        ],
    }

    csv_path = tmp_path / "exercise_keys.csv"
    csv_path.write_text(
        "\n".join(
            [
                "key,category,language_en,name_en,language_fr,name_fr",
                "PLANK_PLANK,PLANK_PLANK,en,Plank,fr,Planche",
            ]
        ),
        encoding="utf-8",
    )

    validate_strength_exercise_pairs(workout, csv_path=str(csv_path))


def test_normalize_strength_workout_assigns_orders_and_child_ids():
    workout = _make_native_strength_workout()
    normalized = normalize_strength_workout(workout)

    assert normalized["workoutSegments"][0]["segmentOrder"] == 1
    assert normalized["workoutSegments"][1]["segmentOrder"] == 2

    first_segment_steps = normalized["workoutSegments"][0]["workoutSteps"]
    second_segment_steps = normalized["workoutSegments"][1]["workoutSteps"]

    assert first_segment_steps[0]["stepOrder"] == 1
    assert first_segment_steps[1]["stepOrder"] == 2

    repeat_children = first_segment_steps[1]["workoutSteps"]
    assert repeat_children[0]["stepOrder"] == 3
    assert repeat_children[1]["stepOrder"] == 4
    assert repeat_children[0]["childStepId"] == 1
    assert repeat_children[1]["childStepId"] == 2

    assert second_segment_steps[0]["stepOrder"] == 5
    assert first_segment_steps[0]["stepId"] is None


def test_remap_strength_categories_applies_known_mappings():
    workout = _make_native_strength_workout()
    workout["workoutSegments"][0]["workoutSteps"][0]["category"] = "ROW_FACE"
    workout["workoutSegments"][0]["workoutSteps"][0]["exerciseName"] = "PULL"

    remapped, applied = remap_strength_categories(workout)

    assert workout["workoutSegments"][0]["workoutSteps"][0]["category"] == "ROW_FACE"
    assert remapped["workoutSegments"][0]["workoutSteps"][0]["category"] == "ROW"
    assert applied == {"ROW_FACE": "ROW"}


def test_get_strength_category_mapping_with_env_override(monkeypatch):
    monkeypatch.setenv(
        "GARMIN_STRENGTH_CATEGORY_MAPPING",
        "ROW_FACE:ROW,FLYE_DUMBBELL:FLYE_ALT",
    )

    mapping = get_strength_category_mapping()

    assert mapping["ROW_FACE"] == "ROW"
    assert mapping["FLYE_DUMBBELL"] == "FLYE_ALT"


def test_get_strength_category_mapping_uses_default_file():
    mapping = get_strength_category_mapping()

    assert mapping["ROW_FACE"] == "ROW"


def test_get_strength_category_mapping_with_file_override(tmp_path, monkeypatch):
    mapping_path = tmp_path / "strength_mapping.json"
    mapping_path.write_text(
        (
            "{"
            '"categoryMapping":{"ROW_FACE":"ROW_ALT"},'
            '"exerciseMapping":{"ROW_FACE/PULL":"FACE_PULL_ALT"}'
            "}"
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("GARMIN_STRENGTH_MAPPING_FILE", str(mapping_path))

    mapping = get_strength_category_mapping()

    assert mapping["ROW_FACE"] == "ROW_ALT"


def test_get_strength_exercise_mapping_with_env_override(monkeypatch):
    monkeypatch.setenv(
        "GARMIN_STRENGTH_EXERCISE_MAPPING",
        "ROW_FACE/PULL:FACE_PULL_ALT",
    )

    mapping = get_strength_exercise_mapping()

    assert mapping[("ROW_FACE", "PULL")] == "FACE_PULL_ALT"


def test_get_strength_exercise_mapping_uses_default_file():
    mapping = get_strength_exercise_mapping()

    assert mapping[("ROW_FACE", "PULL")] == "FACE_PULL"


def test_get_strength_exercise_mapping_invalid_env_entry(monkeypatch):
    monkeypatch.setenv("GARMIN_STRENGTH_EXERCISE_MAPPING", "BROKEN_ENTRY")

    with pytest.raises(ValueError, match="GARMIN_STRENGTH_EXERCISE_MAPPING"):
        get_strength_exercise_mapping()


def test_remap_strength_exercises_applies_known_mappings():
    workout = _make_native_strength_workout()
    workout["workoutSegments"][0]["workoutSteps"][0]["category"] = "ROW_FACE"
    workout["workoutSegments"][0]["workoutSteps"][0]["exerciseName"] = "PULL_WITH_EXTERNAL_ROTATION"

    remapped, applied = remap_strength_exercises(workout)

    assert workout["workoutSegments"][0]["workoutSteps"][0]["exerciseName"] == "PULL_WITH_EXTERNAL_ROTATION"
    assert remapped["workoutSegments"][0]["workoutSteps"][0]["exerciseName"] == "FACE_PULL_WITH_EXTERNAL_ROTATION"
    assert applied == {"ROW_FACE/PULL_WITH_EXTERNAL_ROTATION": "FACE_PULL_WITH_EXTERNAL_ROTATION"}


def test_remap_strength_exercises_maps_ez_bar_biceps_to_standing_variant():
    workout = _make_native_strength_workout()
    workout["workoutSegments"][0]["workoutSteps"][0]["category"] = "CURL_STANDING"
    workout["workoutSegments"][0]["workoutSteps"][0]["exerciseName"] = "EZ_BAR_BICEPS_CURL"

    remapped, applied = remap_strength_exercises(workout)

    assert workout["workoutSegments"][0]["workoutSteps"][0]["exerciseName"] == "EZ_BAR_BICEPS_CURL"
    assert remapped["workoutSegments"][0]["workoutSteps"][0]["exerciseName"] == "STANDING_EZ_BAR_BICEPS_CURL"
    assert applied == {"CURL_STANDING/EZ_BAR_BICEPS_CURL": "STANDING_EZ_BAR_BICEPS_CURL"}


def test_build_strength_step_with_reps():
    step = build_strength_step(
        category="BENCH_PRESS",
        exercise_name="DUMBBELL_BENCH_PRESS",
        reps=10,
        weight_kg=14.0,
    )
    assert step["type"] == "ExecutableStepDTO"
    assert step["endCondition"]["conditionTypeKey"] == "reps"
    assert step["endCondition"]["conditionTypeId"] == 10
    assert step["endConditionValue"] == 10.0
    assert step["weightValue"] == 14.0
    assert "isMinReps" not in step


def test_build_strength_step_with_min_reps_sets_is_min_reps():
    step = build_strength_step(
        category="PUSH_UP",
        exercise_name="PUSH_UP",
        reps=12,
        min_reps=True,
    )
    assert step["endCondition"]["conditionTypeKey"] == "reps"
    assert step["endConditionValue"] == 12.0
    assert step["isMinReps"] is True


def test_build_strength_step_min_reps_requires_reps():
    with pytest.raises(ValueError, match="minReps requires reps"):
        build_strength_step(
            category="PLANK",
            exercise_name="PLANK",
            duration_seconds=30.0,
            min_reps=True,
        )


def test_build_strength_workout_from_simple_passes_min_reps():
    workout = build_strength_workout_from_simple(
        {
            "name": "Reps plus",
            "steps": [
                {"type": "exercise", "category": "PUSH_UP", "exerciseName": "PUSH_UP", "reps": 15, "minReps": True},
            ],
        }
    )
    step = workout["workoutSegments"][0]["workoutSteps"][0]
    assert step["isMinReps"] is True


def test_build_strength_step_with_duration():
    step = build_strength_step(
        category="BANDED_EXERCISES",
        exercise_name="INTERNAL_ROTATION",
        duration_seconds=40.0,
        weight_kg=-1.0,
    )
    assert step["endCondition"]["conditionTypeKey"] == "time"
    assert step["endCondition"]["conditionTypeId"] == 2
    assert step["endConditionValue"] == 40.0


def test_build_rest_step_lap_button():
    step = build_rest_step()
    assert step["stepType"]["stepTypeKey"] == "rest"
    assert step["endCondition"]["conditionTypeKey"] == "lap.button"
    assert step["endCondition"]["conditionTypeId"] == 1
    assert step["endConditionValue"] == 0.0


def test_build_repeat_group():
    exercise = build_strength_step(
        category="BENCH_PRESS",
        exercise_name="DUMBBELL_BENCH_PRESS",
        reps=8,
    )
    rest = build_rest_step(duration_seconds=90)
    repeat = build_repeat_group(iterations=3, steps=[exercise, rest], skip_last_rest=True)
    assert repeat["type"] == "RepeatGroupDTO"
    assert repeat["numberOfIterations"] == 3
    assert repeat["endCondition"]["conditionTypeKey"] == "iterations"
    assert repeat["skipLastRestStep"] is True


def test_build_strength_workout_from_simple(tmp_path):
    workout_data = {
        "name": "Simple Strength",
        "description": "Simple schema",
        "steps": [
            {
                "type": "repeat",
                "iterations": 2,
                "steps": [
                    {
                        "type": "exercise",
                        "category": "BENCH_PRESS",
                        "exerciseName": "DUMBBELL_BENCH_PRESS",
                        "reps": 10,
                        "weightKg": 14.0,
                    },
                    {
                        "type": "rest",
                        "durationSeconds": 120,
                    },
                ],
            }
        ],
    }

    native = build_strength_workout_from_simple(workout_data)
    csv_path = _write_exercise_csv(tmp_path)
    prepared = prepare_strength_workout_payload(native, csv_path=csv_path)

    assert prepared["workoutName"] == "Simple Strength"
    assert prepared["sportType"]["sportTypeKey"] == "strength_training"
    repeat_group = prepared["workoutSegments"][0]["workoutSteps"][0]
    assert repeat_group["type"] == "RepeatGroupDTO"
    assert repeat_group["numberOfIterations"] == 2


def test_build_strength_workout_native_requires_steps():
    with pytest.raises(ValueError, match=r"Workout steps must be a non-empty list."):
        build_strength_workout_native(name="Empty", description=None, steps=[])


@pytest.mark.parametrize(
    "category,exercise_name",
    [
        ("SQUAT", "BELT_SQUAT"),
        ("SQUAT", "SAFETY_BAR_SQUAT"),
        ("BENCH_PRESS", "DECLINE_BARBELL_BENCH_PRESS"),
        ("DEADLIFT", "BARBELL_DEFICIT_DEADLIFT"),
        ("SHOULDER_PRESS", "STANDING_LANDMINE_PRESS"),
        ("OLYMPIC_LIFT", "BARBELL_POWER_CLEAN_BLOCK"),
    ],
)
def test_packaged_csv_accepts_exercises_verified_live_in_december_2026(category, exercise_name, monkeypatch):
    # Kept by the write API in a live create / read-back probe on 2026-12-13.
    monkeypatch.delenv("GARMIN_STRENGTH_EXERCISES_CSV", raising=False)
    workout = build_strength_workout_from_simple(
        {"name": "t", "steps": [{"type": "exercise", "category": category, "exerciseName": exercise_name, "reps": 5}]}
    )
    validate_strength_exercise_pairs(workout)


@pytest.mark.parametrize(
    "category,exercise_name",
    [("SLEDGE_HAMMER", "SLAM"), ("CURL", "DRAG_CURLS_WHEELCHAIR")],
)
def test_packaged_csv_rejects_web_spellings_that_garmin_blanks(category, exercise_name, monkeypatch):
    # Listed by the web catalog but stored with an empty exerciseName by the write API.
    monkeypatch.delenv("GARMIN_STRENGTH_EXERCISES_CSV", raising=False)
    workout = build_strength_workout_from_simple(
        {"name": "t", "steps": [{"type": "exercise", "category": category, "exerciseName": exercise_name, "reps": 5}]}
    )
    with pytest.raises(ValueError, match="Unknown Garmin exercise pair"):
        validate_strength_exercise_pairs(workout)


def test_build_strength_step_with_percent_1rm_sets_benchmark_fields():
    step = build_strength_step("BENCH_PRESS", "DUMBBELL_BENCH_PRESS", reps=10, percent_1rm=75)
    assert step["weightValue"] is None
    assert step["benchmarkPercentage"] == 75
    assert step["benchmarkKey"] == "DUMBBELL_BENCH_PRESS"


def test_build_strength_step_without_percent_has_no_benchmark_keys():
    step = build_strength_step("BENCH_PRESS", "DUMBBELL_BENCH_PRESS", reps=10, weight_kg=20)
    assert "benchmarkPercentage" not in step
    assert "benchmarkKey" not in step


@pytest.mark.parametrize("bad", [0, 256, -5, True, "75", 72.5])
def test_build_strength_step_rejects_invalid_percent_1rm(bad):
    with pytest.raises(ValueError, match="percent1RM"):
        build_strength_step("BENCH_PRESS", "DUMBBELL_BENCH_PRESS", reps=10, percent_1rm=bad)


def _simple_bench_step(**extra):
    step = {"type": "exercise", "category": "BENCH_PRESS", "exerciseName": "DUMBBELL_BENCH_PRESS", "reps": 10}
    step.update(extra)
    return {"name": "t", "steps": [step]}


def test_simple_step_rejects_percent_1rm_with_weight_kg():
    with pytest.raises(ValueError, match=r"percent1RM.*weightKg"):
        build_strength_workout_from_simple(_simple_bench_step(weightKg=20, percent1RM=75))


def test_simple_step_passes_percent_1rm():
    payload = build_strength_workout_from_simple(_simple_bench_step(percent1RM=75))
    step = payload["workoutSegments"][0]["workoutSteps"][0]
    assert step["benchmarkPercentage"] == 75
    assert step["weightValue"] is None


def _squat_workout(**step_extra):
    step = build_strength_step("SQUAT", "SQUAT", reps=5, **step_extra)
    return build_strength_workout_native(name="t", description=None, steps=[step])


def test_remap_strength_exercises_updates_benchmark_key():
    remapped, _ = remap_strength_exercises(
        _squat_workout(percent_1rm=80), mapping={("SQUAT", "SQUAT"): "WEIGHTED_SQUAT"}
    )
    step = remapped["workoutSegments"][0]["workoutSteps"][0]
    assert step["exerciseName"] == "WEIGHTED_SQUAT"
    assert step["benchmarkKey"] == "WEIGHTED_SQUAT"


def test_remap_strength_exercises_leaves_steps_without_benchmark_key():
    remapped, _ = remap_strength_exercises(_squat_workout(), mapping={("SQUAT", "SQUAT"): "WEIGHTED_SQUAT"})
    step = remapped["workoutSegments"][0]["workoutSteps"][0]
    assert step["exerciseName"] == "WEIGHTED_SQUAT"
    assert "benchmarkKey" not in step


@pytest.mark.parametrize("percent, expected", [(1, 1), (110, 110), (255, 255), (80.0, 80)])
def test_build_strength_step_accepts_whole_percent_up_to_255(percent, expected):
    step = build_strength_step("SQUAT", "SQUAT", reps=5, percent_1rm=percent)
    assert step["benchmarkPercentage"] == expected
    assert isinstance(step["benchmarkPercentage"], int)


@pytest.mark.parametrize(
    "category, exercise_name",
    [("ELLIPTICAL", "ELLIPTICAL"), ("INDOOR_BIKE", "STATIONARY_BIKE"), ("RUN_INDOOR", "TREADMILL"), ("RUN", "WALK")],
)
def test_bundled_whitelist_accepts_cardio_machine_warmups(category, exercise_name):
    workout = build_strength_workout_from_simple(
        {"name": "t", "steps": [{"type": "exercise", "category": category, "exerciseName": exercise_name,
                                 "durationSeconds": 240, "stepType": "warmup"}]}
    )
    prepared = prepare_strength_workout_payload(workout)
    assert prepared["workoutSegments"][0]["workoutSteps"][0]["exerciseName"] == exercise_name


def test_simple_step_null_weight_kg_means_no_weight():
    workout = build_strength_workout_from_simple(_simple_bench_step(weightKg=None))
    assert workout["workoutSegments"][0]["workoutSteps"][0]["weightValue"] == -1.0


def test_simple_step_null_weight_kg_can_go_with_percent_1rm():
    workout = build_strength_workout_from_simple(_simple_bench_step(weightKg=None, percent1RM=75))
    assert workout["workoutSegments"][0]["workoutSteps"][0]["benchmarkPercentage"] == 75


@pytest.mark.parametrize("bad", [-5, "heavy", True])
def test_build_strength_step_rejects_invalid_weight_kg(bad):
    with pytest.raises(ValueError, match="weightKg"):
        build_strength_step("BENCH_PRESS", "DUMBBELL_BENCH_PRESS", reps=10, weight_kg=bad)


def test_build_strength_step_accepts_zero_weight():
    step = build_strength_step("BENCH_PRESS", "DUMBBELL_BENCH_PRESS", reps=10, weight_kg=0)
    assert step["weightValue"] == 0.0


def test_build_strength_step_rejects_boolean_reps():
    with pytest.raises(ValueError, match="reps must be a positive integer"):
        build_strength_step("BENCH_PRESS", "DUMBBELL_BENCH_PRESS", reps=True)


def test_build_repeat_group_rejects_boolean_iterations():
    with pytest.raises(ValueError, match="iterations must be a positive integer"):
        build_repeat_group(iterations=True, steps=[build_rest_step(60)])


def test_validate_strength_root_structure_rejects_boolean_iterations():
    workout = build_strength_workout_native("W", None, [build_repeat_group(2, [build_rest_step(60)])])
    workout["workoutSegments"][0]["workoutSteps"][0]["numberOfIterations"] = True
    with pytest.raises(ValueError, match="numberOfIterations must be a positive integer"):
        validate_strength_root_structure(workout)
