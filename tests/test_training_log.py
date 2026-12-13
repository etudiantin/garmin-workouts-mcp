import sqlite3

import pytest

from garmin_workouts_mcp import training_log as tl

LIST_ENDPOINT = "/activitylist-service/activities/search/activities"


def _activity(activity_id, name, start, type_key="strength_training", workout_id=None):
    return {
        "activityId": activity_id,
        "activityName": name,
        "startTimeLocal": start,
        "activityType": {"typeKey": type_key},
        "workoutId": workout_id,
        "duration": 3600.5,
        "averageHR": 120.0,
        "maxHR": 170.0,
    }


def _set(category, name, reps, grams, set_type="ACTIVE", step=3):
    return {
        "setType": set_type,
        "exercises": [{"category": category, "name": name}],
        "repetitionCount": reps,
        "weight": grams,
        "duration": 30.2,
        "startTime": "2026-12-12T10:11:30.0",
        "wktStepIndex": step,
    }


class FakeGarmin:
    """Answers the activity list (newest first, paged) and each activity's exerciseSets."""

    def __init__(self, activities, sets_by_id):
        self.activities = activities
        self.sets_by_id = sets_by_id
        self.set_calls = []

    def __call__(self, endpoint, method="GET", params=None, json=None):
        if endpoint == LIST_ENDPOINT:
            start, limit = params["start"], params["limit"]
            return self.activities[start:start + limit]
        if endpoint.endswith("/exerciseSets"):
            activity_id = int(endpoint.split("/")[-2])
            self.set_calls.append(activity_id)
            return {"activityId": activity_id, "exerciseSets": self.sets_by_id[activity_id]}
        raise AssertionError(f"unexpected call {method} {endpoint}")


def _garmin():
    activities = [
        _activity(3, "FULL BODY S8 - C", "2026-12-12 11:02:09", workout_id=1783941198),
        _activity(99, "Course", "2026-12-11 08:00:00", type_key="running"),
        _activity(2, "FULL BODY S8 - B", "2026-12-10 17:43:54"),
        _activity(1, "FULL BODY S7 - C", "2026-12-04 11:00:00"),
    ]
    sets = {
        3: [
            _set("WARM_UP", "SHOULDER_CIRCLES", None, None),
            _set("BENCH_PRESS", "INCLINE_SMITH_MACHINE_BENCH_PRESS", 12, 42500.0),
            _set(None, None, None, None, set_type="REST"),
            _set("BENCH_PRESS", "INCLINE_SMITH_MACHINE_BENCH_PRESS", 10, 42500.0),
        ],
        2: [_set("ROW", "V_GRIP_CABLE_ROW", 15, 40000.0)],
        1: [_set("BENCH_PRESS", "INCLINE_SMITH_MACHINE_BENCH_PRESS", 12, 40000.0)],
    }
    return FakeGarmin(activities, sets)


@pytest.fixture
def conn(tmp_path):
    connection = tl.connect(tmp_path / "coach.db")
    yield connection
    connection.close()


def test_connect_creates_parent_directory_and_schema(tmp_path):
    path = tmp_path / "nested" / "coach.db"
    connection = tl.connect(path)
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    connection.close()
    assert path.exists()
    assert {"strategy", "journal", "sessions", "sets", "planned", "meta"} <= tables


def test_default_db_path_follows_env(monkeypatch, tmp_path):
    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "x.db"))
    assert tl.default_db_path() == tmp_path / "x.db"


def test_update_strategy_keeps_versions_and_returns_latest(conn):
    tl.update_strategy(conn, "cycle", "FULL BODY S1", "début du cycle")
    result = tl.update_strategy(conn, "cycle", "FULL BODY S9, phase intensive", "fin de S8")

    assert result["version"] == 2
    current = tl.current_strategy(conn)
    assert current["cycle"]["content"] == "FULL BODY S9, phase intensive"
    assert current["cycle"]["reason"] == "fin de S8"
    assert current["cycle"]["version"] == 2


def test_update_strategy_rejects_empty_section(conn):
    with pytest.raises(ValueError, match="section"):
        tl.update_strategy(conn, " ", "x", "y")


def test_add_journal_stores_data_and_defaults_date(conn):
    entry = tl.add_journal(conn, "ressenti", "Bonne séance", data={"eva": {"epaule_g": 1}, "rir": 2})
    assert entry["id"] == 1
    assert len(entry["date"]) == 10
    context = tl.get_context(conn)
    assert context["journal"][0]["data"] == {"eva": {"epaule_g": 1}, "rir": 2}


def test_add_journal_rejects_unknown_kind(conn):
    with pytest.raises(ValueError, match="kind"):
        tl.add_journal(conn, "humeur", "x")


def test_sync_imports_strength_sessions_and_active_sets_in_kg(conn):
    result = tl.sync_activities(conn, _garmin())

    assert result["imported"] == 3
    history = tl.exercise_history(conn, "incline_smith_machine_bench_press")
    assert [h["date"] for h in history] == ["2026-12-12", "2026-12-04"]
    assert history[0]["sets"] == [
        {"reps": 12, "weight_kg": 42.5},
        {"reps": 10, "weight_kg": 42.5},
    ]
    assert history[0]["workout_id"] == 1783941198


def test_sync_stores_active_sets_only(conn):
    tl.sync_activities(conn, _garmin())
    rows = conn.execute("SELECT exercise_name FROM sets WHERE activity_id = 3").fetchall()
    assert [r[0] for r in rows] == [
        "SHOULDER_CIRCLES",
        "INCLINE_SMITH_MACHINE_BENCH_PRESS",
        "INCLINE_SMITH_MACHINE_BENCH_PRESS",
    ]


def test_sync_is_idempotent(conn):
    garmin = _garmin()
    tl.sync_activities(conn, garmin)
    second = tl.sync_activities(conn, garmin)

    assert second["imported"] == 0
    assert garmin.set_calls == [3, 2, 1]
    assert conn.execute("SELECT COUNT(*) FROM sets").fetchone()[0] == 5


def test_sync_since_stops_at_older_activities(conn):
    result = tl.sync_activities(conn, _garmin(), since="2026-12-10")
    assert result["imported"] == 2
    assert tl.exercise_history(conn, "INCLINE_SMITH_MACHINE_BENCH_PRESS")[-1]["date"] == "2026-12-12"


def test_sync_pages_through_the_activity_list(conn):
    result = tl.sync_activities(conn, _garmin(), page_size=1)
    assert result["imported"] == 3


def test_context_gathers_strategy_journal_sessions_and_best_sets(conn):
    tl.sync_activities(conn, _garmin())
    tl.update_strategy(conn, "contraintes", "Épaule : étape 1", "6 mois sans douleur")
    tl.add_journal(conn, "decision", "Passer l'étape 1")

    context = tl.get_context(conn)

    assert context["strategy"]["contraintes"]["content"] == "Épaule : étape 1"
    assert context["journal"][0]["kind"] == "decision"
    assert context["recent_sessions"][0]["name"] == "FULL BODY S8 - C"
    assert context["last_sync"] is not None
    bench = context["exercises"]["INCLINE_SMITH_MACHINE_BENCH_PRESS"]
    assert bench[0] == {"date": "2026-12-12", "best_weight_kg": 42.5, "reps": 12, "sets": 2}
    assert "SHOULDER_CIRCLES" not in context["exercises"]


def test_record_planned_replaces_same_workout(conn):
    tl.record_planned(conn, "1783941198", "FULL BODY S8 - C", {"workoutName": "FULL BODY S8 - C"})
    tl.record_planned(conn, "1783941198", "FULL BODY S8 - C", {"workoutName": "v2"})
    rows = conn.execute("SELECT workout_id, payload FROM planned").fetchall()
    assert len(rows) == 1
    assert '"v2"' in rows[0][1]


def test_read_only_query_returns_rows(tmp_path):
    path = tmp_path / "coach.db"
    connection = tl.connect(path)
    tl.sync_activities(connection, _garmin())
    connection.close()

    result = tl.read_only_query(path, "SELECT name FROM sessions ORDER BY date")
    assert result["columns"] == ["name"]
    assert result["rows"] == [["FULL BODY S7 - C"], ["FULL BODY S8 - B"], ["FULL BODY S8 - C"]]


@pytest.mark.parametrize("sql", ["DELETE FROM sessions", "INSERT INTO meta VALUES ('a', 'b')", "DROP TABLE sets"])
def test_read_only_query_refuses_writes(tmp_path, sql):
    path = tmp_path / "coach.db"
    tl.connect(path).close()
    with pytest.raises(ValueError, match="SELECT"):
        tl.read_only_query(path, sql)


def test_read_only_query_cannot_write_even_through_with(tmp_path):
    path = tmp_path / "coach.db"
    tl.connect(path).close()
    with pytest.raises(sqlite3.OperationalError):
        tl.read_only_query(path, "WITH x AS (SELECT 1) DELETE FROM sessions")


def test_read_only_query_stops_a_runaway_query(tmp_path):
    path = tmp_path / "coach.db"
    tl.connect(path).close()
    endless = "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) SELECT count(*) FROM c"
    with pytest.raises(ValueError, match="time limit"):
        tl.read_only_query(path, endless, timeout_s=0.2)


@pytest.mark.parametrize("bad", ["12/01/2026", "2026-13-01", "hier"])
def test_dates_must_be_iso(conn, bad):
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        tl.add_journal(conn, "note", "x", date=bad)
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        tl.sync_activities(conn, _garmin(), since=bad)


def test_sync_without_since_only_rereads_recent_weeks(conn):
    garmin = _garmin()
    tl.sync_activities(conn, garmin)
    garmin.activities.insert(0, _activity(4, "FULL BODY S9 - A", "2026-12-14 10:00:00"))
    garmin.sets_by_id[4] = [_set("ROW", "FACE_PULL", 15, 12500.0)]
    garmin.activities += [_activity(5, "old 1", "2026-10-01 10:00:00"), _activity(6, "old 2", "2026-09-01 10:00:00")]
    listed = []
    original = garmin.__call__

    def spy(endpoint, method="GET", params=None, json=None):
        if params:
            listed.append(params["start"])
        return original(endpoint, method, params, json)

    result = tl.sync_activities(conn, spy, page_size=1)

    assert result["imported"] == 1
    # stops at the first activity older than the latest known session minus 14 days (index 5)
    assert max(listed) == 5
