"""Web-channel backend contract + cross-channel consistency (E7-T12,
V1.1 §9 items 1–4):固化 that the comm API has no send-without-a-draft
endpoint and no token-issue path outside Web confirm; that drafts continue
across channels; that task response is idempotent across channels; that
any-channel read cancels the unread escalation; and that SSE is cookie-gated
(no cross-member subscription).
"""

import re
import uuid
from pathlib import Path
from unittest.mock import ANY

from api.auth.magic_link import issue_magic_link
from api.state.drafts import DraftStore
from api.state.session import SessionStateMachine
from fastapi.testclient import TestClient
from sqlalchemy import text

_COMM_DIR = Path(__file__).resolve().parents[2] / "apps" / "api" / "api" / "routers" / "comm"

#: The complete Web mutation surface. A new mutating endpoint (e.g. a raw
#: "send") must be added here deliberately — which forces contract review.
_EXPECTED_MUTATIONS = {
    "POST /media/voice-upload-url",
    "POST /media/image-upload-url",
    "POST /me/export",
    "POST /comm/events/{event_id}/read",
    "POST /comm/tasks/{task_id}/respond",
    "POST /comm/proposals/{proposal_id}/respond",
    "POST /comm/drafts",
    "POST /comm/drafts/{draft_id}/transcript-confirm",
    "PATCH /comm/drafts/{draft_id}",
    "POST /comm/drafts/{draft_id}/confirm",
    "DELETE /comm/drafts/{draft_id}",
    "POST /push/subscriptions",
    "DELETE /push/subscriptions/{subscription_id}",
}


# --- contract (no DB) -------------------------------------------------------


def test_comm_mutation_surface_is_the_expected_whitelist(web_client: TestClient) -> None:
    schema = web_client.get("/openapi.json").json()
    found: set[str] = set()
    for path, methods in schema["paths"].items():
        if not path.startswith(("/comm", "/media", "/push", "/me/")):
            continue
        for method in methods:
            if method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
                found.add(f"{method.upper()} {path}")
    assert found == _EXPECTED_MUTATIONS
    # No endpoint advertises a direct "send" — outbound only via draft+confirm.
    assert not any("send" in route.lower() for route in found)


def test_confirmation_token_issued_only_by_web_confirm() -> None:
    issuers = [
        path.name
        for path in _COMM_DIR.glob("*.py")
        if re.search(r"ConfirmationToken\([^)]*\)\.issue", path.read_text(encoding="utf-8"))
    ]
    assert issuers == ["drafts.py"]


def test_deliver_is_enqueued_only_by_web_confirm() -> None:
    enqueuers = [
        path.name
        for path in _COMM_DIR.glob("*.py")
        if re.search(r'enqueue_job\(\s*"deliver"', path.read_text(encoding="utf-8"))
    ]
    assert enqueuers == ["drafts.py"]


def test_stream_requires_a_web_session(web_client: TestClient) -> None:
    # SSE is cookie-gated; without a session there is no channel to subscribe
    # to — a member can only ever stream their own rt:{member_id}.
    assert web_client.get("/comm/stream").status_code == 401


# --- cross-channel consistency (DB) -----------------------------------------


def _login(client: TestClient, wa_id: str) -> None:
    client.post("/auth/otp", json={"wa_id": wa_id})
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    code = client.portal.call(redis.get, f"console_otp:{wa_id}").decode()
    assert client.post("/auth/verify", json={"wa_id": wa_id, "code": code}).status_code == 200


def _login_helper(client: TestClient, wa_id: str) -> None:
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    token = client.portal.call(issue_magic_link, redis, wa_id)
    assert client.post("/auth/magic-link/consume", json={"token": token}).status_code == 200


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


def test_whatsapp_draft_continues_and_confirms_on_web(
    web_client: TestClient, seeded_owner: dict[str, object]
) -> None:
    member_id = str(seeded_owner["owner_id"])
    draft_id = f"xchan-{uuid.uuid4()}"
    _seed_draft(web_client, member_id, str(seeded_owner["space_id"]), draft_id)
    _login(web_client, str(seeded_owner["owner_wa_id"]))

    assert web_client.get("/comm/drafts/current").json()["draft_id"] == draft_id
    assert (
        web_client.post(
            f"/comm/drafts/{draft_id}/confirm", json={}, headers=_csrf(web_client)
        ).status_code
        == 200
    )
    web_client.app.state.arq_pool.enqueue_job.assert_any_call(  # type: ignore[attr-defined]
        "deliver", draft_id=draft_id, member_id=member_id, confirmation_token=ANY
    )


def test_read_cancels_the_unread_escalation(
    web_client: TestClient, seeded_owner: dict[str, object]
) -> None:
    _login(web_client, str(seeded_owner["owner_wa_id"]))
    event_id = str(uuid.uuid4())
    resp = web_client.post(f"/comm/events/{event_id}/read", headers=_csrf(web_client))
    assert resp.status_code == 200
    # any-channel read enqueues the escalation cancel (V1.1 §2.2).
    web_client.app.state.arq_pool.enqueue_job.assert_any_call(  # type: ignore[attr-defined]
        "cancel_unread_escalation", event_id=event_id, member_id=str(seeded_owner["owner_id"])
    )


def test_task_response_is_idempotent_across_channels(
    web_client: TestClient, seeded_owner: dict[str, object]
) -> None:
    task_id, entry_id = uuid.uuid4(), uuid.uuid4()

    async def _seed_task() -> None:
        async with web_client.app.state.db_engine.begin() as conn:  # type: ignore[attr-defined]
            await conn.execute(
                text(
                    "INSERT INTO fkb_entry (id, space_id, layer, level, canonical_text, reason, "
                    " source, version, status) VALUES (:id, :space_id, 'l2_standard', "
                    " 'hard_standard', 'x', 'y', 'document_import', 1, 'published')"
                ),
                {"id": entry_id, "space_id": seeded_owner["space_id"]},
            )
            await conn.execute(
                text(
                    "INSERT INTO confirmation_task (id, space_id, member_id, entry_id, strength, "
                    " payload, state, created_at) VALUES (:id, :space_id, :member, :entry, "
                    " 'option', CAST(:payload AS jsonb), 'pending', now())"
                ),
                {
                    "id": task_id,
                    "space_id": seeded_owner["space_id"],
                    "member": seeded_owner["owner_id"],
                    "entry": entry_id,
                    "payload": '{"buttons": [{"id": "confirm_understood", "title": "明白"}]}',
                },
            )

    web_client.portal.call(_seed_task)
    _login(web_client, str(seeded_owner["owner_wa_id"]))

    first = web_client.post(
        f"/comm/tasks/{task_id}/respond",
        json={"response_id": "confirm_understood"},
        headers=_csrf(web_client),
    )
    assert first.json()["status"] == "completed"
    second = web_client.post(
        f"/comm/tasks/{task_id}/respond",
        json={"response_id": "confirm_understood"},
        headers=_csrf(web_client),
    )
    assert second.json()["status"] == "already_completed"


def test_cross_member_event_body_read_is_blocked(
    web_client: TestClient, seeded_owner: dict[str, object]
) -> None:
    """E10-T15 acceptance: an unauthorized event-body read is blocked. Helper
    A holds a session, yet asks for the *body* of an event on helper B's
    thread (a thread the visibility predicate hides): the endpoint returns an
    empty list, never helper B's message body."""
    space_id = seeded_owner["space_id"]
    helper_a, helper_b = uuid.uuid4(), uuid.uuid4()
    episode_a, episode_b = uuid.uuid4(), uuid.uuid4()
    _thread_a, thread_b = uuid.uuid4(), uuid.uuid4()
    event_b = uuid.uuid4()
    content_b = uuid.uuid4()
    helper_b_wa = f"wa-helper-b-{helper_b}"

    async def _seed() -> None:
        async with web_client.app.state.db_engine.begin() as conn:  # type: ignore[attr-defined]
            await conn.execute(
                text(
                    "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                    "VALUES (:a, :space, 'helper', 'en', :wa_a, 'active'), "
                    "(:b, :space, 'helper', 'en', :wa_b, 'active')"
                ),
                {
                    "a": helper_a,
                    "space": space_id,
                    "wa_a": f"wa-helper-a-{helper_a}",
                    "b": helper_b,
                    "wa_b": helper_b_wa,
                },
            )
            await conn.execute(
                text(
                    "INSERT INTO employment_episode (id, space_id, helper_member_id, start_date, "
                    "status) VALUES (:a, :space, :ha, '2026-01-01', 'active'), "
                    "(:b, :space, :hb, '2026-01-01', 'active')"
                ),
                {
                    "a": episode_a,
                    "space": space_id,
                    "ha": helper_a,
                    "b": episode_b,
                    "hb": helper_b,
                },
            )
            await conn.execute(
                text(
                    "INSERT INTO communication_event (id, space_id, episode_id, thread_id, "
                    "event_type, initiator_id, visibility, level, related_entries, state, "
                    "delivered_at) VALUES (:id, :space, :ep, :tid, 'issue_request', :owner, "
                    "'both', 'safety_redline', ARRAY[]::uuid[], 'delivered', now())"
                ),
                {
                    "id": event_b,
                    "space": space_id,
                    "ep": episode_b,
                    "tid": thread_b,
                    "owner": seeded_owner["owner_id"],
                },
            )
            await conn.execute(
                text(
                    "INSERT INTO event_content (id, event_id, space_id, source_lang, source_text, "
                    " translations, media_refs, reused_frozen, created_at) VALUES "
                    "(:id, :event, :space, 'zh', :source, CAST(:translations AS jsonb), "
                    " ARRAY[]::uuid[], false, now())"
                ),
                {
                    "id": content_b,
                    "event": event_b,
                    "space": space_id,
                    "source": "宝宝哭闹时先查看",
                    "translations": (
                        '{"en": "Check on the baby first", '
                        '"back_translation": "宝宝哭闹时先查看（回译）"}'
                    ),
                },
            )

    web_client.portal.call(_seed)

    # Helper B owns the episode: their own thread list shows the thread.
    _login_helper(web_client, helper_b_wa)
    threads_b = web_client.get("/comm/threads").json()
    assert {t["thread_id"] for t in threads_b} == {str(thread_b)}
    assert web_client.get(f"/comm/threads/{thread_b}/events").json() != []

    # Helper A holds a session too, yet helper B's thread and event body stay
    # hidden: the thread never appears and the body read is blocked (empty
    # list, never a 404 or the raw body).
    helper_a_wa = f"wa-helper-a-{helper_a}"
    _login_helper(web_client, helper_a_wa)
    threads_a = web_client.get("/comm/threads").json()
    assert {t["thread_id"] for t in threads_a} == set()
    body = web_client.get(f"/comm/threads/{thread_b}/events").json()
    assert body == []
