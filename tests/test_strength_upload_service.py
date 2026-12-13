import copy

from garmin_workouts_mcp.strength_upload_service import (
    find_dropped_exercises,
    find_dropped_percentages,
    upload_strength_workout_payload,
)


def _step(order, category, exercise_name):
    return {
        "type": "ExecutableStepDTO",
        "stepOrder": order,
        "stepType": {"stepTypeId": 3, "stepTypeKey": "interval"},
        "category": category,
        "exerciseName": exercise_name,
    }


def _rest(order):
    return {
        "type": "ExecutableStepDTO",
        "stepOrder": order,
        "stepType": {"stepTypeId": 5, "stepTypeKey": "rest"},
        "category": None,
        "exerciseName": None,
    }


def _workout(*steps):
    return {
        "workoutName": "Read back",
        "sportType": {"sportTypeId": 5, "sportTypeKey": "strength_training"},
        "workoutSegments": [{"segmentOrder": 1, "workoutSteps": list(steps)}],
    }


def _repeat(order, *steps):
    return {"type": "RepeatGroupDTO", "stepOrder": order, "workoutSteps": list(steps)}


class FakeGarmin:
    """Minimal workout-service: stores workouts, blanks exercise names it does not know."""

    def __init__(self, unknown_exercises=(), fail_read=False, drop_percentages=False):
        self.unknown = set(unknown_exercises)
        self.drop_percentages = drop_percentages
        self.fail_read = fail_read
        self.workouts = {}
        self.calls = []

    def __call__(self, endpoint, method="GET", json=None, params=None):
        self.calls.append((method, endpoint))
        if method == "POST" and endpoint == "/workout-service/workout":
            workout_id = str(1000 + len(self.workouts))
            stored = copy.deepcopy(json)
            for segment in stored["workoutSegments"]:
                for step in _flatten(segment["workoutSteps"]):
                    if step.get("exerciseName") in self.unknown:
                        step["exerciseName"] = ""
                    if self.drop_percentages and "benchmarkPercentage" in step:
                        step["benchmarkPercentage"] = None
            self.workouts[workout_id] = stored
            return {"workoutId": workout_id}
        if method == "GET" and endpoint.startswith("/workout-service/workout/"):
            if self.fail_read:
                raise Exception("read failed")
            return self.workouts[endpoint.rsplit("/", 1)[1]]
        if method == "DELETE":
            self.workouts.pop(endpoint.rsplit("/", 1)[1], None)
            return None
        raise AssertionError(f"unexpected call {method} {endpoint}")


def _flatten(steps):
    for step in steps:
        if step.get("type") == "RepeatGroupDTO":
            yield from _flatten(step["workoutSteps"])
        else:
            yield step


def test_find_dropped_exercises_reports_blanked_names_in_order():
    sent = _workout(_step(1, "SQUAT", "BELT_SQUAT"), _rest(2), _repeat(3, _step(4, "SLEDGE_HAMMER", "SLAM")))
    stored = _workout(_step(1, "SQUAT", "BELT_SQUAT"), _rest(2), _repeat(3, _step(4, "SLEDGE_HAMMER", "")))

    assert find_dropped_exercises(sent, stored) == [
        {"stepOrder": 4, "category": "SLEDGE_HAMMER", "sentExerciseName": "SLAM", "storedExerciseName": ""}
    ]


def test_find_dropped_exercises_empty_when_all_kept():
    sent = _workout(_step(1, "SQUAT", "BELT_SQUAT"))
    assert find_dropped_exercises(sent, copy.deepcopy(sent)) == []


def test_upload_reports_dropped_exercises_after_read_back():
    api = FakeGarmin(unknown_exercises={"SLAM"})
    payload = _workout(_step(1, "SQUAT", "BELT_SQUAT"), _step(2, "SLEDGE_HAMMER", "SLAM"))

    result = upload_strength_workout_payload(payload, connectapi_fn=api)

    assert result["workoutId"] == "1000"
    assert result["droppedExercises"] == [
        {"stepOrder": 2, "category": "SLEDGE_HAMMER", "sentExerciseName": "SLAM", "storedExerciseName": ""}
    ]
    assert ("GET", "/workout-service/workout/1000") in api.calls


def test_upload_without_drop_adds_nothing():
    api = FakeGarmin()
    payload = _workout(_step(1, "SQUAT", "BELT_SQUAT"))

    result = upload_strength_workout_payload(payload, connectapi_fn=api)

    assert result == {"workoutId": "1000"}


def test_upload_keeps_workout_when_read_back_fails():
    api = FakeGarmin(fail_read=True)
    payload = _workout(_step(1, "SQUAT", "BELT_SQUAT"))

    result = upload_strength_workout_payload(payload, connectapi_fn=api)

    assert result["workoutId"] == "1000"
    assert "read failed" in result["readBackError"]
    assert "1000" in api.workouts


def _percent_step(order, exercise_name, percent):
    step = _step(order, "BENCH_PRESS", exercise_name)
    step.update({"weightValue": None, "benchmarkPercentage": percent, "benchmarkKey": exercise_name})
    return step


def test_find_dropped_percentages_ignores_int_float_difference():
    sent = _workout(_percent_step(1, "DUMBBELL_BENCH_PRESS", 75.0))
    stored = _workout(_percent_step(1, "DUMBBELL_BENCH_PRESS", 75))
    assert find_dropped_percentages(sent, stored) == []


def test_find_dropped_percentages_reports_lost_value():
    sent = _workout(_rest(1), _repeat(2, _percent_step(3, "DUMBBELL_BENCH_PRESS", 75)))
    stored = _workout(_rest(1), _repeat(2, _percent_step(3, "DUMBBELL_BENCH_PRESS", None)))
    assert find_dropped_percentages(sent, stored) == [
        {
            "stepOrder": 3,
            "exerciseName": "DUMBBELL_BENCH_PRESS",
            "sentPercent1RM": 75,
            "storedPercent1RM": None,
        }
    ]


def test_find_dropped_percentages_ignores_steps_without_percentage():
    sent = _workout(_step(1, "SQUAT", "BELT_SQUAT"))
    stored = _workout(_percent_step(1, "BELT_SQUAT", None))
    assert find_dropped_percentages(sent, stored) == []


def test_upload_reports_dropped_percentages_after_read_back():
    api = FakeGarmin(drop_percentages=True)
    payload = _workout(_percent_step(1, "DUMBBELL_BENCH_PRESS", 75))

    result = upload_strength_workout_payload(payload, connectapi_fn=api)

    assert result["droppedPercent1RM"] == [
        {
            "stepOrder": 1,
            "exerciseName": "DUMBBELL_BENCH_PRESS",
            "sentPercent1RM": 75,
            "storedPercent1RM": None,
        }
    ]
