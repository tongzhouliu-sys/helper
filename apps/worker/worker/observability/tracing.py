"""Worker end of the trace chain (§9): the api stamps a trace_id onto each
inbox envelope; the worker binds it into a contextvar so every log line
emitted while handling that message — through generation and deliver —
carries the same trace_id as the original webhook ACK. Mirrors the api's
api.logging.trace_id_var so the two halves join.
"""

import contextvars
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="-")


@contextmanager
def use_trace_id(trace_id: str | None) -> Iterator[None]:
    token = trace_id_var.set(trace_id or "-")
    try:
        yield
    finally:
        trace_id_var.reset(token)


class TraceIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.trace_id = trace_id_var.get()
        return True


def current_trace_id() -> str:
    return trace_id_var.get()


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        import json

        payload: dict[str, Any] = {
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "trace_id": trace_id_var.get(),
        }
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)
