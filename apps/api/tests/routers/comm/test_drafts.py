"""Draft Web entry + confirm gate (DEVELOPMENT_PLAN.md E7-T08): cross-channel
continuation, the G6 confirm gate, G4 delete, the 800-char cap, and the
DRAFT_PENDING 409 (V1.1 §4). Needs Postgres (audit_log) + fakeredis.
"""

import uuid
from unittest.mock import ANY

from api.state.drafts import DraftStore
from api.state.session import SessionStateMachine
from fastapi.testclient import TestClient
from sqlalchemy import text


def _login(client: TestClient, wa_id: str) -> None:
    client.post("/auth/otp", json={"wa_id": wa_id})
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    code = client.portal.call(redis.get, f"console_otp:{wa_id}").decode()
    assert client.post("/auth/verify", json={"wa_id": wa_id, "code": code}).status_code == 200


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies["web_csrf"]}


def _seed_draft(client: TestClient, member_id: str, space_id: str, draft_id: str) -> None:
    payload = {
        "space_id": space_id,
        "thread_id": str(uuid.uuid4()),
        "draft": {
            "event_type": "issue_request",
            "source_lang": "zh",
            "target_lang": "en",
            "source_text": "厨房台面要擦",
            "target_text": "Wipe the counter",
            "referenced_entries": [],
            "level": "hard_standard",
        },
    }
    client.portal.call(DraftStore(client.app.state.redis_draft).save, member_id, draft_id, payload)
    client.portal.call(
        SessionStateMachine(client.app.state.redis_main).begin_draft, member_id, draft_id
    )


def test_whatsapp_drafted_is_visible_and_confirmable_on_web(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    member_id = str(seeded_owner["owner_id"])
    space_id = str(seeded_owner["space_id"])
    draft_id = f"wa-draft-{uuid.uuid4()}"
    _seed_draft(client, member_id, space_id, draft_id)
    _login(client, str(seeded_owner["owner_wa_id"]))

    # cross-channel: the WhatsApp-started draft is visible on Web.
    current = client.get("/comm/drafts/current")
    assert current.status_code == 200
    assert current.json()["source_text"] == "厨房台面要擦"
    assert current.json()["draft_id"] == draft_id

    # confirm gate: issues a token and enqueues deliver (same gate as WhatsApp).
    confirm = client.post(f"/comm/drafts/{draft_id}/confirm", json={}, headers=_csrf(client))
    assert confirm.status_code == 200
    client.app.state.arq_pool.enqueue_job.assert_any_call(  # type: ignore[attr-defined]
        "deliver", draft_id=draft_id, member_id=member_id, confirmation_token=ANY
    )

    engine = client.app.state.db_engine  # type: ignore[attr-defined]

    async def _audit_count() -> int:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    text(
                        "SELECT count(*) FROM audit_log WHERE object_ref = :ref "
                        "AND action = 'confirmation_token_issued'"
                    ),
                    {"ref": draft_id},
                )
            ).one()
        return int(row[0])

    assert client.portal.call(_audit_count) == 1


def test_delete_leaves_no_trace(client: TestClient, seeded_owner: dict[str, object]) -> None:
    member_id = str(seeded_owner["owner_id"])
    draft_id = f"wa-draft-del-{uuid.uuid4()}"
    _seed_draft(client, member_id, str(seeded_owner["space_id"]), draft_id)
    _login(client, str(seeded_owner["owner_wa_id"]))

    resp = client.delete(f"/comm/drafts/{draft_id}", headers=_csrf(client))
    assert resp.status_code == 204

    store = DraftStore(client.app.state.redis_draft)
    session = SessionStateMachine(client.app.state.redis_main)
    assert client.portal.call(store.get, member_id, draft_id) is None
    assert client.portal.call(session.get_state, member_id).state.value == "idle"


def test_create_enforces_800_char_cap(client: TestClient, seeded_owner: dict[str, object]) -> None:
    _login(client, str(seeded_owner["owner_wa_id"]))
    resp = client.post("/comm/drafts", json={"text": "x" * 801}, headers=_csrf(client))
    assert resp.status_code == 422


def test_create_during_pending_draft_returns_409_with_current(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    member_id = str(seeded_owner["owner_id"])
    draft_id = f"wa-draft-busy-{uuid.uuid4()}"
    _seed_draft(client, member_id, str(seeded_owner["space_id"]), draft_id)
    _login(client, str(seeded_owner["owner_wa_id"]))

    resp = client.post("/comm/drafts", json={"text": "another item"}, headers=_csrf(client))
    assert resp.status_code == 409
    detail = resp.json()["detail"]
    assert detail["reason"] == "draft_pending"
    assert detail["draft_id"] == draft_id
    assert detail["current_draft"]["source_text"] == "厨房台面要擦"


def test_confirm_without_csrf_is_forbidden(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    member_id = str(seeded_owner["owner_id"])
    draft_id = f"wa-draft-csrf-{uuid.uuid4()}"
    _seed_draft(client, member_id, str(seeded_owner["space_id"]), draft_id)
    _login(client, str(seeded_owner["owner_wa_id"]))

    resp = client.post(f"/comm/drafts/{draft_id}/confirm", json={})
    assert resp.status_code == 403
