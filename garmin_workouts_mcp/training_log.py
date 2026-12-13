"""Training log kept by the coach: strategy, journal, and sessions imported from Garmin.

A SQLite file (``COACH_DB_PATH``, default ``~/.garmin-workouts-mcp/coach.db``) so the coach keeps
its strategy and the lifting history from one conversation to the next. On the Synology NAS it
lives in a mounted volume, reachable from every Claude client through the MCP server.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from datetime import date, datetime, timedelta
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import endpoints

STRENGTH_TYPE_KEY = "strength_training"
JOURNAL_KINDS = ("ressenti", "douleur", "decision", "reevaluation", "note")
# Without `since`, a sync re-reads the activity list back to this many days before the latest
# imported session (late uploads from the watch are still caught).
SYNC_OVERLAP_DAYS = 14
QUERY_TIMEOUT_S = 5.0

_SCHEMA = """
CREATE TABLE IF NOT EXISTS strategy (
    id INTEGER PRIMARY KEY,
    section TEXT NOT NULL,
    content TEXT NOT NULL,
    reason TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS journal (
    id INTEGER PRIMARY KEY,
    date TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    data TEXT,
    activity_id INTEGER,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    activity_id INTEGER PRIMARY KEY,
    workout_id INTEGER,
    name TEXT,
    date TEXT NOT NULL,
    start_time TEXT,
    duration_s REAL,
    avg_hr REAL,
    max_hr REAL,
    imported_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sets (
    activity_id INTEGER NOT NULL REFERENCES sessions(activity_id),
    set_index INTEGER NOT NULL,
    category TEXT,
    exercise_name TEXT,
    reps INTEGER,
    weight_kg REAL,
    duration_s REAL,
    step_index INTEGER,
    PRIMARY KEY (activity_id, set_index)
);
CREATE INDEX IF NOT EXISTS sets_by_exercise ON sets(exercise_name);
CREATE TABLE IF NOT EXISTS planned (
    workout_id TEXT PRIMARY KEY,
    name TEXT,
    uploaded_at TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def default_db_path() -> Path:
    configured = os.getenv("COACH_DB_PATH")
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".garmin-workouts-mcp" / "coach.db"


def connect(path: str | os.PathLike | None = None) -> sqlite3.Connection:
    """Open the log, creating its folder and tables if needed."""
    db_path = Path(path) if path is not None else default_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _iso_date(value: str, label: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise ValueError(f"{label} must be a date in YYYY-MM-DD format, got {value!r}.") from None


def update_strategy(conn: sqlite3.Connection, section: str, content: str, reason: str) -> dict[str, Any]:
    """Store a new version of a strategy section; older versions are kept."""
    section = (section or "").strip().lower()
    if not section:
        raise ValueError("section is required (e.g. cycle, programme, contraintes).")
    updated_at = _now()
    with conn:
        conn.execute(
            "INSERT INTO strategy (section, content, reason, updated_at) VALUES (?, ?, ?, ?)",
            (section, content, reason, updated_at),
        )
    version = conn.execute("SELECT COUNT(*) FROM strategy WHERE section = ?", (section,)).fetchone()[0]
    return {"section": section, "version": version, "updated_at": updated_at}


def current_strategy(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """Latest version of each strategy section."""
    rows = conn.execute(
        """
        SELECT section, content, reason, updated_at,
               (SELECT COUNT(*) FROM strategy s2 WHERE s2.section = s.section AND s2.id <= s.id) AS version
        FROM strategy s
        WHERE id = (SELECT MAX(id) FROM strategy s3 WHERE s3.section = s.section)
        ORDER BY section
        """
    ).fetchall()
    return {
        row["section"]: {
            "content": row["content"],
            "reason": row["reason"],
            "updated_at": row["updated_at"],
            "version": row["version"],
        }
        for row in rows
    }


def add_journal(
    conn: sqlite3.Connection,
    kind: str,
    text: str,
    date: str | None = None,
    activity_id: int | None = None,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Add a dated journal entry (felt effort, pain, decision, reassessment or note)."""
    if kind not in JOURNAL_KINDS:
        raise ValueError(f"kind must be one of {', '.join(JOURNAL_KINDS)}.")
    entry_date = _iso_date(date, "date") if date else datetime.now().date().isoformat()
    with conn:
        cursor = conn.execute(
            "INSERT INTO journal (date, kind, text, data, activity_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (entry_date, kind, text, json.dumps(data, ensure_ascii=False) if data else None, activity_id, _now()),
        )
    return {"id": cursor.lastrowid, "date": entry_date, "kind": kind}


def record_planned(conn: sqlite3.Connection, workout_id: Any, name: str | None, payload: dict[str, Any]) -> None:
    """Remember a workout sent to Garmin (the latest version replaces the previous one)."""
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO planned (workout_id, name, uploaded_at, payload) VALUES (?, ?, ?, ?)",
            (str(workout_id), name, _now(), json.dumps(payload, ensure_ascii=False)),
        )


def _grams_to_kg(value: Any) -> float | None:
    if value is None:
        return None
    return round(float(value) / 1000.0, 3)


def sync_activities(
    conn: sqlite3.Connection,
    connectapi_fn: Callable[..., Any],
    since: str | None = None,
    page_size: int = 50,
) -> dict[str, Any]:
    """Import strength activities done on Garmin, with their active sets. Already imported ones are skipped.

    The activity list is read newest first and stops at the first activity older than `since`
    (YYYY-MM-DD). Without `since`, it stops SYNC_OVERLAP_DAYS before the latest imported session
    (the whole history on the first import). Weights come from Garmin in grams and are stored in kg.
    """
    if since:
        since = _iso_date(since, "since")
    else:
        latest = conn.execute("SELECT MAX(date) FROM sessions WHERE date != ''").fetchone()[0]
        if latest:
            since = (date.fromisoformat(latest) - timedelta(days=SYNC_OVERLAP_DAYS)).isoformat()
    known = {row[0] for row in conn.execute("SELECT activity_id FROM sessions")}
    imported: list[str] = []
    start = 0
    while True:
        page = connectapi_fn(
            endpoints.LIST_ACTIVITIES,
            "GET",
            params={"start": start, "limit": page_size, "activityType": "fitness_equipment"},
        ) or []
        reached_since = False
        for activity in page:
            activity_date = (activity.get("startTimeLocal") or "")[:10]
            if since and activity_date and activity_date < since:
                reached_since = True
                break
            if (activity.get("activityType") or {}).get("typeKey") != STRENGTH_TYPE_KEY:
                continue
            activity_id = activity.get("activityId")
            if activity_id is None or activity_id in known:
                continue
            _import_activity(conn, connectapi_fn, activity, activity_date)
            known.add(activity_id)
            imported.append(f"{activity_date} {activity.get('activityName')}")
        if reached_since or len(page) < page_size:
            break
        start += page_size

    with conn:
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('last_sync', ?)", (_now(),))
    return {"imported": len(imported), "sessions": imported}


def _import_activity(
    conn: sqlite3.Connection,
    connectapi_fn: Callable[..., Any],
    activity: dict[str, Any],
    activity_date: str,
) -> None:
    """Store one Garmin activity and its active sets (weights converted from grams to kg)."""
    activity_id = activity["activityId"]
    detail = connectapi_fn(endpoints.ACTIVITY_EXERCISE_SETS.format(activity_id=activity_id)) or {}
    active_sets = [s for s in detail.get("exerciseSets") or [] if s.get("setType") == "ACTIVE"]
    with conn:
        conn.execute(
            """INSERT INTO sessions (activity_id, workout_id, name, date, start_time, duration_s, avg_hr, max_hr,
                                     imported_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                activity_id,
                activity.get("workoutId"),
                activity.get("activityName"),
                activity_date,
                activity.get("startTimeLocal"),
                activity.get("duration"),
                activity.get("averageHR"),
                activity.get("maxHR"),
                _now(),
            ),
        )
        for index, garmin_set in enumerate(active_sets, start=1):
            exercise = (garmin_set.get("exercises") or [{}])[0]
            conn.execute(
                """INSERT INTO sets (activity_id, set_index, category, exercise_name, reps, weight_kg, duration_s,
                                     step_index)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    activity_id,
                    index,
                    exercise.get("category"),
                    exercise.get("name"),
                    garmin_set.get("repetitionCount"),
                    _grams_to_kg(garmin_set.get("weight")),
                    garmin_set.get("duration"),
                    garmin_set.get("wktStepIndex"),
                ),
            )


def exercise_history(conn: sqlite3.Connection, exercise_name: str, limit: int = 10) -> list[dict[str, Any]]:
    """Sets done on one exercise, per session, newest first."""
    sessions = conn.execute(
        """
        SELECT DISTINCT se.activity_id, se.date, se.name, se.workout_id
        FROM sets st JOIN sessions se ON se.activity_id = st.activity_id
        WHERE UPPER(st.exercise_name) = UPPER(?)
        ORDER BY se.date DESC, se.activity_id DESC
        LIMIT ?
        """,
        (exercise_name, limit),
    ).fetchall()
    history = []
    for session in sessions:
        sets = conn.execute(
            """SELECT reps, weight_kg FROM sets
               WHERE activity_id = ? AND UPPER(exercise_name) = UPPER(?) ORDER BY set_index""",
            (session["activity_id"], exercise_name),
        ).fetchall()
        history.append(
            {
                "date": session["date"],
                "session": session["name"],
                "activity_id": session["activity_id"],
                "workout_id": session["workout_id"],
                "sets": [{"reps": s["reps"], "weight_kg": s["weight_kg"]} for s in sets],
            }
        )
    return history


def _best_sets(conn: sqlite3.Connection, sessions_per_exercise: int) -> dict[str, list[dict[str, Any]]]:
    """For each exercise of the last 8 weeks of sessions: best set (heaviest, then most reps) of its last sessions."""
    rows = conn.execute(
        """
        SELECT st.exercise_name, se.date, se.activity_id, st.reps, st.weight_kg
        FROM sets st JOIN sessions se ON se.activity_id = st.activity_id
        WHERE st.exercise_name IS NOT NULL AND (st.reps IS NOT NULL OR st.weight_kg IS NOT NULL)
          AND se.date >= date((SELECT MAX(date) FROM sessions), '-56 days')
        ORDER BY st.exercise_name, se.date DESC, se.activity_id DESC
        """
    ).fetchall()
    best: dict[str, list[dict[str, Any]]] = {}
    per_session: dict[tuple[str, int], dict[str, Any]] = {}
    for row in rows:
        key = (row["exercise_name"], row["activity_id"])
        if key not in per_session:
            if len(best.get(row["exercise_name"], [])) >= sessions_per_exercise:
                continue
            entry = {"date": row["date"], "best_weight_kg": row["weight_kg"], "reps": row["reps"], "sets": 0}
            per_session[key] = entry
            best.setdefault(row["exercise_name"], []).append(entry)
        entry = per_session[key]
        entry["sets"] += 1
        if (row["weight_kg"] or 0, row["reps"] or 0) > (entry["best_weight_kg"] or 0, entry["reps"] or 0):
            entry["best_weight_kg"], entry["reps"] = row["weight_kg"], row["reps"]
    return best


def get_context(
    conn: sqlite3.Connection,
    journal_limit: int = 15,
    recent_sessions: int = 6,
    sessions_per_exercise: int = 3,
) -> dict[str, Any]:
    """Everything the coach needs at the start of a conversation."""
    journal = [
        {
            "id": row["id"],
            "date": row["date"],
            "kind": row["kind"],
            "text": row["text"],
            "data": json.loads(row["data"]) if row["data"] else None,
            "activity_id": row["activity_id"],
        }
        for row in conn.execute("SELECT * FROM journal ORDER BY date DESC, id DESC LIMIT ?", (journal_limit,))
    ]
    sessions = [
        dict(row)
        for row in conn.execute(
            """SELECT se.activity_id, se.date, se.name, se.workout_id, se.duration_s, se.avg_hr,
                      (SELECT COUNT(*) FROM sets st WHERE st.activity_id = se.activity_id) AS sets
               FROM sessions se ORDER BY se.date DESC, se.activity_id DESC LIMIT ?""",
            (recent_sessions,),
        )
    ]
    last_sync = conn.execute("SELECT value FROM meta WHERE key = 'last_sync'").fetchone()
    return {
        "strategy": current_strategy(conn),
        "journal": journal,
        "recent_sessions": sessions,
        "exercises": _best_sets(conn, sessions_per_exercise),
        "last_sync": last_sync[0] if last_sync else None,
        "today": date.today().isoformat(),
    }


def read_only_query(
    path: str | os.PathLike | None,
    sql: str,
    max_rows: int = 500,
    timeout_s: float = QUERY_TIMEOUT_S,
) -> dict[str, Any]:
    """Run one SELECT on a read-only connection to the log, stopped after `timeout_s` seconds."""
    statement = (sql or "").strip()
    if not statement.upper().startswith(("SELECT", "WITH")):
        raise ValueError("Only SELECT (or WITH ... SELECT) queries are allowed.")
    db_path = Path(path) if path is not None else default_db_path()
    conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    deadline = time.monotonic() + timeout_s
    conn.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
    try:
        cursor = conn.execute(statement)
        rows = cursor.fetchmany(max_rows + 1)
        columns = [d[0] for d in cursor.description or []]
    except sqlite3.OperationalError as error:
        if time.monotonic() > deadline:
            raise ValueError(f"Query stopped: time limit of {timeout_s:g} s reached.") from error
        raise
    finally:
        conn.close()
    return {"columns": columns, "rows": [list(r) for r in rows[:max_rows]], "truncated": len(rows) > max_rows}
