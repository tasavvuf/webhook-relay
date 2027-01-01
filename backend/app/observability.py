"""Only log server-generated identifiers and bounded operational fields."""

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse

request_id = ContextVar("request_id", default=None)
logger = logging.getLogger("relay")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler())
# Default access logs include URL paths, query strings and client addresses.
logging.getLogger("uvicorn.access").disabled = True
logging.getLogger("httpx").setLevel(logging.WARNING)


def log(event: str, **fields) -> None:
    logger.info(
        json.dumps(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "request_id": request_id.get(),
                "event": event,
                **fields,
            }
        )
    )


class RequestLog:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        token = request_id.set(uuid4().hex)
        started = perf_counter()
        status = None

        async def record(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id.get()
                route = scope.get("route")
                log(
                    "request",
                    route=getattr(route, "path", "unmatched"),
                    status=status,
                    duration_ms=round((perf_counter() - started) * 1000, 2),
                )
            await send(message)

        try:
            await self.app(scope, receive, record)
        except Exception:
            # A background task can fail after the response is already sent.
            log("error", category="internal" if status is None else "after_response")
            if status is None:
                await JSONResponse({"detail": "Internal server error"}, 500)(
                    scope, receive, record
                )
        finally:
            request_id.reset(token)
