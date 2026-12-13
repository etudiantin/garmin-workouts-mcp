import json

import pytest

from garmin_workouts_mcp.exercise_catalog import build_metadata_snapshot
from garmin_workouts_mcp.exercise_search import load_exercise_index, search_exercises

CSV = (
    "key,category,exerciseName,name_en,name_fr\r\n"
    "BENCH_PRESS_BARBELL_BENCH_PRESS,BENCH_PRESS,BARBELL_BENCH_PRESS,Barbell Bench Press,Développé couché avec barre\r\n"
    "BENCH_PRESS_DUMBBELL_BENCH_PRESS,BENCH_PRESS,DUMBBELL_BENCH_PRESS,Dumbbell Bench Press,Développé couché avec haltères\r\n"
    "BENCH_PRESS_BENCH_PRESS,BENCH_PRESS,BENCH_PRESS,Bench Press,Développé couché\r\n"
    "SQUAT_BELT_SQUAT,SQUAT,BELT_SQUAT,Belt Squat,Squat avec ceinture\r\n"
    "SQUAT_BARBELL_BACK_SQUAT,SQUAT,BARBELL_BACK_SQUAT,Barbell Back Squat,Squat arrière avec barre\r\n"
    "PUSH_UP_PUSH_UP,PUSH_UP,PUSH_UP,Push-Up,Pompe\r\n"
    "CURL_LEGACY_CURL,CURL,LEGACY_CURL,Legacy Curl,Curl ancien\r\n"
)

CATALOG = [
    {
        "exerciseCategoryKey": "BENCH_PRESS",
        "exercisesInCategory": [
            {"exerciseKey": "BARBELL_BENCH_PRESS", "primaryMuscles": ["CHEST"], "secondaryMuscles": ["TRICEPS", "SHOULDERS"], "equipmentKeys": ["BARBELL", "BENCH"]},
            {"exerciseKey": "DUMBBELL_BENCH_PRESS", "primaryMuscles": ["CHEST"], "secondaryMuscles": ["TRICEPS"], "equipmentKeys": ["DUMBBELL", "BENCH"]},
        ],
    },
    {
        "exerciseCategoryKey": "SQUAT ",
        "exercisesInCategory": [
            {"exerciseKey": "BELT_SQUAT", "primaryMuscles": ["QUADS"], "secondaryMuscles": ["GLUTES", ""], "equipmentKeys": ["MACHINE"]},
            {"exerciseKey": "BARBELL_BACK_SQUAT", "primaryMuscles": ["QUADS"], "secondaryMuscles": ["GLUTES"], "equipmentKeys": ["BARBELL"]},
        ],
    },
    {
        "exerciseCategoryKey": "PUSH_UP",
        "exercisesInCategory": [
            {"exerciseKey": "PUSH_UP", "primaryMuscles": ["CHEST"], "secondaryMuscles": ["TRICEPS"], "equipmentKeys": []},
        ],
    },
]


@pytest.fixture
def index(tmp_path):
    csv_path = tmp_path / "ex.csv"
    csv_path.write_bytes(CSV.encode("utf-8"))
    metadata_path = tmp_path / "meta.json"
    metadata_path.write_text(json.dumps(build_metadata_snapshot(CATALOG)), encoding="utf-8")
    return load_exercise_index(str(csv_path), str(metadata_path))


def _keys(results):
    return [f"{r['category']}/{r['exerciseName']}" for r in results]


def test_build_metadata_snapshot_strips_keys_and_drops_empty_muscles():
    snapshot = build_metadata_snapshot(CATALOG)
    assert snapshot["exercises"]["SQUAT/BELT_SQUAT"] == {
        "primaryMuscles": ["QUADS"],
        "secondaryMuscles": ["GLUTES"],
        "equipment": ["MACHINE"],
    }


def test_search_by_french_name_ignores_accents_and_case(index):
    results = search_exercises(index, query="developpe couche halteres")
    assert _keys(results)[0] == "BENCH_PRESS/DUMBBELL_BENCH_PRESS"


def test_search_by_english_name(index):
    assert _keys(search_exercises(index, query="belt squat")) == ["SQUAT/BELT_SQUAT"]


def test_search_by_key(index):
    assert _keys(search_exercises(index, query="BARBELL_BACK_SQUAT")) == ["SQUAT/BARBELL_BACK_SQUAT"]


def test_search_exact_name_ranks_first(index):
    assert _keys(search_exercises(index, query="développé couché"))[0] == "BENCH_PRESS/BENCH_PRESS"


def test_search_tolerates_typos(index):
    assert "SQUAT/BELT_SQUAT" in _keys(search_exercises(index, query="blet sqaut"))


def test_search_returns_labels_and_metadata(index):
    result = search_exercises(index, query="belt squat")[0]
    assert result == {
        "category": "SQUAT",
        "exerciseName": "BELT_SQUAT",
        "name_en": "Belt Squat",
        "name_fr": "Squat avec ceinture",
        "primaryMuscles": ["QUADS"],
        "secondaryMuscles": ["GLUTES"],
        "equipment": ["MACHINE"],
    }


def test_search_marks_metadata_unknown_with_none(index):
    result = search_exercises(index, query="legacy curl")[0]
    assert result["primaryMuscles"] is None
    assert result["equipment"] is None


def test_filter_by_category(index):
    assert _keys(search_exercises(index, category="squat")) == ["SQUAT/BARBELL_BACK_SQUAT", "SQUAT/BELT_SQUAT"]


def test_filter_by_muscle_accepts_french_alias_and_secondary_muscles(index):
    assert _keys(search_exercises(index, muscle="fessiers")) == ["SQUAT/BARBELL_BACK_SQUAT", "SQUAT/BELT_SQUAT"]


def test_filter_by_equipment_accepts_french_alias(index):
    assert _keys(search_exercises(index, equipment="haltères")) == ["BENCH_PRESS/DUMBBELL_BENCH_PRESS"]


def test_filter_bodyweight_means_no_equipment(index):
    assert _keys(search_exercises(index, equipment="poids du corps")) == ["PUSH_UP/PUSH_UP"]


def test_filters_combine_with_query(index):
    assert _keys(search_exercises(index, query="squat", equipment="barbell")) == ["SQUAT/BARBELL_BACK_SQUAT"]


def test_unknown_muscle_lists_valid_values(index):
    with pytest.raises(ValueError, match=r"Unknown muscle 'wings'.*CHEST"):
        search_exercises(index, muscle="wings")


def test_unknown_equipment_lists_valid_values(index):
    with pytest.raises(ValueError, match=r"Unknown equipment 'spoon'.*DUMBBELL"):
        search_exercises(index, equipment="spoon")


def test_limit(index):
    assert len(search_exercises(index, category="BENCH_PRESS", limit=2)) == 2


def test_search_requires_a_criterion(index):
    with pytest.raises(ValueError, match="query, category, muscle or equipment"):
        search_exercises(index)


def _small_index(tmp_path, rows):
    csv_path = tmp_path / "small.csv"
    csv_path.write_text("key,category,exerciseName,name_en,name_fr\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return load_exercise_index(str(csv_path), str(tmp_path / "no_metadata.json"))


def test_plural_query_ranks_singular_base_exercise_first(tmp_path):
    index = _small_index(
        tmp_path,
        [
            "PUSH_UP_T_PUSH_UP,PUSH_UP,T_PUSH_UP,T Push-Up,Pompes en T",
            "PUSH_UP_PUSH_UP,PUSH_UP,PUSH_UP,Push-Up,Pompe",
            "PUSH_UP_RING_PUSH_UP,PUSH_UP,RING_PUSH_UP,Ring Push-Up,Pompes aux anneaux",
        ],
    )
    assert _keys(search_exercises(index, query="pompes"))[0] == "PUSH_UP/PUSH_UP"


def test_singular_query_matches_plural_names_exactly(tmp_path):
    index = _small_index(
        tmp_path,
        [
            "PULL_UP_L_PULL_UP,PULL_UP,L_PULL_UP,L Pull-Up,Tractions en L",
            "PULL_UP_PULL_UP,PULL_UP,PULL_UP,Pull-Up,Traction",
            "ROW_TRACTOR_ROW,ROW,TRACTOR_ROW,Tractor Row,Rowing tracteur",
        ],
    )
    # "traction" must match "Tractions" as a word, not fuzzily "tracteur".
    assert _keys(search_exercises(index, query="traction")) == ["PULL_UP/PULL_UP", "PULL_UP/L_PULL_UP"]
