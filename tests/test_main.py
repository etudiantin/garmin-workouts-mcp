import json
import pytest
from unittest.mock import call, patch


def _tool_fn(tool):
    """Return the plain function behind an @mcp.tool (fastmcp 2 wraps it, fastmcp 3 does not)."""
    return getattr(tool, "fn", tool)


def _native_strength_workout_payload():
    return {
        "workoutName": "Strength Test",
        "description": "Test payload",
        "sportType": {"sportTypeId": 5, "sportTypeKey": "strength_training"},
        "workoutSegments": [
            {
                "segmentOrder": 1,
                "sportType": {"sportTypeId": 5, "sportTypeKey": "strength_training"},
                "workoutSteps": [
                    {
                        "type": "ExecutableStepDTO",
                        "stepType": {"stepTypeId": 5, "stepTypeKey": "rest"},
                        "endCondition": {"conditionTypeId": 2, "conditionTypeKey": "time"},
                        "endConditionValue": 30.0,
                        "targetType": {"workoutTargetTypeId": 1, "workoutTargetTypeKey": "no.target"},
                        "category": None,
                        "exerciseName": None,
                        "weightValue": -1.0,
                        "weightUnit": {"unitId": 8, "unitKey": "kilogram", "factor": 1000.0},
                    }
                ],
            }
        ],
    }


class _FakeResponse:
    def __init__(self, status_code=400, json_body=None, text_body=""):
        self.status_code = status_code
        self._json_body = json_body
        self.text = text_body

    def json(self):
        if self._json_body is None:
            raise ValueError("No JSON body")
        return self._json_body


class _FakeHTTPError(Exception):
    def __init__(self, response):
        super().__init__("400 Client Error: Bad Request")
        self.response = response


class _FakeGarthHTTPError(Exception):
    def __init__(self, response):
        super().__init__("Error in request: 400 Client Error: Bad Request")
        self.error = _FakeHTTPError(response)


class TestListWorkouts:
    """Test cases for the list_workouts tool."""

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_list_workouts_success(self, mock_connectapi):
        """Test successful retrieval of workouts."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        list_workouts_func = _tool_fn(main_module.list_workouts)

        # Arrange
        expected_workouts = [
            {
                "workoutId": "12345",
                "workoutName": "Easy Run",
                "sportType": {"sportTypeKey": "running"},
                "estimatedDurationInSecs": 1800
            },
            {
                "workoutId": "67890",
                "workoutName": "Bike Intervals",
                "sportType": {"sportTypeKey": "cycling"},
                "estimatedDurationInSecs": 3600
            }
        ]
        mock_connectapi.return_value = expected_workouts

        # Act
        result = list_workouts_func()

        # Assert
        mock_connectapi.assert_called_once_with(
            "/workout-service/workouts",
            params={"start": 1, "limit": 9999, "myWorkoutsOnly": True},
        )
        assert result == {"workouts": expected_workouts}
        assert len(result["workouts"]) == 2
        assert result["workouts"][0]["workoutName"] == "Easy Run"
        assert result["workouts"][1]["workoutName"] == "Bike Intervals"

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_list_workouts_empty_list(self, mock_connectapi):
        """Test when no workouts are returned."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        list_workouts_func = _tool_fn(main_module.list_workouts)

        # Arrange
        mock_connectapi.return_value = []

        # Act
        result = list_workouts_func()

        # Assert
        mock_connectapi.assert_called_once_with(
            "/workout-service/workouts",
            params={"start": 1, "limit": 9999, "myWorkoutsOnly": True},
        )
        assert result == {"workouts": []}
        assert len(result["workouts"]) == 0

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_list_workouts_api_error(self, mock_connectapi):
        """Test when the Garmin API raises an exception."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        list_workouts_func = _tool_fn(main_module.list_workouts)

        # Arrange
        mock_connectapi.side_effect = Exception("API connection failed")

        # Act & Assert
        with pytest.raises(Exception, match="API connection failed"):
            list_workouts_func()

        mock_connectapi.assert_called_once_with(
            "/workout-service/workouts",
            params={"start": 1, "limit": 9999, "myWorkoutsOnly": True},
        )

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_list_workouts_none_response(self, mock_connectapi):
        """Test when the API returns None."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        list_workouts_func = _tool_fn(main_module.list_workouts)

        # Arrange
        mock_connectapi.return_value = None

        # Act
        result = list_workouts_func()

        # Assert
        mock_connectapi.assert_called_once_with(
            "/workout-service/workouts",
            params={"start": 1, "limit": 9999, "myWorkoutsOnly": True},
        )
        assert result == {"workouts": None}


class TestGetWorkout:
    """Test cases for the get_workout tool."""

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_workout_success(self, mock_connectapi):
        """Test successful retrieval of a specific workout."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_workout_func = _tool_fn(main_module.get_workout)

        # Arrange
        workout_id = "12345"
        expected_workout = {
            "workoutId": workout_id,
            "workoutName": "Test Workout",
            "sportType": {"sportTypeKey": "running"}
        }
        mock_connectapi.return_value = expected_workout

        # Act
        result = get_workout_func(workout_id)

        # Assert
        mock_connectapi.assert_called_once_with(f"/workout-service/workout/{workout_id}")
        assert result == {"workout": expected_workout}
        assert result["workout"]["workoutId"] == workout_id

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_workout_not_found(self, mock_connectapi):
        """Test get_workout when the workout is not found."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_workout_func = _tool_fn(main_module.get_workout)

        # Arrange
        workout_id = "non_existent_id"
        mock_connectapi.return_value = None

        # Act
        result = get_workout_func(workout_id)

        # Assert
        mock_connectapi.assert_called_once_with(f"/workout-service/workout/{workout_id}")
        assert result == {"workout": None}

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_workout_api_error(self, mock_connectapi):
        """Test get_workout when the API call fails."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_workout_func = _tool_fn(main_module.get_workout)

        # Arrange
        workout_id = "12345"
        mock_connectapi.side_effect = Exception("API Error")

        # Act & Assert
        with pytest.raises(Exception, match="API Error"):
            get_workout_func(workout_id)


class TestScheduleWorkout:
    """Test cases for the schedule_workout tool."""

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_schedule_workout_success(self, mock_connectapi):
        """Test successful workout scheduling."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        schedule_workout_func = _tool_fn(main_module.schedule_workout)

        # Arrange
        workout_id = "12345"
        date = "2024-01-15"
        expected_response = {"workoutScheduleId": "schedule_456"}
        mock_connectapi.return_value = expected_response

        # Act
        result = schedule_workout_func(workout_id, date)

        # Assert
        mock_connectapi.assert_called_once_with(
            f"/workout-service/schedule/{workout_id}",
            method="POST",
            json={"date": date}
        )
        assert result == {"workoutScheduleId": "schedule_456"}

    def test_schedule_workout_invalid_date_format(self,):
        """Test schedule_workout with invalid date format."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        schedule_workout_func = _tool_fn(main_module.schedule_workout)

        with pytest.raises(ValueError, match=r"Date must be in ISO format \(YYYY-MM-DD\)"):
            schedule_workout_func("123", "01/15/2024")

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_schedule_workout_api_error(self, mock_connectapi):
        """Test schedule_workout when the API call fails."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        schedule_workout_func = _tool_fn(main_module.schedule_workout)

        # Arrange
        workout_id = "12345"
        date = "2024-01-15"
        mock_connectapi.side_effect = Exception("API Error")

        # Act & Assert
        with pytest.raises(Exception, match="API Error"):
            schedule_workout_func(workout_id, date)


class TestListScheduledWorkouts:
    """Test cases for the list_scheduled_workouts tool."""

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_list_scheduled_workouts_queries_period(self, mock_connectapi):
        import garmin_workouts_mcp.main as main_module
        func = _tool_fn(main_module.list_scheduled_workouts)
        scheduled = [{"workoutScheduleId": 1, "workoutId": 42, "date": "2026-12-14"}]
        mock_connectapi.return_value = scheduled

        result = func("2026-12-01", "2026-12-31")

        mock_connectapi.assert_called_once_with(
            "/workout-service/schedule/workoutScheduleByPeriod",
            params={"startDate": "2026-12-01", "endDate": "2026-12-31"},
        )
        assert result == {"scheduledWorkouts": scheduled}

    def test_list_scheduled_workouts_rejects_bad_date(self):
        import garmin_workouts_mcp.main as main_module
        func = _tool_fn(main_module.list_scheduled_workouts)

        with pytest.raises(ValueError, match=r"YYYY-MM-DD"):
            func("01/12/2026", "2026-12-31")

    def test_list_scheduled_workouts_rejects_inverted_period(self):
        import garmin_workouts_mcp.main as main_module
        func = _tool_fn(main_module.list_scheduled_workouts)

        with pytest.raises(ValueError, match="start_date must be on or before end_date"):
            func("2026-12-31", "2026-12-01")


class TestUnscheduleWorkout:
    """Test cases for the unschedule_workout tool."""

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_unschedule_workout_success(self, mock_connectapi):
        import garmin_workouts_mcp.main as main_module
        func = _tool_fn(main_module.unschedule_workout)
        mock_connectapi.return_value = None

        assert func("987") is True
        mock_connectapi.assert_called_once_with("/workout-service/schedule/987", method="DELETE")

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_unschedule_workout_api_error(self, mock_connectapi):
        import garmin_workouts_mcp.main as main_module
        func = _tool_fn(main_module.unschedule_workout)
        mock_connectapi.side_effect = Exception("API error")

        with pytest.raises(Exception, match="Failed to remove workout schedule 987: API error"):
            func("987")




class TestDeleteWorkout:
    """Test cases for the delete_workout tool."""

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_delete_workout_success(self, mock_connectapi):
        """Test successful workout deletion."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        delete_workout_func = _tool_fn(main_module.delete_workout)

        # Arrange
        workout_id = "12345"
        mock_connectapi.return_value = None

        # Act
        result = delete_workout_func(workout_id)

        # Assert
        mock_connectapi.assert_called_once_with(
            f"/workout-service/workout/{workout_id}",
            method="DELETE"
        )
        assert result is True

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_delete_workout_api_error(self, mock_connectapi):
        """Test delete_workout when API raises an exception."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        delete_workout_func = _tool_fn(main_module.delete_workout)

        # Arrange
        workout_id = "12345"
        mock_connectapi.side_effect = Exception("API error")

        # Act & Assert: the cause reaches the MCP client instead of a bare False
        with pytest.raises(Exception, match="Failed to delete workout 12345: API error"):
            delete_workout_func(workout_id)

        mock_connectapi.assert_called_once_with(
            f"/workout-service/workout/{workout_id}",
            method="DELETE"
        )


class TestGetActivity:
    """Test cases for the get_activity tool."""

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_activity_success(self, mock_connectapi):
        """Test successful retrieval of a specific activity."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_activity_func = _tool_fn(main_module.get_activity)

        # Arrange
        activity_id = "12345678901"
        expected_activity = {
            "activityId": activity_id,
            "activityName": "Morning Run",
            "activityType": {"typeKey": "running"},
            "distance": 5000,
            "duration": 1800,
            "startTimeLocal": "2024-07-04T06:00:00.000"
        }
        mock_connectapi.return_value = expected_activity

        # Act
        result = get_activity_func(activity_id)

        # Assert
        mock_connectapi.assert_called_once_with(f"/activity-service/activity/{activity_id}")
        assert result == {"activity": expected_activity}
        assert result["activity"]["activityId"] == activity_id

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_activity_not_found(self, mock_connectapi):
        """Test get_activity when the activity is not found."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_activity_func = _tool_fn(main_module.get_activity)

        # Arrange
        activity_id = "non_existent_id"
        mock_connectapi.return_value = None

        # Act
        result = get_activity_func(activity_id)

        # Assert
        mock_connectapi.assert_called_once_with(f"/activity-service/activity/{activity_id}")
        assert result == {"activity": None}

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_activity_api_error(self, mock_connectapi):
        """Test get_activity when the API call fails."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_activity_func = _tool_fn(main_module.get_activity)

        # Arrange
        activity_id = "12345678901"
        mock_connectapi.side_effect = Exception("API Error")

        # Act & Assert
        with pytest.raises(Exception, match="API Error"):
            get_activity_func(activity_id)

        mock_connectapi.assert_called_once_with(f"/activity-service/activity/{activity_id}")


class TestListActivities:
    """Test cases for the list_activities tool."""

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_list_activities_default_params(self, mock_connectapi):
        """Test listing activities with default parameters."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        list_activities_func = _tool_fn(main_module.list_activities)

        # Arrange
        expected_activities = [
            {
                "activityId": "12345678901",
                "activityName": "Morning Run",
                "activityType": {"typeKey": "running"},
                "distance": 5000,
                "duration": 1800
            },
            {
                "activityId": "12345678902",
                "activityName": "Evening Bike Ride",
                "activityType": {"typeKey": "cycling"},
                "distance": 20000,
                "duration": 3600
            }
        ]
        mock_connectapi.return_value = expected_activities

        # Act
        result = list_activities_func()

        # Assert
        mock_connectapi.assert_called_once_with(
            "/activitylist-service/activities/search/activities",
            "GET",
            params={"limit": 20, "start": 0}
        )
        assert result == {"activities": expected_activities}
        assert len(result["activities"]) == 2

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_list_activities_with_pagination(self, mock_connectapi):
        """Test listing activities with custom pagination parameters."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        list_activities_func = _tool_fn(main_module.list_activities)

        # Arrange
        expected_activities = []
        mock_connectapi.return_value = expected_activities

        # Act
        result = list_activities_func(limit=50, start=100)

        # Assert
        mock_connectapi.assert_called_once_with(
            "/activitylist-service/activities/search/activities",
            "GET",
            params={"limit": 50, "start": 100}
        )
        assert result == {"activities": expected_activities}

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_list_activities_with_activity_type_filter(self, mock_connectapi):
        """Test listing activities filtered by activity type."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        list_activities_func = _tool_fn(main_module.list_activities)

        # Arrange
        expected_activities = [
            {
                "activityId": "12345678901",
                "activityName": "Morning Run",
                "activityType": {"typeKey": "running"}
            }
        ]
        mock_connectapi.return_value = expected_activities

        # Act
        result = list_activities_func(activityType="running")

        # Assert
        mock_connectapi.assert_called_once_with(
            "/activitylist-service/activities/search/activities",
            "GET",
            params={"limit": 20, "start": 0, "activityType": "running"}
        )
        assert result == {"activities": expected_activities}

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_list_activities_with_search_filter(self, mock_connectapi):
        """Test listing activities filtered by search term."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        list_activities_func = _tool_fn(main_module.list_activities)

        # Arrange
        expected_activities = [
            {
                "activityId": "12345678901",
                "activityName": "Morning Run",
                "activityType": {"typeKey": "running"}
            }
        ]
        mock_connectapi.return_value = expected_activities

        # Act
        result = list_activities_func(search="Morning")

        # Assert
        mock_connectapi.assert_called_once_with(
            "/activitylist-service/activities/search/activities",
            "GET",
            params={"limit": 20, "start": 0, "search": "Morning"}
        )
        assert result == {"activities": expected_activities}

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_list_activities_with_all_filters(self, mock_connectapi):
        """Test listing activities with all filters applied."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        list_activities_func = _tool_fn(main_module.list_activities)

        # Arrange
        expected_activities = []
        mock_connectapi.return_value = expected_activities

        # Act
        result = list_activities_func(
            limit=10,
            start=5,
            activityType="cycling",
            search="bike"
        )

        # Assert
        mock_connectapi.assert_called_once_with(
            "/activitylist-service/activities/search/activities",
            "GET",
            params={"limit": 10, "start": 5, "activityType": "cycling", "search": "bike"}
        )
        assert result == {"activities": expected_activities}

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_list_activities_empty_result(self, mock_connectapi):
        """Test listing activities when no activities are found."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        list_activities_func = _tool_fn(main_module.list_activities)

        # Arrange
        mock_connectapi.return_value = []

        # Act
        result = list_activities_func()

        # Assert
        mock_connectapi.assert_called_once_with(
            "/activitylist-service/activities/search/activities",
            "GET",
            params={"limit": 20, "start": 0}
        )
        assert result == {"activities": []}

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_list_activities_api_error(self, mock_connectapi):
        """Test list_activities when the API call fails."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        list_activities_func = _tool_fn(main_module.list_activities)

        # Arrange
        mock_connectapi.side_effect = Exception("API connection failed")

        # Act & Assert
        with pytest.raises(Exception, match="API connection failed"):
            list_activities_func()

        mock_connectapi.assert_called_once_with(
            "/activitylist-service/activities/search/activities",
            "GET",
            params={"limit": 20, "start": 0}
        )


class TestGetActivityWeather:
    """Test cases for the get_activity_weather tool."""

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_activity_weather_success(self, mock_connectapi):
        """Test successful retrieval of activity weather data."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_activity_weather_func = _tool_fn(main_module.get_activity_weather)

        # Arrange
        activity_id = "12345678901"
        expected_weather = {
            "temperature": 22.5,
            "temperatureUnit": "celsius",
            "humidity": 65,
            "windSpeed": 8.5,
            "windDirection": "NE",
            "weatherCondition": "partly_cloudy",
            "issueTime": "2024-07-04T06:00:00.000Z"
        }
        mock_connectapi.return_value = expected_weather

        # Act
        result = get_activity_weather_func(activity_id)

        # Assert
        mock_connectapi.assert_called_once_with(f"/activity-service/activity/{activity_id}/weather")
        assert result == {"weather": expected_weather}
        assert result["weather"]["temperature"] == 22.5
        assert result["weather"]["weatherCondition"] == "partly_cloudy"

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_activity_weather_no_data(self, mock_connectapi):
        """Test get_activity_weather when no weather data is available."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_activity_weather_func = _tool_fn(main_module.get_activity_weather)

        # Arrange
        activity_id = "12345678901"
        mock_connectapi.return_value = None

        # Act
        result = get_activity_weather_func(activity_id)

        # Assert
        mock_connectapi.assert_called_once_with(f"/activity-service/activity/{activity_id}/weather")
        assert result == {"weather": None}

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_activity_weather_api_error(self, mock_connectapi):
        """Test get_activity_weather when the API call fails."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_activity_weather_func = _tool_fn(main_module.get_activity_weather)

        # Arrange
        activity_id = "12345678901"
        mock_connectapi.side_effect = Exception("Weather service unavailable")

        # Act & Assert
        with pytest.raises(Exception, match="Weather service unavailable"):
            get_activity_weather_func(activity_id)

        mock_connectapi.assert_called_once_with(f"/activity-service/activity/{activity_id}/weather")

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_activity_weather_empty_response(self, mock_connectapi):
        """Test get_activity_weather when API returns empty response."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_activity_weather_func = _tool_fn(main_module.get_activity_weather)

        # Arrange
        activity_id = "12345678901"
        mock_connectapi.return_value = {}

        # Act
        result = get_activity_weather_func(activity_id)

        # Assert
        mock_connectapi.assert_called_once_with(f"/activity-service/activity/{activity_id}/weather")
        assert result == {"weather": {}}


class TestGenerateWorkoutDataPrompt:
    """Test cases for the generate_workout_data_prompt tool."""

    def test_generate_workout_data_prompt_success(self):
        """Test successful prompt generation."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        generate_workout_data_prompt_func = _tool_fn(main_module.generate_workout_data_prompt)

        # Arrange
        description = "30 minute easy run"

        # Act
        result = generate_workout_data_prompt_func(description)

        # Assert
        assert "prompt" in result
        assert description in result["prompt"]
        assert "JSON" in result["prompt"]
        assert "upload_workout" in result["prompt"]
        assert "min/km" in result["prompt"]


class TestUploadWorkout:
    """Test cases for the upload_workout tool."""

    @patch('garmin_workouts_mcp.main.make_payload')
    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_upload_workout_success(self, mock_connectapi, mock_make_payload):
        """Test successful workout upload."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        upload_workout_func = _tool_fn(main_module.upload_workout)

        # Arrange
        workout_data = {
            "name": "Test Workout",
            "type": "running",
            "steps": []
        }
        mock_payload = {"workoutName": "Test Workout"}
        mock_make_payload.return_value = mock_payload
        mock_connectapi.return_value = {"workoutId": "new_workout_123"}

        # Act
        result = upload_workout_func(workout_data)

        # Assert
        assert result["workoutId"] == "new_workout_123"
        mock_make_payload.assert_called_once_with(workout_data)
        mock_connectapi.assert_called_once_with(
            "/workout-service/workout",
            method="POST",
            json=mock_payload
        )

    @patch('garmin_workouts_mcp.main.make_payload')
    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_upload_workout_no_workout_id(self, mock_connectapi, mock_make_payload):
        """Test upload_workout when no workout ID is returned."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        upload_workout_func = _tool_fn(main_module.upload_workout)

        # Arrange
        workout_data = {"name": "Test Workout", "type": "running", "steps": []}
        mock_make_payload.return_value = {}
        mock_connectapi.return_value = {}  # No workoutId

        # Act & Assert
        with pytest.raises(Exception, match="No workout ID returned"):
            upload_workout_func(workout_data)

    def test_upload_workout_rejects_native_payload_with_guidance(self):
        import garmin_workouts_mcp.main as main_module

        upload_workout_func = _tool_fn(main_module.upload_workout)
        native_workout = _native_strength_workout_payload()

        with pytest.raises(ValueError, match="use upload_strength_workout"):
            upload_workout_func(native_workout)


class TestStrengthWorkoutTools:
    """Test cases for build_strength_workout and upload_strength_workout tools."""

    @pytest.fixture(autouse=True)
    def _isolate_payload_log_dir(self, tmp_path, monkeypatch):
        monkeypatch.setenv("GARMIN_STRENGTH_PAYLOAD_LOG_DIR", str(tmp_path / "strength_payloads"))

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.main.build_strength_workout_from_simple")
    def test_build_strength_workout_simple_success(self, mock_build_simple, mock_prepare):
        import garmin_workouts_mcp.main as main_module

        build_strength_workout_func = _tool_fn(main_module.build_strength_workout)
        simple_input = {"name": "Simple", "steps": [{"type": "rest", "durationSeconds": 30}]}
        native_payload = _native_strength_workout_payload()
        normalized_payload = _native_strength_workout_payload()

        mock_build_simple.return_value = native_payload
        mock_prepare.return_value = normalized_payload

        result = build_strength_workout_func(simple_input, "simple")

        mock_build_simple.assert_called_once_with(simple_input)
        mock_prepare.assert_called_once_with(native_payload)
        assert result == {"workout": normalized_payload}

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    def test_build_strength_workout_native_success(self, mock_prepare):
        import garmin_workouts_mcp.main as main_module

        build_strength_workout_func = _tool_fn(main_module.build_strength_workout)
        native_input = _native_strength_workout_payload()
        normalized_payload = _native_strength_workout_payload()
        mock_prepare.return_value = normalized_payload

        result = build_strength_workout_func(native_input, "native")

        mock_prepare.assert_called_once_with(native_input)
        assert result == {"workout": normalized_payload}

    def test_build_strength_workout_invalid_input_format(self):
        import garmin_workouts_mcp.main as main_module

        build_strength_workout_func = _tool_fn(main_module.build_strength_workout)
        with pytest.raises(ValueError, match=r"input_format must be 'simple' or 'native'."):
            build_strength_workout_func({}, "unsupported")

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_success(self, mock_connectapi, mock_prepare):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()
        normalized_payload = _native_strength_workout_payload()

        mock_prepare.return_value = normalized_payload
        mock_connectapi.return_value = {"workoutId": "strength_123"}

        result = upload_strength_workout_func(workout_data)

        mock_prepare.assert_called_once_with(workout_data)
        assert mock_connectapi.call_args_list == [
            call("/workout-service/workout", method="POST", json=normalized_payload),
            call("/workout-service/workout/strength_123"),  # read-back check
        ]
        assert result == {"workoutId": "strength_123"}

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_replace_existing_updates_in_place(self, mock_connectapi, mock_prepare):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()
        normalized_payload = _native_strength_workout_payload()

        mock_prepare.return_value = normalized_payload
        mock_connectapi.side_effect = [
            [
                {
                    "workoutId": "old_1",
                    "workoutName": "Strength Test",
                    "sportType": {"sportTypeKey": "strength_training"},
                },
                {
                    "workoutId": "other_1",
                    "workoutName": "Another Workout",
                    "sportType": {"sportTypeKey": "strength_training"},
                },
            ],
            None,  # PUT returns no body
            {"workoutId": "read_back"},  # read-back after save (no segments: check skipped)
        ]

        result = upload_strength_workout_func(
            workout_data,
            replace_existing=True,
            name_match_mode="exact",
        )

        assert result == {"workoutId": "old_1", "updatedInPlace": True}
        assert mock_connectapi.call_count == 3
        assert mock_connectapi.call_args_list[0].args == ("/workout-service/workouts",)
        assert mock_connectapi.call_args_list[0].kwargs == {
            "params": {"start": 1, "limit": 9999, "myWorkoutsOnly": True}
        }
        assert mock_connectapi.call_args_list[1].args == ("/workout-service/workout/old_1",)
        assert mock_connectapi.call_args_list[1].kwargs == {
            "method": "PUT",
            "json": {**normalized_payload, "workoutId": "old_1"},
        }

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_replace_existing_falls_back_to_create_when_update_fails(
        self,
        mock_connectapi,
        mock_prepare,
    ):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()

        mock_prepare.return_value = workout_data
        mock_connectapi.side_effect = [
            [
                {
                    "workoutId": "old_1",
                    "workoutName": "Strength Test",
                    "sportType": {"sportTypeKey": "strength_training"},
                },
            ],
            Exception("update failed"),
            {"workoutId": "new_123"},
            {"workoutId": "read_back"},  # read-back after save (no segments: check skipped)
            {},
        ]

        result = upload_strength_workout_func(workout_data, replace_existing=True, name_match_mode="exact")

        assert result == {"workoutId": "new_123", "replacedWorkoutIds": ["old_1"]}
        assert mock_connectapi.call_args_list[1].kwargs["method"] == "PUT"
        assert mock_connectapi.call_args_list[2].args == ("/workout-service/workout",)
        assert mock_connectapi.call_args_list[2].kwargs == {"method": "POST", "json": workout_data}
        assert mock_connectapi.call_args_list[4].args == ("/workout-service/workout/old_1",)
        assert mock_connectapi.call_args_list[4].kwargs == {"method": "DELETE"}

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_replace_existing_deletes_extra_duplicates(
        self,
        mock_connectapi,
        mock_prepare,
    ):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()

        mock_prepare.return_value = workout_data
        mock_connectapi.side_effect = [
            [
                {
                    "workoutId": "old_1",
                    "workoutName": "Strength Test",
                    "sportType": {"sportTypeKey": "strength_training"},
                },
                {
                    "workoutId": "old_2",
                    "workoutName": "Strength Test",
                    "sportType": {"sportTypeKey": "strength_training"},
                },
            ],
            None,
            {"workoutId": "read_back"},  # read-back after save (no segments: check skipped)
            {},
        ]

        result = upload_strength_workout_func(workout_data, replace_existing=True, name_match_mode="exact")

        assert result == {"workoutId": "old_1", "updatedInPlace": True, "replacedWorkoutIds": ["old_2"]}
        assert mock_connectapi.call_args_list[3].args == ("/workout-service/workout/old_2",)
        assert mock_connectapi.call_args_list[3].kwargs == {"method": "DELETE"}

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_replace_existing_filters_non_strength_same_name(
        self,
        mock_connectapi,
        mock_prepare,
    ):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()

        mock_prepare.return_value = workout_data
        mock_connectapi.side_effect = [
            [
                {
                    "workoutId": "old_running",
                    "workoutName": "Strength Test",
                    "sportType": {"sportTypeKey": "running"},
                },
                {
                    "workoutId": "old_strength",
                    "workoutName": "Strength Test",
                    "sportType": {"sportTypeKey": "strength_training"},
                },
            ],
            None,
            {"workoutId": "read_back"},  # read-back after save (no segments: check skipped)
        ]

        result = upload_strength_workout_func(workout_data, replace_existing=True, name_match_mode="exact")

        assert result == {"workoutId": "old_strength", "updatedInPlace": True}
        assert mock_connectapi.call_count == 3
        assert mock_connectapi.call_args_list[1].args == ("/workout-service/workout/old_strength",)
        assert mock_connectapi.call_args_list[1].kwargs["method"] == "PUT"

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_replace_existing_does_not_delete_when_create_fails(
        self,
        mock_connectapi,
        mock_prepare,
    ):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()

        mock_prepare.return_value = workout_data
        mock_connectapi.side_effect = [
            [
                {
                    "workoutId": "old_1",
                    "workoutName": "Strength Test",
                    "sportType": {"sportTypeKey": "strength_training"},
                },
            ],
            Exception("update failed"),
            Exception("create failed"),
        ]

        with pytest.raises(Exception, match="Failed to upload strength workout to Garmin Connect"):
            upload_strength_workout_func(workout_data, replace_existing=True, name_match_mode="exact")

        assert mock_connectapi.call_count == 3
        assert mock_connectapi.call_args_list[1].kwargs["method"] == "PUT"
        assert mock_connectapi.call_args_list[2].args == ("/workout-service/workout",)
        assert mock_connectapi.call_args_list[2].kwargs == {"method": "POST", "json": workout_data}

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_replace_existing_cleanup_error_reported(
        self,
        mock_connectapi,
        mock_prepare,
    ):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()

        mock_prepare.return_value = workout_data
        mock_connectapi.side_effect = [
            [
                {
                    "workoutId": "old_1",
                    "workoutName": "Strength Test",
                    "sportType": {"sportTypeKey": "strength_training"},
                },
            ],
            Exception("update failed"),
            {"workoutId": "new_123"},
            {"workoutId": "read_back"},  # read-back after save (no segments: check skipped)
            Exception("delete failed"),
        ]

        result = upload_strength_workout_func(workout_data, replace_existing=True, name_match_mode="exact")

        assert result["workoutId"] == "new_123"
        assert "replacedWorkoutIds" not in result
        assert "replacementCleanupErrors" in result
        assert "workoutId=old_1" in result["replacementCleanupErrors"][0]
        assert "delete failed" in result["replacementCleanupErrors"][0]
        assert "readBackError" not in result

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_replace_existing_invalid_match_mode(self, mock_connectapi, mock_prepare):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()
        mock_prepare.return_value = workout_data

        with pytest.raises(ValueError, match="name_match_mode"):
            upload_strength_workout_func(workout_data, replace_existing=True, name_match_mode="invalid")

        mock_connectapi.assert_not_called()

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_no_workout_id(self, mock_connectapi, mock_prepare):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()

        mock_prepare.return_value = workout_data
        mock_connectapi.return_value = {}

        with pytest.raises(Exception, match="No workout ID returned"):
            upload_strength_workout_func(workout_data)

    def test_upload_strength_workout_invalid_sport(self):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()
        workout_data["sportType"]["sportTypeKey"] = "running"

        with pytest.raises(Exception, match=r"sportType.sportTypeKey must be 'strength_training'."):
            upload_strength_workout_func(workout_data)

    @patch.dict("os.environ", {"GARMIN_STRENGTH_EXERCISES_CSV": "/tmp/does-not-exist.csv"})
    def test_upload_strength_workout_csv_missing(self):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()

        with pytest.raises(Exception, match="Exercise CSV file not found"):
            upload_strength_workout_func(workout_data)

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_accepts_build_wrapper(self, mock_connectapi, mock_prepare):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        native_workout = _native_strength_workout_payload()

        mock_prepare.return_value = native_workout
        mock_connectapi.return_value = {"workoutId": "wrapped_123"}

        result = upload_strength_workout_func({"workout": native_workout})

        mock_prepare.assert_called_once_with(native_workout)
        assert result == {"workoutId": "wrapped_123"}

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_http_error_includes_status_and_body(self, mock_connectapi, mock_prepare):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()

        mock_prepare.return_value = workout_data
        mock_connectapi.side_effect = _FakeGarthHTTPError(
            _FakeResponse(status_code=400, json_body={"error": "Invalid category"})
        )

        with pytest.raises(Exception, match="status=400"):
            upload_strength_workout_func(workout_data)

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_invalid_category_guidance_when_no_remap_available(
        self,
        mock_connectapi,
        mock_prepare,
    ):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()
        step = workout_data["workoutSegments"][0]["workoutSteps"][0]
        step["stepType"] = {"stepTypeId": 3, "stepTypeKey": "interval"}
        step["endCondition"] = {"conditionTypeId": 10, "conditionTypeKey": "reps"}
        step["endConditionValue"] = 10.0
        step["category"] = "PLANK_SIDE"
        step["exerciseName"] = "PLANK"

        mock_prepare.return_value = workout_data
        mock_connectapi.side_effect = _FakeGarthHTTPError(
            _FakeResponse(status_code=400, json_body={"message": "Invalid category"})
        )

        with pytest.raises(Exception, match="GARMIN_STRENGTH_CATEGORY_MAPPING"):
            upload_strength_workout_func(workout_data)

        assert mock_connectapi.call_count == 1

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_retries_with_category_remap_on_invalid_category(
        self,
        mock_connectapi,
        mock_prepare,
    ):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()
        workout_data["workoutSegments"][0]["workoutSteps"][0]["category"] = "ROW_FACE"
        workout_data["workoutSegments"][0]["workoutSteps"][0]["exerciseName"] = "PULL_WITH_EXTERNAL_ROTATION"

        mock_prepare.return_value = workout_data
        mock_connectapi.side_effect = [
            _FakeGarthHTTPError(_FakeResponse(status_code=400, json_body={"message": "Invalid category"})),
            {"workoutId": "mapped_123"},
            {"workoutId": "read_back"},  # read-back after save (no segments: check skipped)
        ]

        result = upload_strength_workout_func(workout_data)

        assert result == {
            "workoutId": "mapped_123",
            "categoryRemaps": {
                "categories": {"ROW_FACE": "ROW"},
                "exercises": {"ROW_FACE/PULL_WITH_EXTERNAL_ROTATION": "FACE_PULL_WITH_EXTERNAL_ROTATION"},
            },
        }
        assert mock_connectapi.call_count == 3

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_replace_retries_update_with_remap_on_invalid_category(
        self,
        mock_connectapi,
        mock_prepare,
    ):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()
        workout_data["workoutSegments"][0]["workoutSteps"][0]["category"] = "ROW_FACE"
        workout_data["workoutSegments"][0]["workoutSteps"][0]["exerciseName"] = "PULL_WITH_EXTERNAL_ROTATION"

        mock_prepare.return_value = workout_data
        mock_connectapi.side_effect = [
            [
                {
                    "workoutId": "old_1",
                    "workoutName": "Strength Test",
                    "sportType": {"sportTypeKey": "strength_training"},
                },
            ],
            _FakeGarthHTTPError(_FakeResponse(status_code=400, json_body={"message": "Invalid category"})),
            None,
            {"workoutId": "read_back"},  # read-back after save (no segments: check skipped)
        ]

        result = upload_strength_workout_func(workout_data, replace_existing=True)

        assert result["workoutId"] == "old_1"
        assert result["updatedInPlace"] is True
        assert result["categoryRemaps"]["categories"] == {"ROW_FACE": "ROW"}
        assert mock_connectapi.call_count == 4
        second_put = mock_connectapi.call_args_list[2]
        assert second_put.args == ("/workout-service/workout/old_1",)
        assert second_put.kwargs["method"] == "PUT"
        assert second_put.kwargs["json"]["workoutSegments"][0]["workoutSteps"][0]["category"] == "ROW"

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_logs_raw_payload_before_processing(
        self, mock_connectapi, mock_prepare, tmp_path
    ):
        import garmin_workouts_mcp.main as main_module

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()
        normalized_payload = _native_strength_workout_payload()
        normalized_payload["description"] = "normalized, should not match raw log"

        mock_prepare.return_value = normalized_payload
        mock_connectapi.return_value = {"workoutId": "strength_123"}

        upload_strength_workout_func(workout_data)

        logged_files = list((tmp_path / "strength_payloads").glob("*.json"))
        assert len(logged_files) == 1
        assert json.loads(logged_files[0].read_text(encoding="utf-8")) == workout_data

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_still_succeeds_when_log_dir_unwritable(
        self, mock_connectapi, mock_prepare, tmp_path, monkeypatch
    ):
        import garmin_workouts_mcp.main as main_module

        unwritable_path = tmp_path / "not_a_directory"
        unwritable_path.write_text("occupied by a file, not a directory")
        monkeypatch.setenv("GARMIN_STRENGTH_PAYLOAD_LOG_DIR", str(unwritable_path))

        upload_strength_workout_func = _tool_fn(main_module.upload_strength_workout)
        workout_data = _native_strength_workout_payload()
        normalized_payload = _native_strength_workout_payload()

        mock_prepare.return_value = normalized_payload
        mock_connectapi.return_value = {"workoutId": "strength_123"}

        result = upload_strength_workout_func(workout_data)

        assert mock_connectapi.call_args_list == [
            call("/workout-service/workout", method="POST", json=normalized_payload),
            call("/workout-service/workout/strength_123"),  # read-back check
        ]
        assert result == {"workoutId": "strength_123"}


class TestGetCalendar:
    """Test cases for the get_calendar tool."""

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_calendar_monthly_success(self, mock_connectapi):
        """Test successful retrieval of monthly calendar data."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_calendar_func = _tool_fn(main_module.get_calendar)

        # Arrange
        year, month = 2025, 6
        expected_calendar = {
            "calendarItems": [
                {
                    "date": "2025-06-01",
                    "workouts": [],
                    "activities": []
                }
            ]
        }
        mock_connectapi.return_value = expected_calendar

        # Act
        result = get_calendar_func(year, month)

        # Assert
        mock_connectapi.assert_called_once_with("/calendar-service/year/2025/month/5")
        assert result["calendar"] == expected_calendar
        assert result["view_type"] == "month"
        assert result["period"]["year"] == year
        assert result["period"]["month"] == month
        assert result["period"]["day"] is None
        assert result["period"]["start"] is None

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_calendar_weekly_success(self, mock_connectapi):
        """Test successful retrieval of weekly calendar data."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_calendar_func = _tool_fn(main_module.get_calendar)

        # Arrange
        year, month, day = 2025, 6, 10
        expected_calendar = {
            "calendarItems": [
                {
                    "date": "2025-06-10",
                    "workouts": [{"workoutId": "123", "workoutName": "Morning Run"}],
                    "activities": []
                }
            ]
        }
        mock_connectapi.return_value = expected_calendar

        # Act
        result = get_calendar_func(year, month, day)

        # Assert
        mock_connectapi.assert_called_once_with("/calendar-service/year/2025/month/5/day/10/start/1")
        assert result["calendar"] == expected_calendar
        assert result["view_type"] == "week"
        assert result["period"]["year"] == year
        assert result["period"]["month"] == month
        assert result["period"]["day"] == day
        assert result["period"]["start"] == 1

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_calendar_weekly_custom_start(self, mock_connectapi):
        """Test weekly calendar with custom start parameter."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_calendar_func = _tool_fn(main_module.get_calendar)

        # Arrange
        year, month, day, start = 2025, 6, 10, 2
        mock_connectapi.return_value = {}

        # Act
        result = get_calendar_func(year, month, day, start)

        # Assert
        mock_connectapi.assert_called_once_with("/calendar-service/year/2025/month/5/day/10/start/2")
        assert result["view_type"] == "week"
        assert result["period"]["start"] == 2

    def test_get_calendar_invalid_year(self):
        """Test get_calendar with invalid year."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_calendar_func = _tool_fn(main_module.get_calendar)

        # Test year too low
        with pytest.raises(ValueError, match="Year must be between 1900 and 2100, got 1899"):
            get_calendar_func(1899, 6)

        # Test year too high
        with pytest.raises(ValueError, match="Year must be between 1900 and 2100, got 2101"):
            get_calendar_func(2101, 6)

    def test_get_calendar_invalid_month(self):
        """Test get_calendar with invalid month."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_calendar_func = _tool_fn(main_module.get_calendar)

        # Test month too low
        with pytest.raises(ValueError, match="Month must be between 1 and 12, got 0"):
            get_calendar_func(2025, 0)

        # Test month too high
        with pytest.raises(ValueError, match="Month must be between 1 and 12, got 13"):
            get_calendar_func(2025, 13)

    def test_get_calendar_invalid_day(self):
        """Test get_calendar with invalid day."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_calendar_func = _tool_fn(main_module.get_calendar)

        # Test day too low
        with pytest.raises(ValueError, match="Day must be between 1 and 31, got 0"):
            get_calendar_func(2025, 6, 0)

        # Test day too high
        with pytest.raises(ValueError, match="Day must be between 1 and 31, got 32"):
            get_calendar_func(2025, 6, 32)

    def test_get_calendar_impossible_date(self):
        """Test get_calendar with a syntactically valid but calendar-impossible date."""
        import garmin_workouts_mcp.main as main_module
        get_calendar_func = _tool_fn(main_module.get_calendar)

        with pytest.raises(ValueError, match="Invalid date: 2025-02-30"):
            get_calendar_func(2025, 2, 30)

        with pytest.raises(ValueError, match="Invalid date: 2025-04-31"):
            get_calendar_func(2025, 4, 31)

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_calendar_empty_response(self, mock_connectapi):
        """Test get_calendar when API returns empty response."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_calendar_func = _tool_fn(main_module.get_calendar)

        # Arrange
        mock_connectapi.return_value = None

        # Act
        result = get_calendar_func(2025, 6)

        # Assert
        assert result["calendar"] is None
        assert result["view_type"] == "month"

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_get_calendar_api_error(self, mock_connectapi):
        """Test get_calendar when API raises an exception."""
        # Import the actual function, not the FunctionTool wrapper
        import garmin_workouts_mcp.main as main_module
        get_calendar_func = _tool_fn(main_module.get_calendar)

        # Arrange
        mock_connectapi.side_effect = Exception("API connection failed")

        # Act & Assert
        with pytest.raises(Exception, match="API connection failed"):
            get_calendar_func(2025, 6)

        mock_connectapi.assert_called_once_with("/calendar-service/year/2025/month/5")


class TestSearchExercises:
    """search_exercises runs on the packaged CSV and metadata snapshot."""

    def test_search_exercises_finds_by_french_name_with_metadata(self):
        import garmin_workouts_mcp.main as main_module
        func = _tool_fn(main_module.search_exercises)

        result = func(query="squat avec ceinture")

        assert result["count"] >= 1
        first = result["exercises"][0]
        assert (first["category"], first["exerciseName"]) == ("SQUAT", "BELT_SQUAT")
        assert "QUADS" in first["primaryMuscles"]

    def test_search_exercises_filters_by_muscle_and_equipment(self):
        import garmin_workouts_mcp.main as main_module
        func = _tool_fn(main_module.search_exercises)

        result = func(muscle="pectoraux", equipment="haltères", limit=50)

        assert result["count"] > 0
        for exercise in result["exercises"]:
            assert "DUMBBELL" in exercise["equipment"]
            assert "CHEST" in exercise["primaryMuscles"] + exercise["secondaryMuscles"]

    def test_search_exercises_caps_limit(self):
        import garmin_workouts_mcp.main as main_module
        func = _tool_fn(main_module.search_exercises)

        assert func(category="PLANK", limit=1000)["count"] == 100


class TestGarminSession:
    """Tools go through garmin_client: session reload and status."""

    @patch('garmin_workouts_mcp.garmin_client.garth.resume')
    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_tool_reloads_missing_session_and_retries(self, mock_connectapi, mock_resume, monkeypatch):
        import garmin_workouts_mcp.main as main_module
        monkeypatch.delenv("GARTH_HOME", raising=False)
        mock_connectapi.side_effect = [AssertionError("OAuth1 token is required for API requests"), []]

        result = _tool_fn(main_module.list_workouts)()

        assert result == {"workouts": []}
        mock_resume.assert_called_once_with("~/.garth")
        assert mock_connectapi.call_count == 2

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_upload_strength_workout_goes_through_client(self, mock_connectapi):
        import garmin_workouts_mcp.main as main_module
        from garmin_workouts_mcp import garmin_client
        with patch("garmin_workouts_mcp.main.upload_strength_workout_payload") as mock_upload, \
                patch("garmin_workouts_mcp.main.prepare_strength_workout_payload", side_effect=lambda w: w):
            mock_upload.return_value = {"workoutId": "1"}
            _tool_fn(main_module.upload_strength_workout)(_native_strength_workout_payload())
        assert mock_upload.call_args.kwargs["connectapi_fn"] is garmin_client.connectapi

    @patch('garmin_workouts_mcp.garmin_client.garth.connectapi')
    def test_garmin_status_connected(self, mock_connectapi):
        import garmin_workouts_mcp.main as main_module
        mock_connectapi.return_value = {"displayName": "pierre"}

        status = _tool_fn(main_module.garmin_status)()

        assert status["connected"] is True
        assert status["displayName"] == "pierre"
        mock_connectapi.assert_called_once_with("/userprofile-service/socialProfile")


class TestCoachTools:
    """The training-log tools write to COACH_DB_PATH (a temporary file, see conftest.py)."""

    def test_strategy_and_journal_round_trip_through_context(self):
        import garmin_workouts_mcp.main as main_module

        _tool_fn(main_module.coach_update_strategy)("cycle", "FULL BODY S9 - intensive", "fin de S8")
        _tool_fn(main_module.coach_log)("ressenti", "RAS", date="2026-12-12", data={"eva": {"epaule_g": 0}})

        context = _tool_fn(main_module.coach_context)()

        assert context["strategy"]["cycle"]["content"] == "FULL BODY S9 - intensive"
        assert context["journal"][0]["data"] == {"eva": {"epaule_g": 0}}

    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_sync_then_exercise_history(self, mock_connectapi):
        import garmin_workouts_mcp.main as main_module

        activity = {
            "activityId": 7,
            "activityName": "FULL BODY S8 - C",
            "startTimeLocal": "2026-12-12 11:02:09",
            "activityType": {"typeKey": "strength_training"},
        }
        exercise_set = {
            "setType": "ACTIVE",
            "exercises": [{"category": "ROW", "name": "FACE_PULL"}],
            "repetitionCount": 15,
            "weight": 12500.0,
        }
        mock_connectapi.side_effect = [[activity], {"exerciseSets": [exercise_set]}]

        result = _tool_fn(main_module.coach_sync_garmin)()
        history = _tool_fn(main_module.coach_exercise_history)("FACE_PULL")

        assert result["imported"] == 1
        assert history["history"][0]["sets"] == [{"reps": 15, "weight_kg": 12.5}]

    def test_coach_query_reads_and_refuses_writes(self):
        import garmin_workouts_mcp.main as main_module

        _tool_fn(main_module.coach_log)("note", "x", date="2026-12-01")
        query = _tool_fn(main_module.coach_query)

        assert query("SELECT kind FROM journal")["rows"] == [["note"]]
        with pytest.raises(ValueError, match="SELECT"):
            query("DELETE FROM journal")

    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_records_planned_workout(self, mock_connectapi, mock_prepare):
        import garmin_workouts_mcp.main as main_module

        payload = _native_strength_workout_payload()
        mock_prepare.return_value = payload
        mock_connectapi.return_value = {"workoutId": "strength_123"}

        _tool_fn(main_module.upload_strength_workout)(payload)

        rows = _tool_fn(main_module.coach_query)("SELECT workout_id, name FROM planned")["rows"]
        assert rows == [["strength_123", "Strength Test"]]

    @patch("garmin_workouts_mcp.main.training_log.record_planned", side_effect=OSError("disk full"))
    @patch("garmin_workouts_mcp.main.prepare_strength_workout_payload")
    @patch("garmin_workouts_mcp.garmin_client.garth.connectapi")
    def test_upload_strength_workout_succeeds_when_log_fails(self, mock_connectapi, mock_prepare, _record):
        import garmin_workouts_mcp.main as main_module

        mock_prepare.return_value = _native_strength_workout_payload()
        mock_connectapi.return_value = {"workoutId": "strength_123"}

        result = _tool_fn(main_module.upload_strength_workout)(_native_strength_workout_payload())

        assert result == {"workoutId": "strength_123"}
