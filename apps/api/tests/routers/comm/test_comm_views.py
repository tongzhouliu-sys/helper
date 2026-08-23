"""Thread/task/read/self-view API (DEVELOPMENT_PLAN.md E7-T09): three-
perspective visibility, cross-channel idempotent task response, and the
G1/G3 field hygiene of /me/consensus (V1.1 §4). Needs Postgres + fakeredis.
"""

import json
import re
import uuid
from typing import Any

from api.auth.magic_link import issue_magic_link
from api.auth.web_session import create_web_session
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

_NUMERIC_EVAL = re.compile(r"score|rating|grade|rank|duration|work_hours", re.IGNORECASE)


async def _seed_graph(
    engine: AsyncEngine, space_id: uuid.UUID, owner_id: uuid.UUID
) -> dict[str, Any]:
    ids = {
        "helper1": uuid.uuid4(),
        "helper2": uuid.uuid4(),
        "ep1": uuid.uuid4(),
        "ep2": uuid.uuid4(),
        "t1": uuid.uuid4(),
        "t2": uuid.uuid4(),
        "t3": uuid.uuid4(),
        "eventA": uuid.uuid4(),
        "eventB": uuid.uuid4(),
        "eventC": uuid.uuid4(),
        "entry": uuid.uuid4(),
        "task": uuid.uuid4(),
    }
    helper1_wa = f"wa-helper1-{ids['helper1']}"
    async with engine.begin() as conn:
        for mid, wa in (
            (ids["helper1"], helper1_wa),
            (ids["helper2"], f"wa-helper2-{ids['helper2']}"),
        ):
            await conn.execute(
                text(
                    "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                    "VALUES (:id, :space_id, 'helper', 'en', :wa, 'active')"
                ),
                {"id": mid, "space_id": space_id, "wa": wa},
            )
        for ep, helper in ((ids["ep1"], ids["helper1"]), (ids["ep2"], ids["helper2"])):
            await conn.execute(
                text(
                    "INSERT INTO employment_episode "
                    "(id, space_id, helper_member_id, start_date, status) "
                    "VALUES (:id, :space_id, :helper, '2026-01-01', 'active')"
                ),
                {"id": ep, "space_id": space_id, "helper": helper},
            )
        for eid, tid, ep, vis in (
            (ids["eventA"], ids["t1"], ids["ep1"], "both"),
            (ids["eventB"], ids["t2"], ids["ep1"], "directed"),
            (ids["eventC"], ids["t3"], ids["ep2"], "both"),
        ):
            await conn.execute(
                text(
                    "INSERT INTO communication_event "
                    "(id, space_id, episode_id, thread_id, event_type, initiator_id, "
                    " visibility, level, related_entries, state, delivered_at) "
                    "VALUES (:id, :space_id, :ep, :tid, 'issue_request', :owner, "
                    " :vis, 'hard_standard', ARRAY[]::uuid[], 'delivered', now())"
                ),
                {
                    "id": eid,
                    "space_id": space_id,
                    "ep": ep,
                    "tid": tid,
                    "owner": owner_id,
                    "vis": vis,
                },
            )
        await conn.execute(
            text(
                "INSERT INTO fkb_entry (id, space_id, layer, level, canonical_text, reason, "
                " source, version, status) VALUES (:id, :space_id, 'l2_standard', 'hard_standard', "
                " '厨房台面每日擦拭', '防止油渍堆积', 'document_import', 1, 'published')"
            ),
            {"id": ids["entry"], "space_id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO consensus_state (id, space_id, entry_id, helper_member_id, "
                " episode_id, state) VALUES (:id, :space_id, :entry, :helper, :ep, 'informed')"
            ),
            {
                "id": uuid.uuid4(),
                "space_id": space_id,
                "entry": ids["entry"],
                "helper": ids["helper1"],
                "ep": ids["ep1"],
            },
        )
        await conn.execute(
            text(
                "INSERT INTO confirmation_task (id, space_id, member_id, event_id, entry_id, "
                " strength, payload, state, created_at) VALUES (:id, :space_id, :member, :event, "
                " :entry, 'option', CAST(:payload AS jsonb), 'pending', now())"
            ),
            {
                "id": ids["task"],
                "space_id": space_id,
                "member": ids["helper1"],
                "event": ids["eventA"],
                "entry": ids["entry"],
                "payload": '{"buttons": [{"id": "confirm_understood", "title": "明白"}]}',
            },
        )
    ids["helper1_wa"] = helper1_wa
    return ids


def _login_owner(client: TestClient, wa_id: str) -> None:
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


def test_owner_sees_all_threads_helper_sees_only_their_own(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    ids = client.portal.call(
        _seed_graph, client.app.state.db_engine, seeded_owner["space_id"], seeded_owner["owner_id"]
    )

    _login_owner(client, str(seeded_owner["owner_wa_id"]))
    owner_threads = {t["thread_id"] for t in client.get("/comm/threads").json()}
    assert {str(ids["t1"]), str(ids["t2"]), str(ids["t3"])} <= owner_threads

    # fresh client-side session for the helper (new cookies overwrite owner's).
    _login_helper(client, str(ids["helper1_wa"]))
    helper_threads = {t["thread_id"] for t in client.get("/comm/threads").json()}
    assert str(ids["t1"]) in helper_threads
    assert str(ids["t2"]) in helper_threads
    assert str(ids["t3"]) not in helper_threads  # another helper's episode


def test_agency_web_session_has_no_comm_access(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    space_id = seeded_owner["space_id"]
    agency_id = uuid.uuid4()

    async def _seed_agency_session() -> str:
        async with client.app.state.db_engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                    "VALUES (:id, :space_id, 'agency_contact', 'en', :wa, 'active')"
                ),
                {"id": agency_id, "space_id": space_id, "wa": f"wa-agency-{agency_id}"},
            )
        tokens = await create_web_session(
            client.app.state.redis_main,
            client.app.state.db_engine,
            member_id=agency_id,
            space_id=space_id,  # type: ignore[arg-type]
        )
        return tokens.access_token

    access = client.portal.call(_seed_agency_session)
    client.cookies.set("web_access", access, path="/")
    assert client.get("/comm/threads").status_code == 403


def test_task_response_is_idempotent_across_channels(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    ids = client.portal.call(
        _seed_graph, client.app.state.db_engine, seeded_owner["space_id"], seeded_owner["owner_id"]
    )
    _login_helper(client, str(ids["helper1_wa"]))

    first = client.post(
        f"/comm/tasks/{ids['task']}/respond",
        json={"response_id": "confirm_understood"},
        headers=_csrf(client),
    )
    assert first.status_code == 200
    assert first.json()["status"] == "completed"

    # second answer (as if from the other channel) is idempotent.
    second = client.post(
        f"/comm/tasks/{ids['task']}/respond",
        json={"response_id": "confirm_understood"},
        headers=_csrf(client),
    )
    assert second.status_code == 200
    assert second.json()["status"] == "already_completed"


def test_me_consensus_has_no_numeric_evaluation_fields(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    ids = client.portal.call(
        _seed_graph, client.app.state.db_engine, seeded_owner["space_id"], seeded_owner["owner_id"]
    )
    _login_helper(client, str(ids["helper1_wa"]))

    resp = client.get("/me/consensus")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    item = body[0]
    assert item["entry_id"] == str(ids["entry"])
    assert item["state"] == "informed"
    assert item["reason"] == "防止油渍堆积"
    # G1/G3: no numeric evaluation field anywhere in the response.
    assert not any(_NUMERIC_EVAL.search(key) for key in item)


async def _seed_event_with_content(
    engine: AsyncEngine, space_id: uuid.UUID, owner_id: uuid.UUID
) -> dict[str, Any]:
    helper = uuid.uuid4()
    ep = uuid.uuid4()
    event = uuid.uuid4()
    helper_wa = f"wa-helper-{helper}"
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'helper', 'en', :wa, 'active')"
            ),
            {"id": helper, "space_id": space_id, "wa": helper_wa},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode "
                "(id, space_id, helper_member_id, start_date, status) "
                "VALUES (:id, :space_id, :helper, '2026-01-01', 'active')"
            ),
            {"id": ep, "space_id": space_id, "helper": helper},
        )
        await conn.execute(
            text(
                "INSERT INTO communication_event "
                "(id, space_id, episode_id, thread_id, event_type, initiator_id, "
                " visibility, level, related_entries, state, delivered_at) "
                "VALUES (:id, :space_id, :ep, :tid, 'issue_request', :owner, "
                " 'both', 'safety_redline', ARRAY[]::uuid[], 'delivered', now())"
            ),
            {
                "id": event,
                "space_id": space_id,
                "ep": ep,
                "tid": uuid.uuid4(),
                "owner": owner_id,
            },
        )
        await conn.execute(
            text(
                "INSERT INTO event_content (id, event_id, space_id, source_lang, source_text, "
                " translations, media_refs, reused_frozen, created_at) "
                "VALUES (:id, :event, :space_id, 'zh', :source_text, "
                " CAST(:translations AS jsonb), ARRAY[]::uuid[], false, now())"
            ),
            {
                "id": uuid.uuid4(),
                "event": event,
                "space_id": space_id,
                "source_text": "宝宝哭闹时先查看",
                "translations": (
                    '{"en": "Check on the baby first", '
                    '"back_translation": "宝宝哭闹时先查看（回译）"}'
                ),
            },
        )
    return {"helper": helper, "helper_wa": helper_wa, "event": event}


def test_thread_events_return_display_text_per_viewer_language(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    ids = client.portal.call(
        _seed_event_with_content,
        client.app.state.db_engine,
        seeded_owner["space_id"],
        seeded_owner["owner_id"],
    )

    # Owner (preferred_language=zh) sees source text.
    _login_owner(client, str(seeded_owner["owner_wa_id"]))
    threads = client.get("/comm/threads").json()
    assert len(threads) == 1
    assert threads[0]["last_event_preview"] == "宝宝哭闹时先查看"
    events = client.get(f"/comm/threads/{threads[0]['thread_id']}/events").json()
    assert len(events) == 1
    ev = events[0]
    assert ev["display_text"] == "宝宝哭闹时先查看"
    assert ev["display_lang"] == "zh"
    assert ev["back_translation"] == "宝宝哭闹时先查看（回译）"

    # Helper (preferred_language=en) sees the English translation.
    _login_helper(client, str(ids["helper_wa"]))
    events = client.get(f"/comm/threads/{threads[0]['thread_id']}/events").json()
    assert len(events) == 1
    ev = events[0]
    assert ev["display_text"] == "Check on the baby first"
    assert ev["display_lang"] == "en"
    assert ev["back_translation"] == "宝宝哭闹时先查看（回译）"


def test_thread_events_has_no_numeric_evaluation_or_last_seen_fields(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    client.portal.call(
        _seed_event_with_content,
        client.app.state.db_engine,
        seeded_owner["space_id"],
        seeded_owner["owner_id"],
    )
    _login_owner(client, str(seeded_owner["owner_wa_id"]))
    threads = client.get("/comm/threads").json()
    events = client.get(f"/comm/threads/{threads[0]['thread_id']}/events").json()
    for key in events[0]:
        assert not _NUMERIC_EVAL.search(key)
        assert key != "last_seen_at"


def test_me_returns_identity_per_role(client: TestClient, seeded_owner: dict[str, object]) -> None:
    ids = client.portal.call(
        _seed_graph, client.app.state.db_engine, seeded_owner["space_id"], seeded_owner["owner_id"]
    )

    _login_owner(client, str(seeded_owner["owner_wa_id"]))
    owner_me = client.get("/me")
    assert owner_me.status_code == 200
    owner_body = owner_me.json()
    assert owner_body["role"] == "owner"
    assert owner_body["preferred_language"] == "zh"
    assert owner_body["wa_bound"] is True
    assert owner_body["member_id"] == str(seeded_owner["owner_id"])

    _login_helper(client, str(ids["helper1_wa"]))
    helper_me = client.get("/me")
    assert helper_me.status_code == 200
    helper_body = helper_me.json()
    assert helper_body["role"] == "helper"
    assert helper_body["preferred_language"] == "en"

    # G1: no last_seen_at in the identity response.
    for key in helper_body:
        assert key != "last_seen_at"


def test_me_requires_session(client: TestClient, seeded_owner: dict[str, object]) -> None:
    client.cookies.clear()
    assert client.get("/me").status_code == 401


def test_me_agency_has_no_web_identity(client: TestClient, seeded_owner: dict[str, object]) -> None:
    space_id = seeded_owner["space_id"]
    agency_id = uuid.uuid4()

    async def _seed_agency_session() -> str:
        async with client.app.state.db_engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                    "VALUES (:id, :space_id, 'agency_contact', 'en', :wa, 'active')"
                ),
                {"id": agency_id, "space_id": space_id, "wa": f"wa-agency-{agency_id}"},
            )
        tokens = await create_web_session(
            client.app.state.redis_main,
            client.app.state.db_engine,
            member_id=agency_id,
            space_id=space_id,  # type: ignore[arg-type]
        )
        return tokens.access_token

    access = client.portal.call(_seed_agency_session)
    client.cookies.set("web_access", access, path="/")
    assert client.get("/me").status_code == 403


def test_current_proposal_returns_none_when_no_proposal(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    _login_owner(client, str(seeded_owner["owner_wa_id"]))
    resp = client.get("/comm/proposals/current")
    assert resp.status_code == 200
    assert resp.json() is None


def test_current_proposal_returns_proposal_and_rejects_helper(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    ids = client.portal.call(
        _seed_graph, client.app.state.db_engine, seeded_owner["space_id"], seeded_owner["owner_id"]
    )
    owner_id = seeded_owner["owner_id"]
    proposal_id = "proposal-1"
    event_id = str(ids["eventA"])
    payload = {
        "space_id": str(seeded_owner["space_id"]),
        "event_id": event_id,
        "owner_member_id": str(owner_id),
        "layer": "l2_standard",
        "level": "hard_standard",
        "canonical_text": "厨房台面每日擦拭",
        "reason": "防止油渍堆积",
    }

    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    client.portal.call(redis.set, f"sediment_current:{owner_id}", proposal_id)
    client.portal.call(redis.set, f"sediment_proposal:{proposal_id}", json.dumps(payload))

    _login_owner(client, str(seeded_owner["owner_wa_id"]))
    body = client.get("/comm/proposals/current").json()
    assert body["proposal_id"] == proposal_id
    assert body["canonical_text"] == "厨房台面每日擦拭"
    assert body["level"] == "hard_standard"
    assert body["layer"] == "l2_standard"
    assert body["event_id"] == event_id

    # Helper has no proposal todo.
    _login_helper(client, str(ids["helper1_wa"]))
    assert client.get("/comm/proposals/current").status_code == 403


def test_entries_owner_sees_active_helper_consensus_helper_sees_own(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    ids = client.portal.call(
        _seed_graph, client.app.state.db_engine, seeded_owner["space_id"], seeded_owner["owner_id"]
    )
    entry_id = str(ids["entry"])

    _login_owner(client, str(seeded_owner["owner_wa_id"]))
    body = client.get(f"/comm/entries?ids={entry_id}").json()
    assert len(body) == 1
    assert body[0]["id"] == entry_id
    assert body[0]["canonical_text"] == "厨房台面每日擦拭"
    assert body[0]["reason"] == "防止油渍堆积"
    assert body[0]["level"] == "hard_standard"
    # Owner sees the active helper's consensus state.
    assert body[0]["consensus_state"] == "informed"

    _login_helper(client, str(ids["helper1_wa"]))
    body = client.get(f"/comm/entries?ids={entry_id}").json()
    assert len(body) == 1
    assert body[0]["consensus_state"] == "informed"  # own state


def test_entries_silently_filters_out_of_domain_ids(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    ids = client.portal.call(
        _seed_graph, client.app.state.db_engine, seeded_owner["space_id"], seeded_owner["owner_id"]
    )
    # helper1 is the active helper for ep1; helper2 (ep2) also exists but
    # consensus_state for the entry is only helper1's. An unknown id is dropped.
    _login_owner(client, str(seeded_owner["owner_wa_id"]))
    unknown = str(uuid.uuid4())
    body = client.get(f"/comm/entries?ids={unknown}&ids={ids['entry']}").json()
    assert [item["id"] for item in body] == [str(ids["entry"])]


def test_entries_has_no_numeric_evaluation_fields(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    ids = client.portal.call(
        _seed_graph, client.app.state.db_engine, seeded_owner["space_id"], seeded_owner["owner_id"]
    )
    _login_owner(client, str(seeded_owner["owner_wa_id"]))
    body = client.get(f"/comm/entries?ids={ids['entry']}").json()
    assert len(body) == 1
    for key in body[0]:
        assert not _NUMERIC_EVAL.search(key)
        assert key != "last_seen_at"


def test_me_export_enqueues_with_helper_member_id(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    """E10-T10 regression: the job must receive helper_member_id (not
    member_id), or arq rejects the call and the export never runs."""
    ids = client.portal.call(
        _seed_graph, client.app.state.db_engine, seeded_owner["space_id"], seeded_owner["owner_id"]
    )
    _login_helper(client, str(ids["helper1_wa"]))

    resp = client.post("/me/export", headers=_csrf(client))
    assert resp.status_code == 202
    assert resp.json() == {"status": "export_enqueued"}
    client.app.state.arq_pool.enqueue_job.assert_awaited_with(  # type: ignore[attr-defined]
        "run_helper_export",
        space_id=str(seeded_owner["space_id"]),
        helper_member_id=str(ids["helper1"]),
    )


def test_me_export_state_reflects_completed_pack(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    ids = client.portal.call(
        _seed_graph, client.app.state.db_engine, seeded_owner["space_id"], seeded_owner["owner_id"]
    )
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    _login_helper(client, str(ids["helper1_wa"]))

    # No export yet.
    body = client.get("/me/export").json()
    assert body["status"] == "never"

    # Worker job wrote refs into Redis (key mirrors the worker convention).
    key = f"exports:helper:{ids['helper1']}"
    client.portal.call(
        redis.set,
        key,
        json.dumps(
            {
                "json_ref": "/tmp/household-exports/exports/helper/x.json",
                "pdf_ref": "/tmp/household-exports/exports/helper/x.pdf",
                "exported_at": "2026-07-05T00:00:00+00:00",
            }
        ),
    )
    body = client.get("/me/export").json()
    assert body["status"] == "ready"
    assert body["pdf_ref"] == "/tmp/household-exports/exports/helper/x.pdf"
    assert body["exported_at"] == "2026-07-05T00:00:00Z"
    # G1 hygiene on the export-state surface too.
    for key_ in body:
        assert not _NUMERIC_EVAL.search(key_)
        assert key_ != "last_seen_at"


def test_me_export_download_serves_pdf(
    client: TestClient, seeded_owner: dict[str, object], tmp_path: Any
) -> None:
    ids = client.portal.call(
        _seed_graph, client.app.state.db_engine, seeded_owner["space_id"], seeded_owner["owner_id"]
    )
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    pdf = tmp_path / "pack.pdf"
    pdf.write_bytes(b"%PDF-1.4 test pack")
    _login_helper(client, str(ids["helper1_wa"]))

    client.portal.call(
        redis.set,
        f"exports:helper:{ids['helper1']}",
        json.dumps(
            {
                "json_ref": str(tmp_path / "pack.json"),
                "pdf_ref": str(pdf),
                "exported_at": "2026-07-05T00:00:00+00:00",
            }
        ),
    )
    resp = client.get("/me/export/download")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content == b"%PDF-1.4 test pack"

    # Without a pack the download 404s.
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    client.portal.call(redis.delete, f"exports:helper:{ids['helper1']}")
    assert client.get("/me/export/download").status_code == 404
