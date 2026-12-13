from garmin_workouts_mcp.exercise_catalog import compare_with_web_catalog


def _catalog():
    # Shape of /web-api/web-data/exercises/exerciseToEquipments.json on connect.garmin.com
    return [
        {
            "exerciseCategoryKey": "PUSH_UP",
            "exercisesInCategory": [
                {"exerciseKey": "PUSH_UP", "primaryMuscles": ["CHEST"], "secondaryMuscles": [], "equipmentKeys": []},
                {"exerciseKey": "DIAMOND_PUSH_UP", "primaryMuscles": ["TRICEPS"], "secondaryMuscles": [], "equipmentKeys": []},
            ],
        },
        {
            "exerciseCategoryKey": "INDOOR_BIKE",
            "exercisesInCategory": [
                {"exerciseKey": "AIR_BIKE", "primaryMuscles": [], "secondaryMuscles": [], "equipmentKeys": ["BIKE"]},
            ],
        },
    ]


def test_compare_reports_pairs_missing_from_csv_and_unknown_to_web():
    csv_pairs = {("PUSH_UP", "PUSH_UP"), ("PUSH_UP", "OLD_PUSH_UP")}

    report = compare_with_web_catalog(csv_pairs, _catalog())

    assert report["missing_from_csv"] == [("INDOOR_BIKE", "AIR_BIKE"), ("PUSH_UP", "DIAMOND_PUSH_UP")]
    assert report["not_in_web_catalog"] == [("PUSH_UP", "OLD_PUSH_UP")]
    assert report["categories_missing_from_csv"] == ["INDOOR_BIKE"]


def test_compare_ignores_generic_category_rows():
    # The CSV keeps one CATEGORY/CATEGORY row per category (generic exercise); the web catalog has none.
    csv_pairs = {("PUSH_UP", "PUSH_UP"), ("PUSH_UP", "DIAMOND_PUSH_UP"), ("INDOOR_BIKE", "AIR_BIKE"), ("CURL", "CURL")}

    report = compare_with_web_catalog(csv_pairs, _catalog())

    assert report["not_in_web_catalog"] == []


# --- maintenance: probe the write API and update the CSV -------------------

import copy  # noqa: E402

from garmin_workouts_mcp.exercise_catalog import (  # noqa: E402
    DEFAULT_EXCLUDED_CATEGORIES,
    PROBE_WORKOUT_NAME,
    add_exercises_to_csv,
    parse_properties,
    probe_exercises,
    select_probe_candidates,
)


class FakeWriteApi:
    """Stores workouts; blanks unknown exercise names; rejects some categories with a 400."""

    def __init__(self, unknown=(), rejected_categories=()):
        self.unknown = set(unknown)
        self.rejected = set(rejected_categories)
        self.workouts = {}
        self.created = 0

    def __call__(self, endpoint, method="GET", json=None, params=None):
        if method == "POST":
            for step in json["workoutSegments"][0]["workoutSteps"]:
                if step["category"] in self.rejected:
                    raise Exception("400 Invalid category")
            self.created += 1
            workout_id = str(self.created)
            stored = copy.deepcopy(json)
            for step in stored["workoutSegments"][0]["workoutSteps"]:
                if step["exerciseName"] in self.unknown:
                    step["exerciseName"] = ""
            self.workouts[workout_id] = stored
            return {"workoutId": workout_id}
        workout_id = endpoint.rsplit("/", 1)[1]
        if method == "GET":
            return self.workouts[workout_id]
        if method == "DELETE":
            del self.workouts[workout_id]
            return None
        raise AssertionError(method)


def test_probe_classifies_kept_and_blanked_and_cleans_up():
    api = FakeWriteApi(unknown={"SLAM"})
    pairs = [("SQUAT", "BELT_SQUAT"), ("SLEDGE_HAMMER", "SLAM")]

    results = probe_exercises(pairs, connectapi_fn=api)

    assert results == {("SQUAT", "BELT_SQUAT"): "kept", ("SLEDGE_HAMMER", "SLAM"): "blanked"}
    assert api.workouts == {}


def test_probe_falls_back_to_one_by_one_when_a_batch_is_rejected():
    api = FakeWriteApi(rejected_categories={"INDOOR_BIKE"})
    pairs = [("SQUAT", "BELT_SQUAT"), ("INDOOR_BIKE", "AIR_BIKE")]

    results = probe_exercises(pairs, connectapi_fn=api)

    assert results[("SQUAT", "BELT_SQUAT")] == "kept"
    assert results[("INDOOR_BIKE", "AIR_BIKE")].startswith("rejected:")
    assert api.workouts == {}


def test_probe_uses_batches_of_given_size():
    api = FakeWriteApi()
    pairs = [("SQUAT", f"EX_{i}") for i in range(5)]

    probe_exercises(pairs, connectapi_fn=api, batch_size=2)

    assert api.created == 3


def test_probe_workout_name_marks_it_as_temporary():
    assert "temporary" in PROBE_WORKOUT_NAME.lower()


def test_select_probe_candidates_skips_known_and_excluded_categories():
    catalog = _catalog() + [
        {"exerciseCategoryKey": "POSE", "exercisesInCategory": [{"exerciseKey": "TREE"}]},
    ]
    csv_pairs = {("PUSH_UP", "PUSH_UP")}

    assert select_probe_candidates(catalog, csv_pairs, excluded_categories={"POSE", "INDOOR_BIKE"}) == [
        ("PUSH_UP", "DIAMOND_PUSH_UP")
    ]


def test_parse_properties_reads_key_values_and_skips_comments():
    text = "# comment\nSQUAT_BELT_SQUAT=Belt Squat\nSQUAT_X = Squat X \n\n"
    assert parse_properties(text) == {"SQUAT_BELT_SQUAT": "Belt Squat", "SQUAT_X": "Squat X"}


def test_add_exercises_to_csv_inserts_sorted_rows_and_keeps_crlf(tmp_path):
    csv_path = tmp_path / "ex.csv"
    csv_path.write_bytes(
        "key,category,exerciseName,name_en,name_fr\r\n"
        "SQUAT_AIR_SQUAT,SQUAT,AIR_SQUAT,Air Squat,Squat sans charge\r\n"
        "SQUAT_ZERCHER_SQUAT,SQUAT,ZERCHER_SQUAT,Zercher Squat,Squat Zercher\r\n".encode("utf-8")
    )

    added = add_exercises_to_csv(
        csv_path,
        [("SQUAT", "BELT_SQUAT"), ("SQUAT", "AIR_SQUAT"), ("SQUAT", "NO_LABEL_SQUAT")],
        labels_en={"SQUAT_BELT_SQUAT": "Belt Squat"},
        labels_fr={"SQUAT_BELT_SQUAT": "Squat avec ceinture"},
    )

    assert added == 2
    assert csv_path.read_bytes().decode("utf-8") == (
        "key,category,exerciseName,name_en,name_fr\r\n"
        "SQUAT_AIR_SQUAT,SQUAT,AIR_SQUAT,Air Squat,Squat sans charge\r\n"
        "SQUAT_BELT_SQUAT,SQUAT,BELT_SQUAT,Belt Squat,Squat avec ceinture\r\n"
        "SQUAT_NO_LABEL_SQUAT,SQUAT,NO_LABEL_SQUAT,No Label Squat,No Label Squat\r\n"
        "SQUAT_ZERCHER_SQUAT,SQUAT,ZERCHER_SQUAT,Zercher Squat,Squat Zercher\r\n"
    )


def test_catalog_keys_are_stripped():
    # Garmin's catalog lists "CROSS_COUNTRY_SKI_MACHINE " with a trailing space.
    catalog = [{"exerciseCategoryKey": "CARDIO ", "exercisesInCategory": [{"exerciseKey": "CROSS_COUNTRY_SKI_MACHINE "}]}]

    assert select_probe_candidates(catalog, {("CARDIO", "CROSS_COUNTRY_SKI_MACHINE")}) == []


def test_default_probe_exclusions_keep_cardio_machines():
    assert {"POSE", "MOVE"} <= DEFAULT_EXCLUDED_CATEGORIES
    assert not {"ELLIPTICAL", "INDOOR_BIKE", "RUN", "RUN_INDOOR"} & DEFAULT_EXCLUDED_CATEGORIES
