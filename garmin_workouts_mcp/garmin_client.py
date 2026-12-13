"""Single entry point to Garmin Connect.

Every call to Garmin goes through this module, so that:
- a missing or revoked session is reloaded once (tokens from $GARTH_HOME, else
  GARMIN_EMAIL / GARMIN_PASSWORD) before giving up; a server started without valid
  tokens recovers as soon as valid tokens are put back, without a restart;
- HTTP errors carry the status code and Garmin's response body;
- replacing garth (deprecated upstream) only touches this file.
"""
from __future__ import annotations

import logging
import os
from collections.abc import Callable
from importlib import metadata
from typing import Any

import garth
from garth.exc import GarthHTTPError

from . import __version__, endpoints

DEFAULT_GARTH_HOME = "~/.garth"

_logger = logging.getLogger(__name__)


class GarminSessionError(Exception):
    """No usable Garmin session, and none could be loaded."""


class GarminApiError(Exception):
    """Garmin answered with an HTTP error.

    Keeps the original requests error in `.error`, like GarthHTTPError, so callers that
    inspect `error.error.response` keep working.
    """

    def __init__(self, original: GarthHTTPError):
        self.error = getattr(original, "error", None)
        response = getattr(self.error, "response", None)
        self.status_code = getattr(response, "status_code", None)
        try:
            self.body: Any = response.json()
        except Exception:
            self.body = getattr(response, "text", None)
        super().__init__(f"{original} | status={self.status_code} | body={self.body}")


def format_error(error: Exception) -> str:
    """Error text, with Garmin's HTTP status and response body when the error carries them."""
    if isinstance(error, GarminApiError):
        return str(error)  # already carries status and body
    response = getattr(getattr(error, "error", None), "response", None)
    if response is None:
        return str(error)
    try:
        body: Any = response.json()
    except Exception:
        body = response.text
    return f"{error} | status={response.status_code} | body={body}"


def garth_home() -> str:
    return os.environ.get("GARTH_HOME", DEFAULT_GARTH_HOME)


def login(logger: logging.Logger | None = None) -> None:
    """Load the saved garth session, or log in with GARMIN_EMAIL / GARMIN_PASSWORD and save it."""
    logger = logger or _logger
    home = garth_home()
    try:
        garth.resume(home)
        return
    except Exception as resume_error:
        resume_reason = resume_error

    email = os.environ.get("GARMIN_EMAIL")
    password = os.environ.get("GARMIN_PASSWORD")
    if not email or not password:
        raise ValueError(
            "Garmin email and password must be provided via environment variables (GARMIN_EMAIL, GARMIN_PASSWORD)."
            f" No usable garth tokens in {home} ({resume_reason})."
        )
    try:
        garth.login(email, password)
    except Exception as e:
        logger.error("Login failed: %s", e)
        raise RuntimeError(f"Login failed: {e}") from e
    garth.save(home)


def reload_session() -> None:
    try:
        login()
    except Exception as error:
        raise GarminSessionError(
            f"Garmin session unavailable: {error}. Put valid garth tokens in GARTH_HOME "
            f"({garth_home()}) or set GARMIN_EMAIL and GARMIN_PASSWORD."
        ) from error
    _logger.info("Garmin session reloaded from %s", garth_home())


def _needs_new_session(error: Exception) -> bool:
    if isinstance(error, AssertionError):
        return "token" in str(error).lower()
    if isinstance(error, GarthHTTPError):
        response = getattr(getattr(error, "error", None), "response", None)
        return getattr(response, "status_code", None) == 401
    return False


def _call(operation: Callable[[], Any]) -> Any:
    try:
        try:
            return operation()
        except (AssertionError, GarthHTTPError) as error:
            if not _needs_new_session(error):
                raise
            _logger.warning("Garmin session missing or rejected (%s); reloading it", error)
            reload_session()
            return operation()
    except GarthHTTPError as error:
        raise GarminApiError(error) from error
    except AssertionError as error:
        if _needs_new_session(error):
            raise GarminSessionError(f"Garmin session unavailable after reload: {error}") from error
        raise


def connectapi(path: str, *args: Any, **kwargs: Any) -> Any:
    """garth.connectapi with session reload and HTTP error details. Arguments are forwarded unchanged."""
    return _call(lambda: garth.connectapi(path, *args, **kwargs))


def request(method: str, subdomain: str, path: str, **kwargs: Any) -> Any:
    """Authenticated request to another Garmin subdomain (e.g. "connect" for /web-data files)."""
    kwargs.setdefault("api", True)
    return _call(lambda: garth.client.request(method, subdomain, path, **kwargs))


def _version(package: str) -> str | None:
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return None


def session_status() -> dict[str, Any]:
    """Whether Garmin answers with the current session; never raises."""
    status: dict[str, Any] = {
        "garthHome": garth_home(),
        "versions": {
            "garmin-workouts-mcp": _version("garmin-workouts-mcp") or __version__,
            "garth": _version("garth"),
            "fastmcp": _version("fastmcp"),
        },
    }
    try:
        profile = connectapi(endpoints.SOCIAL_PROFILE)
    except Exception as error:
        status.update(connected=False, error=str(error))
        return status
    status.update(connected=True, displayName=(profile or {}).get("displayName"))
    return status
