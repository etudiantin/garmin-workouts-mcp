"""Garmin Connect API paths used by the server, in one place."""

# Workouts
LIST_WORKOUTS = "/workout-service/workouts"
# Same query as the Garmin Connect web app, so the whole list is requested explicitly.
LIST_WORKOUTS_PARAMS = {"start": 1, "limit": 9999, "myWorkoutsOnly": True}
CREATE_WORKOUT = "/workout-service/workout"
WORKOUT = "/workout-service/workout/{workout_id}"  # GET, PUT (update) and DELETE

# Calendar schedules
SCHEDULE_WORKOUT = "/workout-service/schedule/{workout_id}"
UNSCHEDULE_WORKOUT = "/workout-service/schedule/{schedule_id}"
LIST_SCHEDULED_WORKOUTS = "/workout-service/schedule/workoutScheduleByPeriod"
CALENDAR_WEEK = "/calendar-service/year/{year}/month/{month}/day/{day}/start/{start}"
CALENDAR_MONTH = "/calendar-service/year/{year}/month/{month}"

# Activities
LIST_ACTIVITIES = "/activitylist-service/activities/search/activities"
ACTIVITY = "/activity-service/activity/{activity_id}"
ACTIVITY_WEATHER = "/activity-service/activity/{activity_id}/weather"
ACTIVITY_EXERCISE_SETS = "/activity-service/activity/{activity_id}/exerciseSets"

# Account
SOCIAL_PROFILE = "/userprofile-service/socialProfile"
