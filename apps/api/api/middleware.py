import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from api.logging import trace_id_var

request_logger = logging.getLogger("api.request")

TRACE_ID_HEADER = "x-trace-id"


class TraceIdMiddleware(BaseHTTPMiddleware):
    """Assigns/propagates a trace_id and logs one line per request carrying it."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        trace_id = request.headers.get(TRACE_ID_HEADER) or uuid.uuid4().hex
        token = trace_id_var.set(trace_id)
        started_at = time.perf_counter()
        try:
            response = await call_next(request)
            duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
            response.headers[TRACE_ID_HEADER] = trace_id
            request_logger.info(
                "%s %s -> %s (%sms)",
                request.method,
                request.url.path,
                response.status_code,
                duration_ms,
            )
            return response
        finally:
            trace_id_var.reset(token)
