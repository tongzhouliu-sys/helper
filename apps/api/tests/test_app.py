import json

import pytest
from api.app import create_app
from api.settings import Settings
from fastapi.testclient import TestClient


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATABASE_URL="postgresql+psycopg://u:p@localhost/db",
        REDIS_MAIN_URL="redis://localhost:6379/0",
        REDIS_DRAFT_URL="redis://localhost:6380/0",
    )


def test_health_returns_200(settings: Settings) -> None:
    app = create_app(settings=settings)
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_response_carries_trace_id_header(settings: Settings) -> None:
    app = create_app(settings=settings)
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.headers["x-trace-id"]


def test_request_log_line_carries_matching_trace_id(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    app = create_app(settings=settings)
    with TestClient(app) as client:
        response = client.get("/health")
    trace_id = response.headers["x-trace-id"]

    captured = capsys.readouterr()
    log_lines = [line for line in captured.err.splitlines() if line.strip()]
    assert log_lines, "expected at least one JSON log line for the request"

    request_log_records = [json.loads(line) for line in log_lines if '"logger"' in line]
    matching = [record for record in request_log_records if record["logger"] == "api.request"]
    assert matching, f"no api.request log line found among {request_log_records}"
    assert matching[-1]["trace_id"] == trace_id


def test_incoming_trace_id_header_is_propagated(settings: Settings) -> None:
    app = create_app(settings=settings)
    with TestClient(app) as client:
        response = client.get("/health", headers={"x-trace-id": "caller-supplied-id"})
    assert response.headers["x-trace-id"] == "caller-supplied-id"
