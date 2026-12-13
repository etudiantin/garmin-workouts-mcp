import hmac
import logging
import os

from garmin_workouts_mcp.main import mcp, login
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
import uvicorn

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

API_TOKEN = os.getenv("API_TOKEN", "")

try:
    login()
    logger.info("Garmin session loaded successfully.")
except Exception as exc:
    logger.error("Garmin login failed at startup: %s", exc)
    logger.error(
        "The server starts anyway. Each Garmin call reloads the session from GARTH_HOME, "
        "so putting valid garth tokens there is enough: no restart needed. "
        "Use the garmin_status tool to check."
    )


def _same_secret(given: str, expected: str) -> bool:
    """Constant-time comparison, so response timing does not reveal the token."""
    return hmac.compare_digest(given.encode(), expected.encode())


class BearerAuthMiddleware(BaseHTTPMiddleware):
    """Accept a request carrying the token as a Bearer header or as ?token= (Claude.ai cannot send headers)."""

    async def dispatch(self, request: Request, call_next):
        if not API_TOKEN:
            return JSONResponse({"error": "API_TOKEN not configured"}, status_code=500)
        auth_header = request.headers.get("Authorization", "")
        auth_query = request.query_params.get("token", "")
        if not (_same_secret(auth_header, f"Bearer {API_TOKEN}") or _same_secret(auth_query, API_TOKEN)):
            return JSONResponse({"error": "Unauthorized"}, status_code=401)
        return await call_next(request)


host = os.getenv("MCP_HOST", "0.0.0.0")
port = int(os.getenv("MCP_PORT", "8001"))
path = os.getenv("MCP_PATH", "/")

app = mcp.http_app(path=path)
app.add_middleware(BearerAuthMiddleware)
uvicorn.run(app, host=host, port=port)
