import garth
import pytest
import requests
from garth.exc import GarthHTTPError

from garmin_workouts_mcp import garmin_client
from garmin_workouts_mcp.garmin_client import GarminApiError, GarminSessionError
from garmin_workouts_mcp.strength_upload_service import _is_invalid_category_error


def _http_error(status, body=b'{"message": "boom"}'):
    response = requests.Response()
    response.status_code = status
    response._content = body
    response.url = "https://connectapi.garmin.com/x"
    return GarthHTTPError(msg="Error in request", error=requests.HTTPError(response=response))


class Sequence:
    """Callable returning or raising the given outcomes in order, recording calls."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


@pytest.fixture
def resume(monkeypatch):
    calls = []
    monkeypatch.setattr(garth, "resume", lambda home: calls.append(home))
    monkeypatch.delenv("GARMIN_EMAIL", raising=False)
    monkeypatch.delenv("GARMIN_PASSWORD", raising=False)
    monkeypatch.delenv("GARTH_HOME", raising=False)
    return calls


def test_connectapi_forwards_arguments_unchanged(monkeypatch, resume):
    api = Sequence({"ok": 1})
    monkeypatch.setattr(garth, "connectapi", api)

    assert garmin_client.connectapi("/x", method="POST", json={"a": 1}) == {"ok": 1}
    assert api.calls == [(("/x",), {"method": "POST", "json": {"a": 1}})]
    assert resume == []


def test_connectapi_reloads_session_when_no_token_loaded(monkeypatch, resume):
    api = Sequence(AssertionError("OAuth1 token is required for API requests"), [1, 2])
    monkeypatch.setattr(garth, "connectapi", api)

    assert garmin_client.connectapi("/workouts") == [1, 2]
    assert resume == ["~/.garth"]
    assert len(api.calls) == 2


def test_connectapi_reloads_session_once_on_401(monkeypatch, resume):
    monkeypatch.setenv("GARTH_HOME", "/garth")
    api = Sequence(_http_error(401), {"ok": 1})
    monkeypatch.setattr(garth, "connectapi", api)

    assert garmin_client.connectapi("/x") == {"ok": 1}
    assert resume == ["/garth"]


def test_connectapi_gives_up_after_second_401(monkeypatch, resume):
    monkeypatch.setattr(garth, "connectapi", Sequence(_http_error(401), _http_error(401)))

    with pytest.raises(GarminApiError) as excinfo:
        garmin_client.connectapi("/x")

    assert excinfo.value.status_code == 401
    assert len(resume) == 1


def test_connectapi_wraps_http_errors_with_status_and_body(monkeypatch, resume):
    monkeypatch.setattr(garth, "connectapi", Sequence(_http_error(400, b'{"message": "Invalid category"}')))

    with pytest.raises(GarminApiError) as excinfo:
        garmin_client.connectapi("/workout-service/workout", method="POST", json={})

    error = excinfo.value
    assert error.status_code == 400
    assert error.body == {"message": "Invalid category"}
    assert "status=400" in str(error) and "Invalid category" in str(error)
    # The upload service still recognizes it, so the category remap retry keeps working.
    assert _is_invalid_category_error(error)
    assert resume == []


def test_connectapi_lets_other_errors_through(monkeypatch, resume):
    monkeypatch.setattr(garth, "connectapi", Sequence(ValueError("bad json")))

    with pytest.raises(ValueError, match="bad json"):
        garmin_client.connectapi("/x")


def test_session_error_when_tokens_cannot_be_reloaded(monkeypatch):
    def failing_resume(home):
        raise FileNotFoundError(home)

    monkeypatch.setattr(garth, "resume", failing_resume)
    monkeypatch.delenv("GARMIN_EMAIL", raising=False)
    monkeypatch.delenv("GARMIN_PASSWORD", raising=False)
    monkeypatch.setattr(garth, "connectapi", Sequence(AssertionError("OAuth1 token is required")))

    with pytest.raises(GarminSessionError, match="GARTH_HOME"):
        garmin_client.connectapi("/x")


def test_reload_falls_back_to_credentials_login(monkeypatch):
    logins, saves = [], []
    monkeypatch.setattr(garth, "resume", lambda home: (_ for _ in ()).throw(FileNotFoundError(home)))
    monkeypatch.setattr(garth, "login", lambda email, password: logins.append(email))
    monkeypatch.setattr(garth, "save", lambda home: saves.append(home))
    monkeypatch.setenv("GARMIN_EMAIL", "me@example.com")
    monkeypatch.setenv("GARMIN_PASSWORD", "secret")
    monkeypatch.delenv("GARTH_HOME", raising=False)
    monkeypatch.setattr(garth, "connectapi", Sequence(AssertionError("OAuth1 token is required"), "ok"))

    assert garmin_client.connectapi("/x") == "ok"
    assert logins == ["me@example.com"]
    assert saves == ["~/.garth"]


def test_request_reloads_session_on_401(monkeypatch, resume):
    request = Sequence(_http_error(401), "response")
    monkeypatch.setattr(garth.client, "request", request)

    assert garmin_client.request("GET", "connect", "/web-data/x.json") == "response"
    assert request.calls[-1] == (("GET", "connect", "/web-data/x.json"), {"api": True})


def test_session_status_connected(monkeypatch, resume):
    monkeypatch.setattr(garth, "connectapi", Sequence({"displayName": "pierre", "userName": "p@x"}))

    status = garmin_client.session_status()

    assert status["connected"] is True
    assert status["displayName"] == "pierre"
    assert status["garthHome"] == "~/.garth"
    assert set(status["versions"]) == {"garmin-workouts-mcp", "garth", "fastmcp"}


def test_session_status_reports_error_instead_of_raising(monkeypatch):
    monkeypatch.setattr(garth, "resume", lambda home: (_ for _ in ()).throw(FileNotFoundError(home)))
    monkeypatch.delenv("GARMIN_EMAIL", raising=False)
    monkeypatch.delenv("GARMIN_PASSWORD", raising=False)
    monkeypatch.setattr(garth, "connectapi", Sequence(AssertionError("OAuth1 token is required")))

    status = garmin_client.session_status()

    assert status["connected"] is False
    assert "GARTH_HOME" in status["error"]
