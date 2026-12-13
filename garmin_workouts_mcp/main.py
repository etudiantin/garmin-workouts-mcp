from fastmcp import FastMCP
import sys
import logging
from contextlib import closing
from datetime import datetime
from .garmin_workout import make_payload
from .strength_workout import (
    build_strength_workout_from_simple,
    prepare_strength_workout_payload,
)
from .strength_upload_service import LIST_WORKOUTS_PARAMS, upload_strength_workout_payload
from .payload_logger import extract_workout_name, log_payload
from . import garmin_client
from . import training_log
from .exercise_search import load_exercise_index, search_exercises as _search_exercises

LIST_WORKOUTS_ENDPOINT = "/workout-service/workouts"
GET_WORKOUT_ENDPOINT = "/workout-service/workout/{workout_id}"
DELETE_WORKOUT_ENDPOINT = "/workout-service/workout/{workout_id}"
GET_ACTIVITY_ENDPOINT = "/activity-service/activity/{activity_id}"
GET_ACTIVITY_WEATHER_ENDPOINT = "/activity-service/activity/{activity_id}/weather"
LIST_ACTIVITIES_ENDPOINT = "/activitylist-service/activities/search/activities"
CREATE_WORKOUT_ENDPOINT = "/workout-service/workout"
SCHEDULE_WORKOUT_ENDPOINT = "/workout-service/schedule/{workout_id}"
LIST_SCHEDULED_WORKOUTS_ENDPOINT = "/workout-service/schedule/workoutScheduleByPeriod"
UNSCHEDULE_WORKOUT_ENDPOINT = "/workout-service/schedule/{schedule_id}"
CALENDAR_WEEK_ENDPOINT = "/calendar-service/year/{year}/month/{month}/day/{day}/start/{start}"
CALENDAR_MONTH_ENDPOINT = "/calendar-service/year/{year}/month/{month}"

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    stream=sys.stderr
)
logger = logging.getLogger(__name__)

mcp = FastMCP(name="GarminConnectWorkoutsServer")


def _format_garth_error(error: Exception) -> str:
    """
    Add HTTP status/body details when available from garth exceptions.
    """
    if isinstance(error, garmin_client.GarminApiError):
        return str(error)  # already carries status and body
    http_error = getattr(error, "error", None)
    response = getattr(http_error, "response", None)

    if response is None:
        return str(error)

    try:
        error_body = response.json()
    except Exception:
        error_body = response.text

    return f"{error} | status={response.status_code} | body={error_body}"

@mcp.tool
def list_workouts() -> dict:
    """
    List all workouts available on Garmin Connect.

    Returns:
        A dictionary containing a list of workouts.
    """
    workouts = garmin_client.connectapi(LIST_WORKOUTS_ENDPOINT, params=LIST_WORKOUTS_PARAMS)
    return {"workouts": workouts}

@mcp.tool
def get_workout(workout_id: str) -> dict:
    """
    Get details of a specific workout by its ID.

    Args:
        workout_id: ID of the workout to retrieve.

    Returns:
        Workout details as a dictionary.
    """
    endpoint = GET_WORKOUT_ENDPOINT.format(workout_id=workout_id)
    workout = garmin_client.connectapi(endpoint)
    return {"workout": workout}

@mcp.tool
def get_activity(activity_id: str) -> dict:
    """
    Get details of a specific activity by its ID. An activity represents a completed run, ride, swim, etc.

    Args:
        activity_id: ID of the activity to retrieve. As returned by the `get_calendar` tool.

    Returns:
        Activity details as a dictionary.
    """
    endpoint = GET_ACTIVITY_ENDPOINT.format(activity_id=activity_id)
    activity = garmin_client.connectapi(endpoint)
    return {"activity": activity}

@mcp.tool
def list_activities(limit: int = 20, start: int = 0, activityType: str = None, search: str = None) -> dict:
    """
    List activities (completed runs, rides, swims, etc.) from Garmin Connect.

    Args:
        limit: Number of activities to return (default=20)
        start: Starting position for pagination (default=0)
        activityType: Filter by activity type. Accepted values include:
            - "auto_racing", "backcountry_skiing_snowboarding_ws", "bouldering", "breathwork"
            - "cross_country_skiing_ws", "cycling", "diving", "e_sport", "fitness_equipment"
            - "hiking", "indoor_climbing", "motorcycling", "multi_sport", "offshore_grinding"
            - "onshore_grinding", "other", "resort_skiing_snowboarding_ws", "running"
            - "safety", "skate_skiing_ws", "surfing", "swimming", "walking"
            - "windsurfing", "winter_sports", "yoga"
        search: Search for activities containing this string in their name

    Returns:
        A dictionary containing a list of activities and pagination info.
    """
    params = {
        "limit": limit,
        "start": start
    }

    if activityType is not None:
        params["activityType"] = activityType

    if search is not None:
        params["search"] = search

    activities = garmin_client.connectapi(LIST_ACTIVITIES_ENDPOINT, "GET", params=params)
    return {"activities": activities}

@mcp.tool
def get_activity_weather(activity_id: str) -> dict:
    """
    Get weather information for a specific activity.

    Args:
        activity_id: ID of the activity to retrieve weather for.

    Returns:
        Weather details as a dictionary containing temperature, conditions, etc.
    """
    endpoint = GET_ACTIVITY_WEATHER_ENDPOINT.format(activity_id=activity_id)
    weather = garmin_client.connectapi(endpoint)
    return {"weather": weather}

@mcp.tool
def schedule_workout(workout_id: str, date: str) -> dict:
    """
    Schedule a workout on Garmin Connect.

    Args:
        workout_id: ID of the workout to schedule.
        date: Date to schedule the workout in ISO format (YYYY-MM-DD).

    Returns:
        workoutScheduleId: ID of the scheduled workout.

    Raises:
        ValueError: If the date format is incorrect.
        Exception: If scheduling the workout fails.
    """

    # verify date format
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Date must be in ISO format (YYYY-MM-DD)")

    payload = {
        "date": date,
    }

    endpoint = SCHEDULE_WORKOUT_ENDPOINT.format(workout_id=workout_id)
    result = garmin_client.connectapi(endpoint, method="POST", json=payload)
    workout_scheduled_id = result.get("workoutScheduleId")
    if workout_scheduled_id is None:
        raise Exception(f"Scheduling workout failed: {result}")

    return {"workoutScheduleId": str(workout_scheduled_id)}

@mcp.tool
def list_scheduled_workouts(start_date: str, end_date: str) -> dict:
    """
    List workouts scheduled on the Garmin Connect calendar between two dates (inclusive).

    Args:
        start_date: First day of the period, ISO format (YYYY-MM-DD).
        end_date: Last day of the period, ISO format (YYYY-MM-DD).

    Returns:
        scheduledWorkouts: the scheduled entries; each carries the workoutScheduleId
        needed by unschedule_workout.

    Raises:
        ValueError: If a date is not YYYY-MM-DD or start_date is after end_date.
    """
    try:
        start = datetime.strptime(start_date, "%Y-%m-%d")
        end = datetime.strptime(end_date, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Dates must be in ISO format (YYYY-MM-DD)")
    if start > end:
        raise ValueError("start_date must be on or before end_date")

    scheduled = garmin_client.connectapi(
        LIST_SCHEDULED_WORKOUTS_ENDPOINT,
        params={"startDate": start_date, "endDate": end_date},
    )
    return {"scheduledWorkouts": scheduled}

@mcp.tool
def unschedule_workout(schedule_id: str) -> bool:
    """
    Remove a scheduled workout from the Garmin Connect calendar. The workout itself is kept.

    Args:
        schedule_id: workoutScheduleId returned by schedule_workout or list_scheduled_workouts.

    Returns:
        True when the schedule entry was removed. On failure the error explains why.
    """
    endpoint = UNSCHEDULE_WORKOUT_ENDPOINT.format(schedule_id=schedule_id)
    try:
        garmin_client.connectapi(endpoint, method="DELETE")
    except Exception as e:
        logger.error("Failed to remove workout schedule %s: %s", schedule_id, e)
        raise Exception(f"Failed to remove workout schedule {schedule_id}: {_format_garth_error(e)}") from e
    logger.info("Workout schedule %s removed", schedule_id)
    return True

@mcp.tool
def delete_workout(workout_id: str) -> bool:
    """
    Delete a workout from Garmin Connect.

    Args:
        workout_id: ID of the workout to delete.

    Returns:
        True when the workout was deleted. On failure the error explains why.
    """
    endpoint = DELETE_WORKOUT_ENDPOINT.format(workout_id=workout_id)

    try:
        garmin_client.connectapi(endpoint, method="DELETE")
    except Exception as e:
        logger.error("Failed to delete workout %s: %s", workout_id, e)
        raise Exception(f"Failed to delete workout {workout_id}: {_format_garth_error(e)}") from e
    logger.info("Workout %s deleted successfully", workout_id)
    return True

@mcp.tool
def upload_workout(workout_data: dict) -> dict:
    """
    Uploads a structured workout to Garmin Connect.

    Args:
        workout_data: Workout data in JSON format to upload. Use the `generate_workout_data_prompt` tool to create a prompt for the LLM to generate this data.

    Returns:
        The uploaded workout's ID on Garmin Connect.

    Raises:
        Exception: If the upload fails or the workout ID is not returned.
    """

    logger.info("Workout data received from client: %s", workout_data)

    if not isinstance(workout_data, dict):
        raise ValueError("workout_data must be an object.")

    if "type" not in workout_data:
        required_native_keys = {"workoutName", "sportType", "workoutSegments"}
        if required_native_keys.issubset(workout_data):
            raise ValueError(
                "upload_workout expects the simplified schema with root 'type'. "
                "Detected native Garmin payload; use upload_strength_workout instead."
            )
        raise ValueError("upload_workout requires root field 'type'.")

    try:
        # Convert to Garmin payload format
        payload = make_payload(workout_data)

        # logging the payload for debugging
        logger.info("Payload to be sent to Garmin Connect: %s", payload)

        # Create workout on Garmin Connect
        result = garmin_client.connectapi("/workout-service/workout", method="POST", json=payload)

        # logging the result for debugging
        logger.info("Response from Garmin Connect: %s", result)

        workout_id = result.get("workoutId")

        if workout_id is None:
            raise Exception("No workout ID returned")

        return {"workoutId": str(workout_id)}

    except ValueError:
        raise
    except Exception as e:
        raise Exception(f"Failed to upload workout to Garmin Connect: {_format_garth_error(e)}")


@mcp.tool
def garmin_status() -> dict:
    """
    Check the connection to Garmin Connect: whether the saved session works, the account's
    display name, where tokens are read from (GARTH_HOME) and the versions in use.
    Use it to diagnose errors before retrying other tools.

    Returns:
        connected (bool), displayName or error, garthHome, versions.
    """
    return garmin_client.session_status()


@mcp.tool
def search_exercises(
    query: str = None,
    category: str = None,
    muscle: str = None,
    equipment: str = None,
    limit: int = 20,
) -> dict:
    """
    Find the exact Garmin category/exerciseName keys accepted by build_strength_workout and
    upload_strength_workout. Use it before building a strength workout instead of guessing keys.

    Args:
        query: Exercise name in English or French, or a key (e.g. "développé couché haltères",
            "belt squat", "BARBELL_BACK_SQUAT"). Accents and case are ignored; small typos are tolerated.
        category: Garmin category key, e.g. "SQUAT", "BENCH_PRESS".
        muscle: Muscle worked (primary or secondary). Garmin keys (CHEST, QUADS, GLUTES, LATS, ...)
            or French names (pectoraux, quadriceps, fessiers, dorsaux, ...).
        equipment: Garmin keys (DUMBBELL, BARBELL, CABLE_MACHINE, KETTLEBELL, ...) or French names
            (haltères, barre, poulie, élastique, ...). "poids du corps" / "bodyweight" = no equipment.
        limit: Maximum number of results (1 to 100).

    Returns:
        count and exercises: category, exerciseName, name_en, name_fr, primaryMuscles,
        secondaryMuscles, equipment (null when Garmin's catalog has no data for the exercise).
    """
    limit = max(1, min(int(limit), 100))
    exercises = _search_exercises(
        load_exercise_index(),
        query=query,
        category=category,
        muscle=muscle,
        equipment=equipment,
        limit=limit,
    )
    return {"count": len(exercises), "exercises": exercises}


@mcp.tool
def build_strength_workout(workout_data: dict, input_format: str) -> dict:
    """
    Build and validate a strength workout using Garmin's native workout JSON shape.
    Exercise keys (category + exerciseName) must exist in Garmin's whitelist: look them up with
    search_exercises first; an unknown key is rejected with the closest known pairs.

    Args:
        workout_data: Workout payload in either "simple" or "native" format. Simple format:
            {"name", "description"?, "steps": [...]}, each step one of
            {"type": "exercise", "category", "exerciseName", "reps" | "durationSeconds",
             "weightKg"? | "percent1RM"?, "minReps"?, "stepType"? ("warmup"/"interval"), "description"?},
            {"type": "rest", "durationSeconds"?} (no duration = lap button),
            {"type": "repeat", "iterations", "steps": [...], "skipLastRest"?}.
            percent1RM is the load as a whole percentage (1-255) of the exercise's 1RM saved in
            Garmin Connect; it cannot be combined with weightKg.
        input_format: Must be either "simple" or "native".

    Returns:
        A dictionary with a normalized native Garmin strength workout payload.
    """
    if not isinstance(input_format, str):
        raise ValueError("input_format must be 'simple' or 'native'.")

    normalized_input_format = input_format.lower().strip()
    if normalized_input_format not in {"simple", "native"}:
        raise ValueError("input_format must be 'simple' or 'native'.")

    if normalized_input_format == "simple":
        native_workout = build_strength_workout_from_simple(workout_data)
    else:
        native_workout = workout_data

    payload = prepare_strength_workout_payload(native_workout)
    return {"workout": payload}


@mcp.tool
def upload_strength_workout(
    workout_data: dict,
    replace_existing: bool = False,
    name_match_mode: str = "exact",
) -> dict:
    """
    Upload a strength training workout using Garmin's native workout JSON format.

    Args:
        workout_data: Native Garmin strength workout JSON.
        replace_existing: If true, the first existing strength workout with the same name is
            updated in place (same workoutId, calendar schedules kept); any other match is deleted.
            If the in-place update fails, a new workout is created and the old ones are deleted.
        name_match_mode: Name matching strategy when replace_existing is true ("exact" or "contains").

    Returns:
        workoutId on Garmin Connect; updatedInPlace=true when an existing workout was updated;
        replacedWorkoutIds for workouts that were deleted. After saving, the workout is read back:
        droppedExercises lists exercise names Garmin silently blanked, droppedPercent1RM lists
        % of 1RM loads it did not keep, and readBackError is set if the read failed.
    """
    log_payload(workout_data, extract_workout_name(workout_data))
    logger.info("Strength workout data received from client: %s", workout_data)

    if isinstance(workout_data, dict) and "workout" in workout_data and "workoutName" not in workout_data:
        nested_workout = workout_data.get("workout")
        if isinstance(nested_workout, dict):
            workout_data = nested_workout

    payload = prepare_strength_workout_payload(workout_data)
    logger.info("Strength workout payload to be sent to Garmin Connect: %s", payload)

    result = upload_strength_workout_payload(
        payload,
        replace_existing=replace_existing,
        name_match_mode=name_match_mode,
        connectapi_fn=garmin_client.connectapi,
        format_error=_format_garth_error,
        logger=logger,
    )
    _record_planned_workout(result, payload)
    return result


def _record_planned_workout(result: dict, payload: dict) -> None:
    """Keep the sent workout in the training log; a log failure never fails the upload."""
    workout_id = result.get("workoutId") if isinstance(result, dict) else None
    if not workout_id:
        return
    try:
        with closing(training_log.connect()) as conn:
            training_log.record_planned(conn, workout_id, payload.get("workoutName"), payload)
    except Exception as error:
        logger.warning("Could not record workout %s in the training log: %s", workout_id, error)


@mcp.tool
def coach_context() -> dict:
    """
    Read the coach's training log: call this at the start of every coaching conversation.

    Returns the current strategy sections (cycle, programme, contraintes, progression, ...), the
    latest journal entries (felt effort, pain scores, decisions), the latest sessions done on
    Garmin, and for each exercise done in the 8 weeks before the latest session, its best set
    (heaviest, then most reps) in each of its last 3 sessions (weights in kg).
    last_sync tells when Garmin sessions were last imported: run coach_sync_garmin if it is old.
    """
    with closing(training_log.connect()) as conn:
        return training_log.get_context(conn)


@mcp.tool
def coach_update_strategy(section: str, content: str, reason: str) -> dict:
    """
    Save a new version of one section of the coach's strategy (older versions are kept).

    Args:
        section: e.g. "objectifs", "cycle" (name, start date, phase, week), "programme" (prescribed
            sessions), "contraintes" (shoulder stage, ceilings), "progression" (next load jumps), "notes".
        content: the full new text of the section (markdown), not a diff.
        reason: why it changes (decision, reassessment, Pierre's request).
    """
    with closing(training_log.connect()) as conn:
        return training_log.update_strategy(conn, section, content, reason)


@mcp.tool
def coach_log(
    kind: str,
    text: str,
    date: str = None,
    activity_id: int = None,
    data: dict = None,
) -> dict:
    """
    Add a dated entry to the training journal.

    Args:
        kind: "ressenti" (after a session), "douleur", "decision", "reevaluation" or "note".
        text: what happened or was decided, and why.
        date: YYYY-MM-DD, default today.
        activity_id: the Garmin activity it refers to, if any (see coach_context recent_sessions).
        data: structured values, e.g. {"eva": {"epaule_g": 1}, "rir": {"BARBELL_BENCH_PRESS": 2}, "fatigue": 3}.
    """
    with closing(training_log.connect()) as conn:
        return training_log.add_journal(conn, kind, text, date=date, activity_id=activity_id, data=data)


@mcp.tool
def coach_sync_garmin(since: str = None) -> dict:
    """
    Import strength sessions done on Garmin into the training log, with every set (reps, weight in kg).

    Sessions already imported are skipped, so it is safe to call after each session.

    Args:
        since: YYYY-MM-DD; stop at older sessions. Default: 14 days before the latest imported
            session (the whole history on the very first import).
    """
    with closing(training_log.connect()) as conn:
        return training_log.sync_activities(conn, garmin_client.connectapi, since=since)


@mcp.tool
def coach_exercise_history(exercise_name: str, limit: int = 10) -> dict:
    """
    Sets done on one exercise, session by session, newest first (weights in kg).

    Args:
        exercise_name: exact Garmin exerciseName, e.g. "BARBELL_BENCH_PRESS" (find it with
            search_exercises or in coach_context).
        limit: number of sessions (default 10).
    """
    with closing(training_log.connect()) as conn:
        return {"exercise_name": exercise_name, "history": training_log.exercise_history(conn, exercise_name, limit)}


@mcp.tool
def coach_query(sql: str) -> dict:
    """
    Run one read-only SELECT on the training log, for analyses (weekly volume, push/pull ratio, ...).

    The query must start with SELECT or WITH (no leading comment). Tables:
    strategy(id, section, content, reason, updated_at), journal(id, date, kind, text, data JSON,
    activity_id, created_at), sessions(activity_id, workout_id, name, date, start_time, duration_s,
    avg_hr, max_hr), sets(activity_id, set_index, category, exercise_name, reps, weight_kg,
    duration_s, step_index), planned(workout_id, name, uploaded_at, payload JSON).
    Dates are ISO text (YYYY-MM-DD, or date and time). At most 500 rows, 5 s per query.
    """
    with closing(training_log.connect()):
        pass  # make sure the file and tables exist before opening it read-only
    return training_log.read_only_query(None, sql)

@mcp.tool
def get_calendar(year: int, month: int, day: int = None, start: int = 1) -> dict:
    """
    Get calendar data from Garmin Connect for different time periods.

    Args:
        year: Year (e.g., 2025)
        month: Month (1-12)
        day: Day of month (1-31). If provided, gets corresponding weekly view that includes this day.
             If omitted, gets monthly view for the entire month.
        start: Day offset for weekly queries (defaults to 1). Controls which day of the week
               the 7-day period begins. Each increment shifts the start date forward by one day:
               - start=0: Week starts on Sunday
               - start=1: Week starts on Monday (DEFAULT)
               - start=2: Week starts on Tuesday
               - start=3: Week starts on Wednesday
               - start=4: Week starts on Thursday
               And so on. Different start values return different 7-day windows with varying
               calendar items, useful for different training schedules and calendar preferences.

    Returns:
        Calendar data with workouts and activities for the specified period.

    Raises:
        ValueError: If any of the date parameters are invalid.
    """
    # Input validation
    if not (1900 <= year <= 2100):
        raise ValueError(f"Year must be between 1900 and 2100, got {year}")

    if not (1 <= month <= 12):
        raise ValueError(f"Month must be between 1 and 12, got {month}")

    if day is not None:
        if not (1 <= day <= 31):
            raise ValueError(f"Day must be between 1 and 31, got {day}")
        try:
            datetime(year, month, day)
        except ValueError:
            raise ValueError(f"Invalid date: {year}-{month:02d}-{day:02d}")

    # Convert month from 1-based (human readable) to 0-based (Garmin API)
    garmin_month = month - 1

    if day is not None:
        # Weekly view
        endpoint = CALENDAR_WEEK_ENDPOINT.format(
            year=year, month=garmin_month, day=day, start=start
        )
        view_type = "week"
    else:
        # Monthly view (default)
        endpoint = CALENDAR_MONTH_ENDPOINT.format(
            year=year, month=garmin_month
        )
        view_type = "month"

    calendar_data = garmin_client.connectapi(endpoint)

    return {
        "calendar": calendar_data,
        "view_type": view_type,
        "period": {
            "year": year,
            "month": month,
            "day": day,
            "start": start if day else None
        }
    }

@mcp.tool
def generate_workout_data_prompt(description: str) -> dict:
    """
    Generate prompt for LLM to create structured workout data based on a natural language description. The LLM
    should use the returned prompt to generate a JSON object that can then be used with the `upload_workout` tool.

    Args:
        description: Natural language description of the workout

    Returns:
        Prompt for the LLM to generate structured workout data
    """

    return {"prompt": f"""
    You are a fitness coach.
    Given the following workout description, create a structured JSON object that represents the workout.
    The generated JSON should be compatible with the `upload_workout` tool.

    Workout Description:
    {description}

    Requirements:
    - The output must be valid JSON.
    - For pace targets, use decimal minutes per km (e.g., 4:40 min/km = 4.67 minutes per km)
    - For time-based steps, use stepDuration in seconds
    - For distance-based steps, use stepDistance with appropriate distanceUnit
    - Use the following structure for the workout object:
    {{
    "name": "Workout Name",
    "type": "running" | "cycling" | "swimming" | "walking" | "cardio" | "strength",
    "steps": [
        {{
        "stepName": "Step Name",
        "stepDescription": "Description",
        "endConditionType": "time" | "distance",
        "stepDuration": duration_in_seconds,
        "stepDistance": distance_value,
        "distanceUnit": "m" | "km" | "mile",
        "stepType": "warmup" | "cooldown" | "interval" | "recovery" | "rest" | "repeat",
        "target": {{
            "type": "no target" | "pace" | "heart rate" | "power" | "cadence" | "speed",
            "value": [minValue, maxValue] | singleValue,
            "unit": "min_per_km" | "bpm" | "watts"
        }},
        "numberOfIterations": number,
        "steps": []
        }}
    ]
    }}

    Examples:
    - For 4:40 min/km pace: "value": 4.67 or "value": [4.5, 4.8]
    - For 160 bpm heart rate: "value": 160 or "value": [150, 170]
    - For no target: "type": "no target", "value": null, "unit": null
    """}

def login():
    """Login to Garmin Connect (saved garth session, else GARMIN_EMAIL / GARMIN_PASSWORD)."""
    garmin_client.login(logger=logger)

def main():
    """Main entry point for the console script."""
    login()
    mcp.run()

if __name__ == "__main__":
    main()
