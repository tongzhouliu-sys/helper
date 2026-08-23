"""Web-channel governance increment (V1.1 §7, E8-T11), joined to the E6-T03
naming体系:

- G6 Web: outbound only via draft + Web confirm — no other endpoint issues a
  ConfirmationToken or enqueues deliver; a bypass-confirm call has no route.
- G4 Web: cancelling a draft is a hard Redis DEL — no trace remains.
- G2: SSE is cookie-gated — an unauthorized (session-less) subscription is
  refused, and the endpoint has no member parameter, so a member can only
  ever stream their own channel.
- G1: the console carries no charting / statistics library (front-end
  "no-stats" auto-assertion; the review checklist is docs/).
"""

import re
from pathlib import Path
from unittest.mock import AsyncMock

import fakeredis
import pytest
from api.app import create_app
from api.settings import Settings
from api.state.drafts import DraftStore
from api.state.session import SessionStateMachine, cancel_draft
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
COMM_DIR = REPO_ROOT / "apps" / "api" / "api" / "routers" / "comm"
CONSOLE_DIR = REPO_ROOT / "apps" / "console"

_SETTINGS_ENV = {
    "DATABASE_URL": "postgresql+psycopg://u:p@localhost/db",
    "REDIS_MAIN_URL": "redis://localhost:6379/0",
    "REDIS_DRAFT_URL": "redis://localhost:6380/0",
    "META_VERIFY_TOKEN": "t",
    "META_APP_SECRET": "t",
    "META_ACCESS_TOKEN": "t",
    "META_PHONE_NUMBER_ID": "t",
    "CONFIRMATION_TOKEN_SECRET": "s",
    "MEDIA_HMAC_SECRET": "s",
}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr("api.app.Redis", fakeredis.FakeAsyncRedis)
    monkeypatch.setattr("api.app.create_pool", AsyncMock(return_value=AsyncMock()))
    app = create_app(settings=Settings(_env_file=None, **_SETTINGS_ENV))  # type: ignore[arg-type]
    with TestClient(app) as test_client:
        return test_client


# --- G6 Web: outbound only via draft + confirm ------------------------------


def test_g6_web_confirmation_token_issued_only_by_confirm() -> None:
    issuers = [
        p.name
        for p in COMM_DIR.glob("*.py")
        if re.search(r"ConfirmationToken\([^)]*\)\.issue", p.read_text(encoding="utf-8"))
    ]
    assert issuers == ["drafts.py"]


def test_g6_web_deliver_enqueued_only_by_confirm() -> None:
    enqueuers = [
        p.name
        for p in COMM_DIR.glob("*.py")
        if re.search(r'enqueue_job\(\s*"deliver"', p.read_text(encoding="utf-8"))
    ]
    assert enqueuers == ["drafts.py"]


def test_g6_web_no_raw_send_endpoint(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    for path in schema["paths"]:
        if not path.startswith(("/comm", "/media", "/push", "/me/")):
            continue
        assert "send" not in path.lower()  # no direct-send endpoint
    # bypassing confirm has no route: a POSTed "send" path is 404, not a send.
    assert client.post("/comm/send").status_code == 404


# --- G2: SSE越权订阅被拒 -----------------------------------------------------


def test_g2_sse_requires_session(client: TestClient) -> None:
    # session-less (unauthorized) subscription is refused; the endpoint has no
    # member parameter, so cross-member subscription is impossible.
    assert client.get("/comm/stream").status_code == 401


# --- G4 Web: cancel leaves no trace -----------------------------------------


async def test_g4_web_cancel_is_hard_delete() -> None:
    redis_draft = fakeredis.FakeAsyncRedis()
    redis_main = fakeredis.FakeAsyncRedis()
    store = DraftStore(redis_draft)
    session = SessionStateMachine(redis_main)
    await store.save("m1", "d1", {"draft": {"source_text": "x"}})
    await session.begin_draft("m1", "d1")

    await cancel_draft(store, session, "m1", "d1")

    assert await store.get("m1", "d1") is None  # nothing left to read (G4)
    assert (await session.get_state("m1")).state.value == "idle"


# --- G1: no front-end statistics component ----------------------------------


def test_g1_console_has_no_charting_library() -> None:
    banned = re.compile(
        r"recharts|chart\.js|\bvictory\b|nivo|apexcharts|BarChart|LineChart|PieChart"
    )
    offenders: list[str] = []
    for path in list(CONSOLE_DIR.glob("app/**/*.tsx")) + list(CONSOLE_DIR.glob("lib/**/*.ts")):
        if banned.search(path.read_text(encoding="utf-8")):
            offenders.append(str(path.relative_to(CONSOLE_DIR)))
    assert offenders == []
    # the console package declares no charting dependency either.
    pkg = (CONSOLE_DIR / "package.json").read_text(encoding="utf-8")
    assert not banned.search(pkg)


def test_g1_workbench_and_inbox_render_no_count_elements() -> None:
    """E10-T15 governance increment: the employer workbench timeline and the
    employee PWA inbox must not render any counting element (no unread badge,
    no stat, no count). Scan the source rather than the DOM so a regression
    fails before a browser is even involved."""
    # attribute/data-testid based counters
    attr_banned = re.compile(r'data-unread|aria-label\s*=\s*"[^"]*(count|unread)', re.IGNORECASE)
    # class-name based stat / badge / counter surface (e.g. "stat-*", "badge-*")
    class_banned = re.compile(r"\b(badge|stat|counter|count)-\w", re.IGNORECASE)
    scope_dirs = [
        CONSOLE_DIR / "app" / "(work)" / "comm",
        CONSOLE_DIR / "app" / "(helper)" / "inbox",
    ]
    offenders: list[str] = []
    for directory in scope_dirs:
        for path in directory.glob("*.tsx"):
            if path.name.endswith(".test.tsx"):
                continue
            text = path.read_text(encoding="utf-8")
            if attr_banned.search(text) or class_banned.search(text):
                offenders.append(str(path.relative_to(CONSOLE_DIR)))
    assert offenders == []


def test_web_api_responses_never_include_last_seen_at() -> None:
    """E10-T15 governance increment: last_seen_at must not appear in any Web
    API response model. The comm API and /me self-view surfaces are declared
    with pydantic response_model classes — assert no response-model body
    declares the field (docstring/comment notes that the field is deliberately
    absent are compliant and ignored)."""
    banned = re.compile(r"\blast_seen_at\b")
    comm_dir = REPO_ROOT / "apps" / "api" / "api" / "routers" / "comm"
    offenders: list[str] = []
    for path in comm_dir.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        # Only inspect pydantic response models: lines between a class
        # declaration inheriting BaseModel and the next top-level statement.
        for block in re.findall(
            r"^class (\w+)\(.*BaseModel.*?\):(?P<body>(?:\n    .*)+)", source, re.MULTILINE
        ):
            if banned.search(block[1]):
                offenders.append(f"{path.name}::{block[0]}")
    assert offenders == []
